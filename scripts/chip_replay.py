"""How much are Bench Boost and Free Hit really worth? Rules: notes/chip_plan.md."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import pickle
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'scripts'))

from fpl_model.backtest.replay import FIRST_EVENT, LAST_EVENT, play, prune, random_squad, solve, table
from fpl_model.backtest.seasons import SEASONS
from fpl_model.label_contracts import utc
from fpl_model.optimizer.squad import evaluate_squad, optimize_squad
from fpl_model.public_economy import selling_price
from season_replay import season_data

WINDOW, _setup = 3, {}


def setup(root, folders, season):
    if season not in _setup:
        path = next(p for f in folders if (p := Path(f)/f'{season}.pkl').exists())
        views, forecasts = pickle.loads(path.read_bytes())
        data = season_data(root, season)
        actual = {e: {} for e in range(1, 39)}
        for (player, event), rows in data['by_round'].items():
            actual[event][player] = (sum(r['total_points'] for r in rows), sum(r['minutes'] for r in rows))
        _setup[season] = views, {e: f['v3'] for e, f in forecasts.items()}, actual, data
    return _setup[season]


def scored(lineup, rows, actual, chip=None):
    result = [actual.get(r['player_id'], (0, 0)) for r in rows]
    return float(evaluate_squad(lineup, rows, np.array([[r[0] for r in result]], float),
                                np.array([[r[1] > 0 for r in result]]), chip=chip)['points'][0])


def chip_job(task):
    """Expected and real chip gains for one squad, for each round in each three-round window."""
    root, folders, season, number = task
    views, forecasts, actual, data = setup(root, folders, season)
    selected = {i: rows[-1]['selected'] for (i, e), rows in data['by_round'].items() if e == FIRST_EVENT}
    view = dict(views[FIRST_EVENT], players=[p for p in views[FIRST_EVENT]['players'] if p['id'] in selected])
    squad, bank = random_squad(view, selected, np.random.default_rng([2026, number]))
    squads, out = {}, []
    play(season, squad, bank, views, forecasts, actual, squads=squads)
    for start in range(FIRST_EVENT, LAST_EVENT-WINDOW+2):
        paid, bank = squads[start]
        pool = {p['id']: p for p in views[start]['players']}
        sales = {i: selling_price(paid[i], pool[i]['now_cost']) for i in paid}
        budget = (sum(sales.values())+bank)/10
        for target in range(start, start+WINDOW):
            games = Counter(t for f in data['fixtures'] if f['event'] == target for t in (f['team_h'], f['team_a']))
            rows = table(views[start], forecasts[start][target], paid)
            own = [r for r in rows if r['player_id'] in paid]
            lineup = next(iter(solve(own, target, season, sales, bank, 1, 0)['lineups'].values()))
            xp = {r['player_id']: r['xp'] for r in own}
            # A free hit rebuilds from nothing, so owned players get no special treatment.
            best = optimize_squad(prune([r for r in rows if r['can_select'] and r['player_id'] in forecasts[start][target]], (), keep=6),
                                  budget=budget)
            base = scored(lineup, own, actual[target])
            out.append(dict(season=season, squad=number, start=start, target=target,
                            normal=len(games) == 20 and set(games.values()) == {1},
                            bb_expected=sum(xp[i] for i in lineup['bench']),
                            bb_bench=sum(actual[target].get(i, (0, 0))[0] for i in lineup['bench']),
                            bb_real=scored(lineup, own, actual[target], 'bench_boost')-base,
                            fh_expected=best['expected_xi_captain']-lineup['expected_xi_captain'],
                            fh_real=scored(best, [r for r in rows if r['player_id'] in best['squad']], actual[target])-base))
    return out


def rest_minutes(root, season):
    """Minutes of regular starters by days since their club's previous match."""
    data = season_data(root, season)
    club = {}
    for f in sorted(data['fixtures'], key=lambda f: f['kickoff_time']):
        for t in (f['team_h'], f['team_a']):
            club.setdefault(t, []).append(f)
    found = []
    for rows in data['by_player'].values():
        by_match = {r['fixture_id']: r for r in rows}
        for r in rows:
            games = club[r['team_id']]
            k = next(i for i, f in enumerate(games) if f['id'] == r['fixture_id'])
            if k < 5 or r['minutes'] is None:
                continue
            recent = [by_match.get(f['id']) for f in games[k-5:k]]
            if sum(bool(x and x['starts']) for x in recent) >= 4:
                days = (utc(games[k]['kickoff_time'])-utc(games[k-1]['kickoff_time'])).total_seconds()/86400
                found.append(('2-3 dage' if days < 3.5 else '4-5 dage' if days < 5.5 else '6+ dage', r['minutes'], r['starts']))
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('forecasts', type=Path, nargs='+', help='season_replay run folders with saved forecasts')
    parser.add_argument('--history', type=Path, default=ROOT/'data/historical')
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/chip_replay.json')
    parser.add_argument('--squads', type=int, default=10)
    parser.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2)-3))
    args = parser.parse_args(argv)
    with ProcessPoolExecutor(args.workers) as pool:
        tasks = [(args.history, args.forecasts, s, n) for s in SEASONS for n in range(args.squads)]
        rows = [r for part in pool.map(chip_job, tasks) for r in part]
    args.output.write_text(json.dumps(rows))
    for season in (*SEASONS, 'alle'):
        for normal in (True, False):
            part = [r for r in rows if season in (r['season'], 'alle') and (r['normal'] or not normal)]
            line = f"{season} {'kun normale runder' if normal else 'alle runder':18}"
            for chip in ('bb', 'fh'):
                now = [r for r in part if r['target'] == r['start']]
                line += (f" | {chip} forventet {np.mean([r[chip+'_expected'] for r in now]):5.1f} faktisk {np.mean([r[chip+'_real'] for r in now]):5.1f}"
                         f" (spredning {np.std([r[chip+'_real'] for r in now]):.1f}, tab {np.mean([r[chip+'_real'] < 0 for r in now]):.0%})")
                windows = {}
                for r in part:
                    windows.setdefault((r['season'], r['squad'], r['start']), []).append(r)
                full = [w for w in windows.values() if len(w) == WINDOW]
                gain = [max(w, key=lambda r: r[chip+'_expected'])[chip+'_real']-np.mean([r[chip+'_real'] for r in w]) for w in full]
                promised = [max(r[chip+'_expected'] for r in w)-np.mean([r[chip+'_expected'] for r in w]) for w in full]
                line += f" valg af runde {np.mean(gain):+.1f} (lovet {np.mean(promised):+.1f}, n={len(full)})"
            now = [r for r in part if r['target'] == r['start']]
            line += f" | bænk rå {np.mean([r['bb_bench'] for r in now]):.1f}"
            print(line)
    for season in SEASONS:
        found = rest_minutes(args.history, season)
        print(season, ' · '.join(f"{k}: {np.mean([m for g, m, _ in found if g == k]):.1f} min, starter {np.mean([s > 0 for g, _, s in found if g == k]):.0%} (n={sum(g == k for g, _, _ in found)})"
                                for k in ('2-3 dage', '4-5 dage', '6+ dage')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

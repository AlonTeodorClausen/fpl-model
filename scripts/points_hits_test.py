"""Does an extra transfer for four points pay? Rules and results: notes/points_hits.md.

It needs scripts/fetch_history.py, scripts/fetch_status_history.py, `scripts/train_model_v4.py --without 2022-23`
and the forecasts saved by scripts/season_replay.py for the three later seasons.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import pickle
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'scripts')]

from fpl_model import model_v4
from fpl_model.backtest.replay import FIRST_EVENT, HORIZON, LAST_EVENT, play, random_squad
from fpl_model.backtest.seasons import SEASONS, forecast, load_season, load_status, origin_view
from fpl_model.models.baseline import BaselineConfig
from fpl_model.model_evolution import model_v4 as v4_settings

HISTORY, OUT = ROOT/'data/historical', ROOT/'artifacts/points_hits'
FRESH, FRESH_DATA, FRESH_FIRST = '2022-23', 16, 20  # starts and xG exist from GW16
RULES = {'som nu': dict(max_total=4), 'med fradrag': dict(max_total=8, allow_hits=True)}
SQUADS, DRAWS, BLOCK = 10, 500, 4
_loaded = {}


def season_data(season):
    return load_season(HISTORY, season, FRESH_DATA if season == FRESH else 1)


def fresh_job(event):
    """v4's expected points for one deadline in 2022-23, from a model that never saw the season."""
    model_v4.use(str(ROOT/f'artifacts/model_v4/without_{FRESH}.npz'))
    if 'data' not in _loaded:
        _loaded['data'] = dict(season_data(FRESH), status=load_status(HISTORY, FRESH))
    view, out = origin_view(_loaded['data'], event), {}
    for target in range(event, min(event+HORIZON, LAST_EVENT+1)):
        sim = forecast(view, target, BaselineConfig(), draws=DRAWS, seed=42, evolution=v4_settings())
        out[target] = {p['id']: float(v) for p, v in zip(sim.players, sim.points.mean(axis=0))}
    return event, {k: view[k] for k in ('players', 'usable', 'event')}, out


def loaded(folder, season):
    if season not in _loaded:
        data, actual = season_data(season), {e: {} for e in range(1, LAST_EVENT+1)}
        for (player, event), rows in data['by_round'].items():
            actual[event][player] = (sum(r['total_points'] for r in rows), sum(r['minutes'] for r in rows))
        _loaded[season] = (*pickle.loads((Path(folder)/f'{season}.pkl').read_bytes()), actual, data)
    return _loaded[season]


def play_job(task):
    folder, season, number, rule = task
    views, forecasts, actual, data = loaded(folder, season)
    first = FRESH_FIRST if season == FRESH else FIRST_EVENT
    selected = {i: rows[-1]['selected'] for (i, e), rows in data['by_round'].items() if e == first}
    view = dict(views[first], players=[p for p in views[first]['players'] if p['id'] in selected])
    squad, bank = random_squad(view, selected, np.random.default_rng([2026, number]))
    result = play(season, squad, bank, views, forecasts, actual, first=first, planner=RULES[rule])
    return dict(season=season, squad=number, rule=rule, **result)


def interval(differences, draws=10000):
    """95 % for the mean season, resampling blocks of rounds that every squad in the season shares."""
    sums = np.array([w[k:k+BLOCK].sum() for w in differences for k in range(0, len(w), BLOCK)])
    totals = np.random.default_rng(1).choice(sums, (draws, len(sums))).sum(axis=1)/len(differences)
    return np.quantile(totals, .025), np.quantile(totals, .975)


def verdict(per_season, low):
    """The decision written down before the run. per_season: mean difference per season."""
    whole = [per_season[s] for s in SEASONS]
    if np.mean(whole) > 0 and low > 0 and sum(v > 0 for v in whole) >= 2 and per_season[FRESH] > 0:
        return 'bruges i rådet'
    if np.mean(whole) > 0 and sum(v > 0 for v in per_season.values()) >= 3:
        return 'et valg, slået fra'
    return 'bygges ikke'


def report(runs):
    weekly, per_season = {}, {}
    pick = lambda s, rule: {r['squad']: r for r in runs if r['season'] == s and r['rule'] == rule}
    for s in (*SEASONS, FRESH):
        now, hits = pick(s, 'som nu'), pick(s, 'med fradrag')
        weekly[s] = np.mean([np.array(hits[k]['weeks'])-np.array(now[k]['weeks']) for k in now], axis=0)
        difference = [hits[k]['total']-now[k]['total'] for k in now]
        per_season[s] = float(np.mean(difference))
        count = lambda r: sum(m['hits'] for m in r['moves'])/4
        slow = lambda rows: sum(not m['finished'] for r in rows.values() for m in r['moves'])
        print(f"{s}: som nu {np.mean([r['total'] for r in now.values()]):.0f}, med fradrag {np.mean([r['total'] for r in hits.values()]):.0f}, "
              f"forskel {per_season[s]:+.0f}, bedst for {sum(d > 0 for d in difference)} af {len(difference)}, dårligste hold {min(difference):+.0f}, "
              f"fradrag pr. hold {np.mean([count(r) for r in hits.values()]):.1f}, uden de to bedste runder {weekly[s].sum()-np.sort(weekly[s])[-2:].sum():+.0f}, "
              f"tidsgrænse nået {slow(now)}/{slow(hits)}")
    low, high = interval([weekly[s] for s in SEASONS])
    print(f'Tre hele sæsoner: {np.mean([per_season[s] for s in SEASONS]):+.0f} (95 % {low:+.0f} til {high:+.0f})')
    print('Afgørelse:', verdict(per_season, low))
    return dict(per_season=per_season, low=float(low), high=float(high), verdict=verdict(per_season, low))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--forecasts', nargs='+', type=Path, required=True, help='Folders from season_replay.py with <season>.pkl')
    parser.add_argument('--squads', type=int, default=SQUADS)
    parser.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2)-2))
    args = parser.parse_args(argv)
    os.environ.update(OPENBLAS_NUM_THREADS='1', VECLIB_MAXIMUM_THREADS='1')  # the worker processes share the cores
    folder = OUT/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True)
    for s in SEASONS:
        source = next(f/f'{s}.pkl' for f in args.forecasts if (f/f'{s}.pkl').is_file())
        views, forecasts = pickle.loads(source.read_bytes())
        (folder/f'{s}.pkl').write_bytes(pickle.dumps((views, {e: f['v4'] for e, f in forecasts.items()})))
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(fresh_job, range(FRESH_FIRST, LAST_EVENT+1)))
        (folder/f'{FRESH}.pkl').write_bytes(pickle.dumps(({e: v for e, v, _ in rows}, {e: f for e, _, f in rows})))
        print('prognoser klar', flush=True)
        tasks = [(folder, s, n, rule) for n in range(args.squads) for s in (*SEASONS, FRESH) for rule in RULES]
        runs = list(pool.map(play_job, tasks))
    (folder/'runs.json').write_text(json.dumps(runs))
    (folder/'report.json').write_text(json.dumps(report(runs), indent=2)+'\n')
    print(folder)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

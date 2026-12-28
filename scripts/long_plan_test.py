"""How far ahead is it worth planning? Rules and results: notes/long_plan.md.

Parts 1 and 2 run by default, --weekly adds part 3 and --worth runs only part 4.
It needs scripts/fetch_history.py and the season models from scripts/train_model_v4.py.
"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import os
import pickle
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'scripts')]

from fpl_model import model_v4
from fpl_model.backtest.replay import FIRST_EVENT, LAST_EVENT, play, prune, random_squad, solve, table
from fpl_model.backtest.seasons import SEASONS, forecast, model_settings, origin_view
from fpl_model.models.baseline import BaselineConfig
from fpl_model.model_evolution import model_v4 as v4_settings
from fpl_model.optimizer.squad import COUNTS
from fpl_model.optimizer.transfer_sequences import optimize_sequence
from fpl_model.public_economy import selling_price
from season_replay import season_data

AHEAD, WINDOW, DRAWS = 10, 10, 200
WILDCARDS, HORIZONS, WEEKLY = range(8, 30, 3), (2, 4, 6, 8, 10), (4, 6, 8)
HISTORY, OUT = ROOT/'data/historical', ROOT/'artifacts/long_plan'
_loaded = {}
os.environ.update(OPENBLAS_NUM_THREADS='1', VECLIB_MAXIMUM_THREADS='1')  # the worker processes share the cores


def forecast_job(task):
    season, event = task
    model_v4.use(str(ROOT/f'artifacts/model_v4/without_{season}.npz'))
    data = season_data(HISTORY, season)
    view, v4, games = origin_view(data, event), {}, {}
    for target in range(event, min(event+AHEAD, LAST_EVENT+1)):
        sim = forecast(view, target, BaselineConfig(), draws=DRAWS, seed=42, **model_settings(v4_settings(), data, view))
        v4[target] = {p['id']: float(v) for p, v in zip(sim.players, sim.points.mean(axis=0))}
        games[target] = defaultdict(int)
        for f in view['fixtures']:
            if f['event'] == target:
                games[target][f['team_h']] += 1
                games[target][f['team_a']] += 1
    mean = defaultdict(list)
    for r in view['histories']:
        mean[r['player_id']].append(r['total_points'])
    form = {t: {p['id']: float(np.mean(mean[p['id']]))*games[t][p['team']] for p in view['players'] if p['id'] in view['usable']} for t in v4}
    return season, event, {k: view[k] for k in ('players', 'usable', 'event')}, v4, form


def loaded(season):
    if season not in _loaded:
        data, actual = season_data(HISTORY, season), {e: {} for e in range(1, 39)}
        for (player, event), rows in data['by_round'].items():
            actual[event][player] = (sum(r['total_points'] for r in rows), sum(r['minutes'] for r in rows))
        _loaded[season] = (*pickle.loads((OUT/f'{season}.pkl').read_bytes()), actual, data)
    return _loaded[season]


def wildcard_squad(view, xp, event, budget=1000):
    """The best 15 for the budget: buy from a cheap legal squad with a wildcard, so the app's own solver decides."""
    rows = prune(table(view, xp, set()), set(), keep=6)
    start, clubs, left = {}, Counter(), Counter(COUNTS)
    for r in sorted(table(view, xp, set()), key=lambda r: r['price']):
        if left[r['position']] and clubs[r['team_id']] < 3 and r['can_select']:
            start[r['player_id']] = r
            left[r['position']] -= 1
            clubs[r['team_id']] += 1
    rows += [r for i, r in start.items() if i not in {q['player_id'] for q in rows}]
    sales = {i: r['price'] for i, r in start.items()}
    bank = budget-sum(sales.values())
    available = lambda: dict(status='available', used_event=None, source='test', confirmed_at='2020-01-01T00:00:00Z')
    chips = ('wildcard', 'free_hit', 'triple_captain', 'bench_boost')
    profile = dict(schema_version=1, season='2026-2027', bank=bank, free_transfers=1, transfers_made=0,
                   players=[dict(player_id=i, selling_price=v) for i, v in sales.items()],
                   chip_inventory=dict(version=1, season='2026-2027', entry_start_event=1, active_chip=None,
                                       halves={h: {c: available() for c in chips} for h in ('first', 'second')}))
    plan = optimize_sequence({event: rows}, profile, first_count=None, chip_plan={event: 'wildcard'}, max_per_gw=0, max_total=0,
                             chip_context=dict(deadlines={event: '2099-01-01T00:00:00Z'}, origin_at='2026-01-01T00:00:00Z'))
    return plan['steps'][0]['squad'], plan['steps'][0]['bank_after']


def wildcard_job(task):
    season, event = task
    views, v4, _, actual, _ = loaded(season)
    out = {}
    for h in HORIZONS:
        targets = range(event, min(event+h, LAST_EVENT+1))
        xp = {i: sum(v4[event][t].get(i, 0.) for t in targets) for i in v4[event][event]}
        squad, bank = wildcard_squad(views[event], xp, event)
        args = (season, squad, bank, views, v4, actual)
        limits = dict(first=event, last=min(event+WINDOW-1, LAST_EVENT), free=0)
        out[h] = dict(squad=squad, moving=play(*args, **limits)['weeks'], fixed=play(*args, transfers=False, **limits)['weeks'])
    return season, event, out


def weekly_job(task):
    season, number, horizon = task
    views, v4, _, actual, data = loaded(season)
    selected = {i: rows[-1]['selected'] for (i, e), rows in data['by_round'].items() if e == FIRST_EVENT}
    view = dict(views[FIRST_EVENT], players=[p for p in views[FIRST_EVENT]['players'] if p['id'] in selected])
    squad, bank = random_squad(view, selected, np.random.default_rng([2026, number]))
    return season, number, horizon, play(season, squad, bank, views, v4, actual, horizon=horizon)['weeks']


def worth_job(task):
    """A team on weekly advice, with and without a wildcard at each window's start."""
    season, number = task
    views, v4, _, actual, data = loaded(season)
    selected = {i: rows[-1]['selected'] for (i, e), rows in data['by_round'].items() if e == FIRST_EVENT}
    view = dict(views[FIRST_EVENT], players=[p for p in views[FIRST_EVENT]['players'] if p['id'] in selected])
    squad, bank = random_squad(view, selected, np.random.default_rng([2026, number]))
    squads, out = {}, []
    weeks = play(season, squad, bank, views, v4, actual, squads=squads)['weeks']
    for event in WILDCARDS:
        paid, bank = squads[event-1]
        price = {p['id']: p['now_cost'] for p in views[event]['players']}
        budget = bank+sum(selling_price(paid[i], price[i]) for i in paid)
        xp = {i: sum(v4[event][t].get(i, 0.) for t in range(event, min(event+AHEAD, LAST_EVENT+1))) for i in v4[event][event]}
        new, left = wildcard_squad(views[event], xp, event, budget)
        last = min(event+WINDOW-1, LAST_EVENT)
        used = play(season, new, left, views, v4, actual, first=event, last=last, free=0)['weeks']
        out.append((season, number, event, len(set(new)-set(paid)), (np.array(used)-weeks[event-FIRST_EVENT:last-FIRST_EVENT+1]).tolist()))
    return out


def interval(values, draws=10000):
    """95 % for a mean, resampling whole groups (rounds or windows shared by the squads)."""
    values = np.asarray(values, float)
    means = np.random.default_rng(1).choice(values, (draws, len(values))).mean(axis=1)
    return np.quantile(means, .025), np.quantile(means, .975)


def look_ahead():
    print('Del 1: top 30 pr. runde, forventet mod faktisk\nrunder frem   v4 forv.  v4 faktisk  form faktisk  r(v4)  r(form)')
    for ahead in range(AHEAD):
        rows = defaultdict(list)
        for season in SEASONS:
            _, v4, form, actual, _ = loaded(season)
            for event in range(FIRST_EVENT, LAST_EVENT+1-ahead):
                a, b, real = v4[event][event+ahead], form[event][event+ahead], actual[event+ahead]
                got = lambda i: real.get(i, (0, 0))[0]
                top, by_form = sorted(a, key=a.get)[-30:], sorted(b, key=b.get)[-30:]
                rows['p'].append(np.mean([a[i] for i in top]))
                rows['v4'].append(np.mean([got(i) for i in top]))
                rows['form'].append(np.mean([got(i) for i in by_form]))
                pool = sorted(a, key=a.get)[-150:]
                common = [i for i in pool if i in b]
                rows['r'].append(np.corrcoef([a[i] for i in common], [got(i) for i in common])[0, 1])
                rows['rf'].append(np.corrcoef([b[i] for i in common], [got(i) for i in common])[0, 1])
        print(f"{ahead:11} {np.mean(rows['p']):10.2f} {np.mean(rows['v4']):11.2f} {np.mean(rows['form']):13.2f} {np.mean(rows['r']):6.3f} {np.mean(rows['rf']):7.3f}")


def worth():
    with ProcessPoolExecutor(6) as pool:
        rows = [r for part in pool.map(worth_job, [(s, n) for s in SEASONS for n in range(10)]) for r in part]
    windows = defaultdict(list)
    for season, _, event, _, gains in rows:
        windows[season, event].append(sum(gains))
    means = {k: np.mean(v) for k, v in windows.items()}
    low, high = interval(list(means.values()))
    print(f'Del 4: Wildcard mod at spille videre, {WINDOW} runder: {np.mean(list(means.values())):+.1f} point ({low:+.1f} til {high:+.1f}), '
          f'plus i {np.mean([sum(r[4]) > 0 for r in rows]):.0%} af {len(rows)}, {np.mean([r[3] for r in rows]):.1f} nye spillere')
    for s in SEASONS:
        print('  ', s, ' '.join(f'GW{e}: {v:+.0f}' for (t, e), v in sorted(means.items()) if t == s))
    print('   efter runde i vinduet:', ' '.join(f'{np.mean([r[4][k] for r in rows if len(r[4]) > k]):+.1f}' for k in range(WINDOW)))
    split = defaultdict(list)
    for season, _, event, _, gains in rows:
        data = loaded(season)[4]
        for k, gain in enumerate(gains):
            games = Counter(t for f in data['fixtures'] if f['event'] == event+k for t in (f['team_h'], f['team_a']))
            split['normale runder' if len(games) == 20 and max(games.values()) == 1 else 'dobbelte og tomme runder'].append(gain)
    for k, v in split.items():
        print(f'   {k}: {np.mean(v):+.2f} pr. runde ({len(v)})')
    (OUT/'worth.json').write_text(json.dumps(rows))


def main():
    if '--worth' in sys.argv:
        return worth()
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        if not all((OUT/f'{s}.pkl').is_file() for s in SEASONS):
            found = {s: ({}, {}, {}) for s in SEASONS}
            for season, event, *parts in pool.map(forecast_job, [(s, e) for e in range(FIRST_EVENT, LAST_EVENT+1) for s in SEASONS]):
                for store, part in zip(found[season], parts):
                    store[event] = part
            for s in SEASONS:
                (OUT/f'{s}.pkl').write_bytes(pickle.dumps(found[s]))
        print('prognoser klar', flush=True)
    look_ahead()
    sys.stdout.flush()
    with ProcessPoolExecutor(6) as pool:
        wild = pool.map(wildcard_job, [(s, e) for s in SEASONS for e in WILDCARDS])
        weekly = pool.map(weekly_job, [(s, n, h) for h in WEEKLY for s in SEASONS for n in range(10)]) if '--weekly' in sys.argv else []
        wild = list(wild)
        for kind, label in (('moving', 'med transfers bagefter'), ('fixed', 'uden transfers bagefter')):
            print(f'Del 2: Wildcard, point pr. runde de næste {WINDOW} runder, {label} ({len(wild)} vinduer)')
            means = {h: np.array([np.mean(out[h][kind]) for *_, out in wild]) for h in HORIZONS}
            for h in HORIZONS:
                d = means[h]-means[4]
                low, high = interval(d)
                by = ' '.join(f'{np.mean([v for v, w in zip(means[h], wild) if w[0] == s]):.1f}' for s in SEASONS)
                print(f'  {h:2} runder: {means[h].mean():.2f} ({by})  mod 4: {d.mean()*WINDOW:+.1f} point ({low*WINDOW:+.1f} til {high*WINDOW:+.1f}), bedre i {(d > 0).sum()}', flush=True)
        weeks = defaultdict(dict)
        for season, number, h, points in weekly:
            weeks[h][season, number] = points
        for h in weeks:
            d = np.array([np.mean([np.array(weeks[h][s, n])-weeks[4][s, n] for n in range(10)], axis=0) for s in SEASONS])
            blocks = [d[s, k:k+4].sum() for s in range(len(SEASONS)) for k in range(0, d.shape[1], 4)]
            low, high = interval(blocks)
            scale = len(blocks)/len(SEASONS)
            print(f"Del 3: {h} runder: {np.mean([sum(v) for v in weeks[h].values()]):.0f} point pr. sæson, mod 4: {d.sum()/len(SEASONS):+.0f} ({low*scale:+.0f} til {high*scale:+.0f}), pr. sæson {np.round(d.sum(axis=1)).astype(int).tolist()}")
        (OUT/'result.json').write_text(json.dumps(dict(wildcard=[(s, e, {str(h): v for h, v in out.items()}) for s, e, out in wild],
                                                       weekly=[(h, s, n, w) for h, rows in weeks.items() for (s, n), w in rows.items()])))


if __name__ == '__main__':
    main()

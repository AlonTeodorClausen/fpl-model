"""Play three finished seasons with each transfer strategy (rules: notes/season_backtest.md)."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'scripts'))

from fpl_model.backtest.replay import FIRST_EVENT, HORIZON, LAST_EVENT, play, random_squad
from fpl_model.backtest.seasons import SEASONS, forecast, load_crowd, load_odds, load_season, load_status, model_settings, origin_view
from fpl_model import model_v4, model_v5, model_v6
from fpl_model.market_blend import CARRY, WEIGHT
from fpl_model.models.baseline import BaselineConfig
from fpl_model.model_evolution import model_v4 as v4_settings, model_v5 as v5_settings, model_v6 as v6_settings
from season_backtest import MODELS as OLDER

MODELS = dict(OLDER, v4=v4_settings(), v5=v5_settings(), v6=v6_settings())
ODDS = {'v3+odds': 'v3', 'v4+odds': 'v4', 'v5+odds': 'v5', 'v6+odds': 'v6'}  # needs scripts/fetch_historical_odds.py
_season, _setup = {}, {}


def season_data(root, season):
    if season not in _season:
        _season[season] = load_season(root, season)
    return _season[season]


def forecast_job(task):
    """Expected points for one deadline and the following rounds, from that deadline's knowledge."""
    root, season, event, draws, names, trained, trained_v5, trained_v6 = task
    if trained:
        model_v4.use(str(trained).format(season=season))
    if trained_v5:
        model_v5.use(str(trained_v5).format(season=season))
    data = season_data(root, season)
    if set(ODDS) & set(names) and 'odds' not in data:
        data['odds'] = load_odds(root, season)
    if trained_v5 and 'status' not in data:
        data['status'] = load_status(root, season)  # every model then sees FPL's status, as in the app
    if trained_v6:
        model_v6.use(str(trained_v6).format(season=season))
        if 'crowd' not in data:
            data['crowd'] = load_crowd(root, season)
    models = {name: (MODELS[ODDS[name]], WEIGHT, CARRY) if name in ODDS else MODELS[name] for name in names}
    view = origin_view(data, event)
    targets = range(event, min(event+HORIZON, LAST_EVENT+1))
    out = {}
    for name, model in models.items():
        out[name] = {}
        for target in targets:
            sim = forecast(view, target, BaselineConfig(), draws=draws, seed=42, **model_settings(model, data, view))
            out[name][target] = {p['id']: float(v) for p, v in zip(sim.players, sim.points.mean(axis=0))}
    games = {t: {} for t in targets}
    for f in view['fixtures']:
        if f['event'] in games:
            for team in (f['team_h'], f['team_a']):
                games[f['event']][team] = games[f['event']].get(team, 0)+1
    mean = {}
    for r in view['histories']:
        mean.setdefault(r['player_id'], []).append(r['total_points'])
    out['form'] = {t: {p['id']: float(np.mean(mean[p['id']]))*games[t].get(p['team'], 0)
                       for p in view['players'] if p['id'] in view['usable']} for t in targets}
    return season, event, view, out


def play_job(task):
    folder, root, season, number, strategies = task
    if season not in _setup:
        import pickle
        data = season_data(root, season)
        views, forecasts = pickle.loads((Path(folder)/f'{season}.pkl').read_bytes())
        actual = {e: {} for e in range(1, 39)}
        for (player, event), rows in data['by_round'].items():
            actual[event][player] = (sum(r['total_points'] for r in rows), sum(r['minutes'] for r in rows))
        _setup[season] = views, forecasts, actual, data
    views, forecasts, actual, data = _setup[season]
    selected = {i: rows[-1]['selected'] for (i, e), rows in data['by_round'].items() if e == FIRST_EVENT}
    view = dict(views[FIRST_EVENT], players=[p for p in views[FIRST_EVENT]['players'] if p['id'] in selected])
    squad, bank = random_squad(view, selected, np.random.default_rng([2026, number]))
    by_model = lambda name: {e: f[name] for e, f in forecasts.items()}
    result = {'ingen transfers': play(season, squad, bank, views, by_model('v2.1'), actual, transfers=False)}
    for name, (model, saved) in strategies.items():
        result[name] = play(season, squad, bank, views, by_model(model), actual, saved_value=saved)
    return dict(season=season, squad=number, **result)


def interval(runs, a, b, seasons, draws=10000, block=4):
    """95% interval for the season difference, resampling blocks of rounds shared by all squads."""
    weekly = np.array([np.mean([np.array(r[a]['weeks'])-np.array(r[b]['weeks']) for r in runs if r['season'] == s], axis=0) for s in seasons])
    sums = np.array([w[k:k+block].sum() for w in weekly for k in range(0, len(w), block)])
    totals = np.random.default_rng(1).choice(sums, (draws, len(sums))).sum(axis=1)/len(seasons)
    return np.quantile(totals, .025), np.quantile(totals, .975)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history', type=Path, default=ROOT/'data/historical')
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/season_replay')
    parser.add_argument('--squads', type=int, default=10)
    parser.add_argument('--draws', type=int, default=500)
    parser.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2)-3))
    parser.add_argument('--forecasts', type=Path, help='Reuse the forecasts saved in an earlier run folder')
    parser.add_argument('--seasons', nargs='+', default=list(SEASONS), choices=SEASONS)
    parser.add_argument('--strategies', nargs='+', default=['form', 'v2.1', 'v3', 'v3:2'],
                        help='Model, or model:points a saved transfer is worth')
    parser.add_argument('--compare', nargs='+', default=['v3', 'form'], help='First strategy against the others')
    parser.add_argument('--trained', help='Model v4 training runs that never saw the season, e.g. folder/{season}.npz')
    parser.add_argument('--trained-v5', help='The same for model v5; also gives every model FPL\'s saved status')
    parser.add_argument('--trained-v6', help='The same for model v6, which also needs the runs of v4 and v5')
    args = parser.parse_args(argv)
    names = sorted({s.partition(':')[0] for s in args.strategies}-{'form'} | {'v2.1'})  # v2.1 picks the reference line-ups
    seasons = args.seasons
    strategies = {s: (s.partition(':')[0], float(s.partition(':')[2] or 0)) for s in args.strategies}
    import pickle
    folder = args.output/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True)
    with ProcessPoolExecutor(args.workers) as pool:
        source = args.forecasts or folder
        if not args.forecasts:
            tasks = [(args.history, s, e, args.draws, names, args.trained, args.trained_v5, args.trained_v6) for s in seasons for e in range(FIRST_EVENT, LAST_EVENT+1)]
            views, forecasts = {s: {} for s in seasons}, {s: {} for s in seasons}
            for season, event, view, out in pool.map(forecast_job, tasks):
                views[season][event] = {k: view[k] for k in ('players', 'usable', 'event')}
                forecasts[season][event] = out
            for s in seasons:
                (folder/f'{s}.pkl').write_bytes(pickle.dumps((views[s], forecasts[s])))
        print('prognoser klar', flush=True)
        runs = list(pool.map(play_job, [(source, args.history, s, n, strategies) for n in range(args.squads) for s in seasons]))
    (folder/'runs.json').write_text(json.dumps(runs))
    names = [k for k in runs[0] if k not in ('season', 'squad')]
    print(f"{'point GW5-38':16}"+''.join(f'{s:>10}' for s in seasons)+f"{'snit':>10}{'transfers':>11}")
    for name in names:
        per = [np.mean([r[name]['total'] for r in runs if r['season'] == s]) for s in seasons]
        count = np.mean([sum(m['count'] for m in r[name]['moves']) for r in runs])
        print(f'{name:16}'+''.join(f'{v:10.0f}' for v in per)+f'{np.mean(per):10.0f}{count:11.1f}')
    for b in args.compare[1:]:
        a = args.compare[0]
        d = [[r[a]['total']-r[b]['total'] for r in runs if r['season'] == s] for s in seasons]
        low, high = interval(runs, a, b, seasons)
        print(f'{a} minus {b}:', ' '.join(f'{np.mean(x):+.0f}' for x in d), f'| snit {np.mean(d):+.0f} (95 % {low:+.0f} til {high:+.0f}), bedre i {sum(v > 0 for x in d for v in x)} af {len(runs)}')
    for name in strategies:
        moves = [m for r in runs for m in r[name]['moves'] if m['event'] <= LAST_EVENT-HORIZON+1 and not m['gone']]
        print(f'{name}: forventet mod faktisk pr. beslutning over {HORIZON} runder ({len(moves)})')
        for low, high in ((-99, 2), (2, 4), (4, 6), (6, 10), (10, 99)):
            part = [m for m in moves if low <= m['expected'] < high]
            if part:
                real = [m['realized'] for m in part]
                print(f'   {low:>4}–{high:<3} n={len(part):4} forventet {np.mean([m["expected"] for m in part]):5.1f}  faktisk {np.mean(real):5.1f}  positiv {np.mean([v > 0 for v in real]):.0%}')
    print(folder)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

"""Model v4 against v3, with and without odds (rules: notes/model_v4.md).

`--test finished` scores 2025-26 with a training run that never saw it.
`--test running` scores the finished rounds of the current season with the file
the app uses. Run scripts/fetch_history.py, scripts/fetch_historical_odds.py and
scripts/train_model_v4.py first.
"""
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

from fpl_model import model_v4
from fpl_model.backtest.seasons import evaluate_round, load_odds, load_season
from fpl_model.market_blend import CARRY, WEIGHT
from fpl_model.model_evolution import model_v3, model_v4 as v4_settings
from fpl_model.models.baseline import BaselineConfig
from season_backtest import FIRST_ROUND, paired, summary
from train_model_v4 import running_season

PLAIN = {'v3': model_v3(), 'v4': v4_settings()}
MODELS = dict(PLAIN, **{'v3+odds': (model_v3(), WEIGHT, CARRY), 'v4+odds': (v4_settings(), WEIGHT, CARRY)})
HELD_OUT = ROOT/'artifacts/model_v4/without_{season}.npz'
_cache = {}


def job(task):
    root, season, event, draws, trained, models = task
    model_v4.use(trained)
    if season not in _cache:
        _cache[season] = (running_season() if season == 'running' else
                          dict(load_season(root, season), odds=load_odds(root, season)))
    return evaluate_round(_cache[season], event, BaselineConfig(), {n: MODELS[n] for n in models}, draws=draws)


def figures(rows, name):
    """The usual figures plus the error and ranking of the expected points themselves."""
    a, p = np.array([r['actual'] for r in rows], float), np.array([r[name]['points'] for r in rows])
    rounds = np.array([f"{r['season']}/{r['event']}" for r in rows])
    ranking = [np.corrcoef(p[rounds == k], a[rounds == k])[0, 1] for k in np.unique(rounds)]
    return dict(summary(rows, name), point_rmse=float(np.sqrt(((p-a)**2).mean())), correlation=float(np.mean(ranking)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test', choices=('finished', 'running', 'development'), required=True)
    parser.add_argument('--history', type=Path, default=ROOT/'data/historical')
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/model_v4_backtest')
    parser.add_argument('--draws', type=int, default=3000)
    parser.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2)-3))
    args = parser.parse_args(argv)
    if args.test == 'running':
        names, trained = list(PLAIN), str(model_v4.FILE)
        rounds = [('running', e['id']) for e in running_season()['events'] if e['id'] >= FIRST_ROUND]
    else:
        names, trained = list(MODELS), str(HELD_OUT)
        rounds = [(s, e) for s in (('2025-26',) if args.test == 'finished' else ('2023-24', '2024-25')) for e in range(FIRST_ROUND, 39)]
    tasks = [(args.history, s, e, args.draws, trained.format(season=s), names) for s, e in rounds]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for part in pool.map(job, tasks) for r in part]
    result = dict(created_at=datetime.now(timezone.utc).isoformat(), test=args.test, draws=args.draws, seed=42, groups={})
    pairs = [('v4', 'v3')]+([('v4+odds', 'v3+odds'), ('v4+odds', 'v4')] if 'v4+odds' in names else [])
    for label, part in (('alle', rows), ('faste', [r for r in rows if r['regular']])):
        group = result['groups'][label] = dict(n=len(part), models={n: figures(part, n) for n in names}, differences={})
        print(f'\n{label} · {len(part)} rækker')
        for n, values in group['models'].items():
            print(f'  {n:9}', '  '.join(f'{k} {v:.4f}' for k, v in values.items()))
        for new, old in pairs:
            d = group['differences'][f'{new} minus {old}'] = paired(part, 'crps', new, old)
            print(f"  point-CRPS, {new} minus {old}: {d['mean']:+.4f} [{d['low']:+.4f}; {d['high']:+.4f}] · bedre i {d['better']} af {d['rounds']} runder")
    if args.test != 'development':
        d, own = result['groups']['faste']['differences']['v4 minus v3'], result['groups']['faste']['models']
        everyone = result['groups']['alle']['differences']['v4 minus v3']
        checks = dict(better=(d['high'] if args.test == 'finished' else d['mean']) < 0, everyone=everyone['mean'] <= 0, expected_points=own['v4']['point_rmse'] <= own['v3']['point_rmse'],
                      coverage=.70 <= own['v4']['coverage80'] <= .92)
        result.update(checks={k: bool(v) for k, v in checks.items()}, verdict='bestået' if all(checks.values()) else 'ikke bestået')
        print('\nAFGØRELSE:', result['verdict'], result['checks'])
    folder = args.output/f"{args.test}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    folder.mkdir(parents=True)
    (folder/'report.json').write_text(json.dumps(result, indent=1, default=float)+'\n')
    (folder/'rows.json').write_text(json.dumps(rows, default=float))
    print(folder)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

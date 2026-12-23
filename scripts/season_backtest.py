"""Score forecast models on every round of three finished seasons.

Run scripts/fetch_history.py first. Results go to artifacts/season_backtest/.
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

from fpl_model.backtest.seasons import SEASONS, evaluate_round, load_season
from fpl_model.model_evolution import EvolutionConfig
from fpl_model.models.baseline import BaselineConfig

MODELS = {'v1': None, 'v2.1': EvolutionConfig(shared_goals=False, minutes_method='minutes_v2'),
          'v3': EvolutionConfig(shared_goals=False, minutes_method='minutes_v3')}
FIRST_ROUND = 4  # three rounds of history before the first forecast
_cache = {}


def job(task):
    root, season, event, draws = task
    if season not in _cache:
        _cache[season] = load_season(root, season)
    return evaluate_round(_cache[season], event, BaselineConfig(), MODELS, draws=draws)


def summary(rows, name):
    a, m = np.array([r['actual'] for r in rows]), np.array([r['minutes'] for r in rows])
    g = lambda k: np.array([r[name][k] for r in rows])
    return dict(crps=g('crps').mean(), point_mae=abs(g('points')-a).mean(), point_bias=(g('points')-a).mean(),
                minute_mae=abs(g('minutes')-m).mean(), minute_bias=(g('minutes')-m).mean(),
                dnp_brier=((g('dnp')-(m == 0))**2).mean(), coverage80=((a >= g('low')) & (a <= g('high'))).mean())


def paired(rows, metric, new, old, draws=4000, seed=1):
    """Mean new minus old per round with a 95% interval from resampling whole rounds."""
    rounds = {}
    for r in rows:
        score = ((r[new]['crps']-r[old]['crps']) if metric == 'crps' else
                 abs(r[new]['minutes']-r['minutes'])-abs(r[old]['minutes']-r['minutes']))
        rounds.setdefault((r['season'], r['event']), []).append(score)
    values = np.array([np.mean(v) for v in rounds.values()])
    means = np.random.default_rng(seed).choice(values, (draws, len(values))).mean(axis=1)
    return dict(mean=values.mean(), low=np.quantile(means, .025), high=np.quantile(means, .975),
                rounds=len(values), better=int((values < 0).sum()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history', type=Path, default=ROOT/'data/historical')
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/season_backtest')
    parser.add_argument('--draws', type=int, default=1000)
    parser.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2)-3))
    parser.add_argument('--seasons', nargs='+', default=list(SEASONS), choices=SEASONS)
    args = parser.parse_args(argv)
    tasks = [(args.history, s, e, args.draws) for s in args.seasons for e in range(FIRST_ROUND, 39)]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for part in pool.map(job, tasks) for r in part]
    result = dict(created_at=datetime.now(timezone.utc).isoformat(), draws=args.draws, seed=42,
                  history=json.loads((args.history/'manifest.json').read_text()), groups={}, paired={})
    for group, keep in (('alle', lambda r: True), ('faste', lambda r: r['regular'])):
        for season in ('samlet', *args.seasons):
            part = [r for r in rows if keep(r) and season in ('samlet', r['season'])]
            a, m = np.array([r['actual'] for r in part]), np.array([r['minutes'] for r in part])
            table = {name: summary(part, name) for name in MODELS}
            table['gennemsnit'] = dict(point_mae=abs(np.array([r['reference'] for r in part])-a).mean(),
                                       minute_mae=abs(np.array([r['reference_minutes'] for r in part])-m).mean())
            result['groups'][f'{group}/{season}'] = dict(n=len(part), **table)
            print(f'\n{group} · {season} · {len(part)} rækker')
            for name, values in table.items():
                print(f'  {name:11}', '  '.join(f'{k} {v:.3f}' for k, v in values.items()))
    for label, metric, keep in (('point-CRPS, alle', 'crps', lambda r: True), ('point-CRPS, faste', 'crps', lambda r: r['regular']),
                                ('minutfejl, faste', 'minutes', lambda r: r['regular'])):
        for new, old in (('v2.1', 'v1'), ('v3', 'v1'), ('v3', 'v2.1')):
            p = result['paired'][f'{label}: {new} minus {old}'] = paired([r for r in rows if keep(r)], metric, new, old)
            print(f"{label}: {new} minus {old} {p['mean']:+.4f} [{p['low']:+.4f}; {p['high']:+.4f}] · bedre i {p['better']} af {p['rounds']} runder")
    folder = args.output/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True)
    (folder/'report.json').write_text(json.dumps(result, indent=1, default=float)+'\n')
    (folder/'rows.json').write_text(json.dumps(rows, default=float))
    print(folder)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

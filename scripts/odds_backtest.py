"""Model v3 with and without odds on a finished season (rules: notes/odds_blend.md).

Run scripts/fetch_history.py and scripts/fetch_historical_odds.py first.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'scripts'))

from fpl_model.backtest.seasons import SEASONS, evaluate_round, load_odds, load_season, origin_view
from fpl_model.market_blend import CARRY, WEIGHT, archive_round, blended_means, carried
from fpl_model.model_evolution import model_v3
from fpl_model.models.baseline import BaselineConfig
from fpl_model.team_strength import fit_strength
from season_backtest import FIRST_ROUND, paired, summary

MODELS = {'v3': model_v3(), 'v3+odds': (model_v3(), WEIGHT, CARRY)}
MARGIN = .0075
_cache = {}


def goal_errors(data, event):
    """Match goal error (negative Poisson log-likelihood) for this round and the next three."""
    view = origin_view(data, event)
    strength = fit_strength(view['histories'], [f for f in view['fixtures'] if f['finished']])
    rows = []
    for name, weight in (('v3', 0.), ('v3+odds', WEIGHT)):
        market = archive_round(data['odds'], data['fixtures'], event, view['as_of_at'], weight=weight, carry=CARRY)
        moved = carried(strength, market, data['fixtures'])
        for f in data['fixtures']:
            if event <= f['event'] <= event+3:
                means = blended_means(strength, moved, f, market)[0]
                rows.append(dict(model=name, ahead=f['event']-event, odds=f['id'] in market['goals'],
                                 error=sum(m-y*math.log(m) for m, y in zip(means, (f['team_h_score'], f['team_a_score'])))))
    return rows


def job(task):
    root, season, event, draws = task
    if season not in _cache:
        _cache[season] = dict(load_season(root, season), odds=load_odds(root, season))
    return evaluate_round(_cache[season], event, BaselineConfig(), MODELS, draws=draws), goal_errors(_cache[season], event)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history', type=Path, default=ROOT/'data/historical')
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/odds_backtest')
    parser.add_argument('--draws', type=int, default=1000)
    parser.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2)-3))
    parser.add_argument('--seasons', nargs='+', default=['2025-26'], choices=SEASONS)
    args = parser.parse_args(argv)
    with ProcessPoolExecutor(args.workers) as pool:
        parts = list(pool.map(job, [(args.history, s, e, args.draws) for s in args.seasons for e in range(FIRST_ROUND, 39)]))
    rows, goals = [r for p in parts for r in p[0]], [r for p in parts for r in p[1]]
    regular = [r for r in rows if r['regular']]
    result = dict(created_at=datetime.now(timezone.utc).isoformat(), seasons=args.seasons, draws=args.draws, seed=42,
                  weight=WEIGHT, carry=CARRY, history=json.loads((args.history/'manifest.json').read_text()),
                  odds=json.loads((args.history/'odds/manifest.json').read_text()), groups={}, goals={})
    for label, part in (('alle', rows), ('faste', regular)):
        result['groups'][label] = dict(n=len(part), difference=paired(part, 'crps', 'v3+odds', 'v3'),
                                       **{name: summary(part, name) for name in MODELS})
        print(f'\n{label} · {len(part)} rækker')
        for name in MODELS:
            print(f'  {name:9}', '  '.join(f'{k} {v:.4f}' for k, v in result['groups'][label][name].items()))
        d = result['groups'][label]['difference']
        print(f"  point-CRPS, kombi minus v3: {d['mean']:+.4f} [{d['low']:+.4f}; {d['high']:+.4f}] · bedre i {d['better']} af {d['rounds']} runder")
    for label, keep in (('næste runde', lambda r: r['ahead'] == 0), ('1-3 runder senere', lambda r: r['ahead'] > 0)):
        result['goals'][label] = {n: float(np.mean([r['error'] for r in goals if r['model'] == n and keep(r)])) for n in MODELS}
        print(f'målfejl, {label}:', result['goals'][label])
    first = [r for r in goals if r['ahead'] == 0 and r['model'] == 'v3']
    print('kampe med odds før deadline:', sum(r['odds'] for r in first), 'af', len(first))
    d, own = result['groups']['faste']['difference'], result['groups']['faste']['v3+odds']
    allowed = .70 <= own['coverage80'] <= .90 and result['groups']['alle']['difference']['mean'] <= .003
    result['verdict'] = ('ikke bestået' if not allowed or d['mean'] > 0 or d['high'] >= MARGIN else
                         'bedre' if d['high'] < 0 else 'mindst lige så god')
    print('AFGØRELSE:', result['verdict'])
    folder = args.output/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True)
    (folder/'report.json').write_text(json.dumps(result, indent=1, default=float)+'\n')
    print(folder)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

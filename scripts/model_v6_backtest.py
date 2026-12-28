"""Model v6 against v5 and v4 as the app uses them (rules: notes/model_search.md).

Everyone gets what FPL showed in the hours before each past deadline. `--test
development` uses 2023-24 and 2024-25, `finished` uses 2025-26, each scored by a
training run that never saw it, and `running` scores this season with the file
the app uses.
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

from fpl_model import model_v4, model_v5, model_v6
from fpl_model.backtest.seasons import evaluate_round, load_crowd
from fpl_model.market_blend import CARRY, WEIGHT
from fpl_model.model_evolution import model_v4 as v4_settings, model_v5 as v5_settings, model_v6 as v6_settings
from fpl_model.models.baseline import BaselineConfig
from model_v4_backtest import figures
from model_v5_backtest import season_data
from season_backtest import FIRST_ROUND, paired

PLAIN = {'v4': v4_settings(), 'v5': v5_settings(), 'v6': v6_settings()}
MODELS = dict(PLAIN, **{f'{n}+odds': (m, WEIGHT, CARRY) for n, m in PLAIN.items()})
AHEAD = 3
_crowd = {}


def job(task):
    season, event, ahead, draws, held_out = task
    for module, name in ((model_v4, 'model_v4'), (model_v5, 'model_v5'), (model_v6, 'model_v6')):
        module.use(ROOT/f'artifacts/{name}/without_{season}.npz' if held_out else None)
    data = season_data(season)
    if season not in _crowd:
        _crowd[season] = load_crowd(ROOT/'data/historical', data['season'])
    models = MODELS if ahead == 0 and 'odds' in data else PLAIN
    rows = evaluate_round(dict(data, crowd=_crowd[season]), event, BaselineConfig(), models, draws=draws, ahead=ahead)
    return [dict(r, ahead=ahead) for r in rows]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test', choices=('finished', 'running', 'development'), required=True)
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/model_v6_backtest')
    parser.add_argument('--draws', type=int, default=3000)
    parser.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2)-1))
    args = parser.parse_args(argv)
    seasons = dict(development=('2023-24', '2024-25'), finished=('2025-26',), running=('running',))[args.test]
    last = {s: max(e['id'] for e in season_data(s)['events']) for s in seasons}
    tasks = [(s, e, a, args.draws, args.test != 'running') for a in range(AHEAD+1) for s in seasons for e in range(FIRST_ROUND, last[s]-a+1)]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for part in pool.map(job, tasks) for r in part]
    result = dict(created_at=datetime.now(timezone.utc).isoformat(), test=args.test, draws=args.draws, seed=42, groups={})

    def group(label, part, pairs):
        names = sorted({n for pair in pairs for n in pair})
        out = result['groups'][label] = dict(n=len(part), models={n: figures(part, n) for n in names}, differences={})
        print(f'\n{label} · {len(part)} rækker')
        for n, values in out['models'].items():
            print(f'  {n:8}', '  '.join(f'{k} {v:.4f}' for k, v in values.items()))
        for new, old in pairs:
            d = out['differences'][f'{new} minus {old}'] = paired(part, 'crps', new, old)
            print(f"  point-CRPS, {new} minus {old}: {d['mean']:+.4f} [{d['low']:+.4f}; {d['high']:+.4f}] · bedre i {d['better']} af {d['rounds']} runder")
        return out

    first, later = [r for r in rows if r['ahead'] == 0], [r for r in rows if r['ahead']]
    regular = lambda part: [r for r in part if r['regular']]
    pairs = [('v6', 'v5'), ('v6', 'v4')]
    odds = pairs+([('v6+odds', 'v5+odds'), ('v6+odds', 'v4+odds')] if 'v6+odds' in first[0] else [])
    everyone, own = group('næste runde, alle', first, odds), group('næste runde, faste', regular(first), odds)
    ahead = group('1-3 runder frem, alle', later, pairs)
    group('1-3 runder frem, faste', regular(later), pairs)
    if args.test != 'development':
        d = lambda g: g['differences']['v6 minus v5']
        checks = dict(next_round=d(everyone)['high' if args.test == 'finished' else 'mean'] < 0, regulars=d(own)['mean'] <= 0,
                      later_rounds=d(ahead)['mean'] <= 0, expected_points=own['models']['v6']['point_rmse'] <= own['models']['v5']['point_rmse'],
                      coverage=.70 <= own['models']['v6']['coverage80'] <= .92)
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

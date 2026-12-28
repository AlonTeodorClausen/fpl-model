"""Model v5 against v4 as the app uses it (rules: notes/model_v5.md).

Both get FPL's status from the hours before each past deadline. v4 multiplies
its chances with FPL's percentage, as in the app; v5 has learned what the status
means. `--test development` uses 2023-24 and 2024-25, `finished` uses 2025-26,
each scored by a training run that never saw it, and `running` scores this season
with the file the app uses.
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

from fpl_model import model_v4, model_v5
from fpl_model.backtest.seasons import evaluate_round, load_odds, load_season, load_status, origin_view
from fpl_model.label_contracts import utc
from fpl_model.market_blend import CARRY, WEIGHT
from fpl_model.model_evolution import model_v4 as v4_settings, model_v5 as v5_settings
from fpl_model.models.baseline import BaselineConfig
from fpl_model.status_signals import status_table
from model_v4_backtest import figures
from season_backtest import FIRST_ROUND, paired
from train_model_v4 import running_season

PLAIN = {'v4': v4_settings(), 'v5': v5_settings()}
MODELS = dict(PLAIN, **{'v4+odds': (v4_settings(), WEIGHT, CARRY), 'v5+odds': (v5_settings(), WEIGHT, CARRY)})
AHEAD = 3
_cache = {}


def season_data(season):
    if season not in _cache:
        root = ROOT/'data/historical'
        if season == 'running':
            data = running_season()
            _cache[season] = dict(data, status=load_status(root, data['season']))
        else:
            _cache[season] = dict(load_season(root, season), odds=load_odds(root, season), status=load_status(root, season))
    return _cache[season]


def job(task):
    season, event, ahead, draws, held_out = task
    model_v4.use(ROOT/f'artifacts/model_v4/without_{season}.npz' if held_out else None)
    model_v5.use(ROOT/f'artifacts/model_v5/without_{season}.npz' if held_out else None)
    data = season_data(season)
    models = MODELS if ahead == 0 and 'odds' in data else PLAIN
    rows = evaluate_round(data, event, BaselineConfig(), models, draws=draws, ahead=ahead)
    view = origin_view(data, event)
    status = status_table(view['players'], view['histories'], utc(view['status_at']))
    for r in rows:
        s = status.loc[r['player_id']] if r['player_id'] in status.index else None  # no match in the round of the forecast
        regular = s is not None and s.before_start >= .75
        r.update(ahead=ahead, started=sum(x['starts'] for x in data['by_round'][r['player_id'], r['event']]) > 0,
                 returning=bool(regular and s.missing and s.chance == 1 and s.explained), absent=bool(regular and s.chance == 0))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test', choices=('finished', 'running', 'development'), required=True)
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/model_v5_backtest')
    parser.add_argument('--draws', type=int, default=3000)
    parser.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2)-2))
    args = parser.parse_args(argv)
    seasons = dict(development=('2023-24', '2024-25'), finished=('2025-26',), running=('running',))[args.test]
    last = {s: max(e['id'] for e in season_data(s)['events']) for s in seasons}
    tasks = [(s, e, a, args.draws, args.test != 'running') for a in range(AHEAD+1) for s in seasons for e in range(FIRST_ROUND, last[s]-a+1)]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for part in pool.map(job, tasks) for r in part]
    result = dict(created_at=datetime.now(timezone.utc).isoformat(), test=args.test, draws=args.draws, seed=42, groups={})

    def group(label, part, names, pairs):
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
    names, pairs = list(PLAIN), [('v5', 'v4')]
    odds = ([n for n in MODELS if n in first[0]], pairs+[('v5+odds', 'v4+odds')]) if 'v5+odds' in first[0] else (names, pairs)
    everyone, own = group('næste runde, alle', first, *odds), group('næste runde, faste', regular(first), *odds)
    ahead, ahead_own = group('1-3 runder frem, alle', later, names, pairs), group('1-3 runder frem, faste', regular(later), names, pairs)
    group('faste før, meldt klar igen', [r for r in first if r['returning']], names, pairs)
    group('faste før, ude nu, 1-3 runder frem', [r for r in later if r['absent']], names, pairs)
    if args.test != 'development':
        d = lambda g: g['differences']['v5 minus v4']
        limit = 'high' if args.test == 'finished' else 'mean'
        checks = dict(next_round=d(everyone)[limit] < 0, regulars=d(own)['mean'] <= 0, later_rounds=d(ahead)[limit] < 0,
                      expected_points=own['models']['v5']['point_rmse'] <= own['models']['v4']['point_rmse'],
                      coverage=.70 <= own['models']['v5']['coverage80'] <= .92)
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

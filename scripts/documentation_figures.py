"""The comparison on the Dokumentation page: every model on the rows of v5's final test (2025-26).

Everyone knows FPL's status from before the deadline. The simple average is the
player's mean points so far times FPL's chance of playing. Reads the rows that
scripts/model_v5_backtest.py --test finished has saved; it decides nothing.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'scripts'))

from fpl_model.backtest.seasons import app_factors, evaluate_round, origin_view
from fpl_model.model_evolution import model_v3
from fpl_model.models.baseline import BaselineConfig
from model_v5_backtest import season_data

EARLIER = {'v3': model_v3(), 'v1': None}
SEASON = '2025-26'


def job(event):
    data = season_data(SEASON)
    factors = app_factors(origin_view(data, event)['players'], False)
    rows = evaluate_round(data, event, BaselineConfig(), EARLIER, draws=3000)
    return {(event, r['player_id']): dict({n: r[n]['points'] for n in EARLIER}, simple=r['reference']*factors.get(r['player_id'], 1.))
            for r in rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=2)
    args = parser.parse_args(argv)
    saved = sorted((ROOT/'artifacts/model_v5_backtest').glob('finished_*/rows.json'))[-1]
    rows = [r for r in json.loads(saved.read_text()) if not r['ahead']]
    with ProcessPoolExecutor(args.workers) as pool:
        earlier = {k: v for part in pool.map(job, sorted({r['event'] for r in rows})) for k, v in part.items()}
    assert len(earlier) == len(rows)
    names = [n for n in ('v5+odds', 'v5', 'v4+odds', 'v4') if n in rows[0]]
    for label, part in (('alle', rows), ('faste', [r for r in rows if r['regular']])):
        actual = np.array([r['actual'] for r in part], float)
        rmse = lambda p: float(np.sqrt(np.mean((np.array(p)-actual)**2)))
        figures = {n: rmse([r[n]['points'] for r in part]) for n in names}
        figures.update({n: rmse([earlier[r['event'], r['player_id']][n] for r in part]) for n in ('v3', 'v1', 'simple')})
        print(f'RMSE, {label} · {len(part)} rækker', '  '.join(f'{n} {v:.3f}' for n, v in figures.items()))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

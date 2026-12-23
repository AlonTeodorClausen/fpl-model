"""Train the v3 playing-time coefficients on 2023-24 and 2024-25. 2025-26 is never read."""
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))

from fpl_model.backtest.seasons import load_season, origin_view
from fpl_model.minutes_v2 import FULL_MATCH_MINUTES, _sorted
from fpl_model.minutes_v3 import MAX_AHEAD, NAMES, features

TRAINING = ('2023-24', '2024-25')
RIDGE = 3.


def rows(task):
    season, event = task
    data = load_season(ROOT/'data/historical', season)
    view = origin_view(data, event)
    own = {}
    for r in view['histories']:
        own.setdefault(r['player_id'], []).append(r)
    out = []
    for p in view['players']:
        if p['id'] not in view['usable'] or not p['can_select']:
            continue
        x = features(_sorted(own[p['id']]), p['element_type'])
        for target in range(event, min(event+MAX_AHEAD+1, 39)):
            out += [(target-event, r['starts'], r['minutes'], *x)
                    for r in data['by_round'].get((p['id'], target), []) if r['team_id'] == p['team']]
    return out


def fit(x, y):
    b, penalty = np.zeros(x.shape[1]), np.eye(x.shape[1])*RIDGE
    penalty[0, 0] = 0
    for _ in range(50):
        p = 1/(1+np.exp(-x@b))
        step = np.linalg.solve((x*(p*(1-p))[:, None]).T@x+penalty, x.T@(y-p)-penalty@b)
        b += step
        if abs(step).max() < 1e-8:
            return [round(float(v), 5) for v in b]
    raise RuntimeError('Træningen konvergerede ikke.')


def main():
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2)-3)) as pool:
        data = np.array([r for part in pool.map(rows, [(s, e) for s in TRAINING for e in range(4, 39)]) for r in part])
    ahead, start, minutes, x = data[:, 0], data[:, 1], data[:, 2], data[:, 3:]
    models = dict(start=[], sub_given_no_start=[], full_given_start=[])
    for h in range(MAX_AHEAD+1):
        now = ahead == h
        models['start'].append(fit(x[now], start[now]))
        bench = now & (start == 0)
        models['sub_given_no_start'].append(fit(x[bench], (minutes[bench] > 0).astype(float)))
        started = now & (start == 1)
        models['full_given_start'].append(fit(x[started], (minutes[started] >= FULL_MATCH_MINUTES).astype(float)))
    source = json.loads((ROOT/'data/historical/manifest.json').read_text())['commit']
    (ROOT/'src/fpl_model/minutes_v3.json').write_text(json.dumps(dict(
        trained_on=list(TRAINING), rounds='GW4–38', rows=len(data), ridge=RIDGE, source_commit=source,
        features=list(NAMES), models=models), ensure_ascii=False, indent=1)+'\n')
    print(len(data), 'rækker')


if __name__ == '__main__':
    main()

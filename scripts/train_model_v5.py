"""Train the playing-time part of model v5 on finished seasons (rules: notes/model_v5.md).

Needs scripts/fetch_history.py and scripts/fetch_status_history.py. `--without`
leaves one season out completely and saves apart from the file the app uses.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'scripts'))

from fpl_model import model_v4, model_v5
from fpl_model.backtest.seasons import load_status, origin_view
from fpl_model.label_contracts import utc
from fpl_model.learners import fit_linear, fit_trees
from fpl_model.player_signals import FULL_MATCH, MINUTES, player_table, rest_days
from fpl_model.status_signals import GONE, SIGNALS, for_round, status_table
from train_model_v4 import FIRST, SEASONS, season

WORKERS = max(1, (os.cpu_count() or 2)-2)
TREES = dict(trees=250, rate=.05)
AHEAD = (*range(model_v5.SEPARATE+1), 4, 6, model_v5.FURTHEST)  # neighbouring rounds are nearly the same rows
_status = {}


def with_status(name):
    data, previous = season(name)
    if name not in _status:
        _status[name] = load_status(ROOT/'data/historical', name)
    return dict(data, status=_status[name]), previous


def deadline_table(data, event, previous):
    """One row per player and match for the coming rounds, knowing only what was known at the deadline."""
    view = origin_view(data, event)
    past = [f for f in view['fixtures'] if f['finished']]
    players = player_table(view['players'], view['histories'], past, view['usable'], previous)
    rest, status = rest_days(data['fixtures']), {p['id']: p.get('status') for p in view['players']}
    known = status_table(view['players'], view['histories'], utc(view['status_at']))
    record = players[[c for c in MINUTES if c not in ('rest', 'next_match')]]
    parts = []
    for target in (event+a for a in AHEAD if event+a <= max(e['id'] for e in data['events'])):
        fixtures = sorted((f for f in data['fixtures'] if f['event'] == target), key=lambda f: f['id'])
        kickoffs, rows = {}, []
        for f in fixtures:
            for team in (f['team_h'], f['team_a']):
                kickoffs.setdefault(team, utc(f['kickoff_time']))
                for i in players.index[players.team == team]:
                    real = next((r for r in data['by_round'].get((i, target), []) if r['fixture_id'] == f['id']), None)
                    if real is not None and real['team_id'] == team:
                        rows.append((i, *rest[f['id'], team], real['starts'], real['minutes']))
        if rows:
            own = pd.DataFrame(rows, columns=['player_id', 'rest', 'next_match', 'real_starts', 'real_minutes'])
            parts.append(own.join(record, on='player_id').join(for_round(known, kickoffs), on='player_id').assign(ahead=target-event, event=event))
    t = pd.concat(parts, ignore_index=True)
    return t[[status[i] != GONE for i in t.player_id]]


def table(task):
    name, event = task
    data, previous = with_status(name)
    return deadline_table(data, event, previous).assign(season=name)


def tables(names):
    tasks = [(s, e) for s in names for e in range(FIRST.get(s, (1, 4))[1], 39)]
    with ProcessPoolExecutor(WORKERS) as pool:
        return pd.concat(pool.map(table, tasks), ignore_index=True)


def fit(task):
    name, x, y = task
    return name, dict(line=fit_linear(x, y, 'logit', ridge=3.), trees=fit_trees(x, y, **TREES))


def tasks_for(run, data):
    for group in (*range(model_v5.SEPARATE+1), 'later'):
        d = data[data.ahead > model_v5.SEPARATE] if group == 'later' else data[data.ahead == group]
        x = d[list(SIGNALS)].to_numpy(float)
        if group == 'later':
            x = np.column_stack([x, d.ahead.to_numpy(float)])
        start, minutes = d.real_starts.to_numpy(), d.real_minutes.to_numpy()
        for name, keep, y in (('start', start >= 0, start), ('sub_given_no_start', start == 0, minutes > 0),
                              ('full_given_start', start == 1, minutes >= FULL_MATCH)):
            yield (run, f'{name}_{group}'), x[keep], y[keep].astype(float)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--without', nargs='*', default=[], choices=SEASONS, help='One extra training run per season named')
    args = parser.parse_args(argv)
    if args.without:
        runs = [([s for s in SEASONS if s != left], ROOT/f'artifacts/model_v5/without_{left}.npz') for left in args.without]
    else:
        runs = [(list(SEASONS), model_v5.FILE)]
    data = tables(sorted({s for names, _ in runs for s in names}))
    source = json.loads((ROOT/'data/historical/status/manifest.json').read_text())['commit']
    tasks = [t for k, (names, _) in enumerate(runs) for t in tasks_for(k, data[data.season.isin(names)])]
    with ProcessPoolExecutor(WORKERS) as pool:  # the largest first, so nothing waits for one long task at the end
        models = dict(pool.map(fit, sorted(tasks, key=lambda t: -len(t[2]))))
    for k, (names, output) in enumerate(runs):
        output.parent.mkdir(parents=True, exist_ok=True)
        rows = int(data.season.isin(names).sum())
        model_v4.save(output, {name: m for (run, name), m in models.items() if run == k}, {}, {},
                      dict(trained_on=names, rows=rows, status_commit=source))
        print(output.name, rows, 'rækker', f'{output.stat().st_size/1e6:.1f} MB')


if __name__ == '__main__':
    main()

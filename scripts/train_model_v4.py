"""Train model v4 on finished seasons (rules: notes/model_v4.md).

The table comes from the same code as a live forecast, so a training row knows
only what was known at that deadline. `--output` keeps a test run apart from
the file the app uses. `--without 2025-26` leaves that season out completely; the
chance of defensive points then comes from the running season instead. `--without
2022-23` is for replaying that season (notes/points_hits.md).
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

from fpl_model import model_v4
from fpl_model.backtest.seasons import from_snapshot, load_season, origin_view
from fpl_model.learners import fit_classes, fit_linear, fit_trees, linear_predict
from fpl_model.player_signals import (BONUS, DEFENSIVE, FULL_MATCH, MINUTES, RATES, bonus_inputs, match_columns, player_table,
                                      rest_days, season_totals, threshold)
from fpl_model.team_strength import fit_strength, fixture_means

# Starts and xG exist from GW16 of 2022-23; forecasts there start four rounds later.
FIRST = {'2022-23': (16, 20)}
SEASONS = ('2022-23', '2023-24', '2024-25', '2025-26')
BEFORE = {'2023-24': '2022-23', '2024-25': '2023-24', '2025-26': '2024-25'}
OUTCOMES = ('minutes', 'starts', 'total_points', 'goals_scored', 'assists', 'saves', 'bonus', 'goals_conceded', 'yellow_cards',
            'red_cards', 'own_goals', 'penalties_missed', 'penalties_saved', 'defensive_contribution')
_cache = {}


def running_season():
    """Finished rounds of this season from the newest complete official data on this machine."""
    from fpl_model.autopilot import SEASON, snapshot_paths
    from fpl_model.quick_refresh import load_current_inputs, select_history_snapshot
    paths = snapshot_paths(ROOT/'data/raw')
    for context in sorted(paths, reverse=True):
        try:
            return from_snapshot(load_current_inputs(context, select_history_snapshot(paths, context, season=SEASON), season=SEASON))
        except ValueError:
            continue
    raise SystemExit('Ingen komplette data for denne sæson.')


def season(name):
    if name not in _cache:
        data = load_season(ROOT/'data/historical', name, FIRST.get(name, (1, 4))[0])
        _cache[name] = data, totals(BEFORE[name]) if name in BEFORE else {}
    return _cache[name]


def totals(name):
    data = load_season(ROOT/'data/historical', name, FIRST.get(name, (1, 4))[0])
    return season_totals(data['histories'], {p['id']: p['code'] for p in data['players']})


def table(task):
    """One row per player and match for a deadline and the next three rounds."""
    name, event = task
    data, previous = season(name)
    return deadline_table(data, event, previous).assign(season=name)


def deadline_table(data, event, previous):
    view = origin_view(data, event)
    past = [f for f in view['fixtures'] if f['finished']]
    players = player_table(view['players'], view['histories'], past, view['usable'], previous)
    strength, rest = fit_strength(view['histories'], past), rest_days(data['fixtures'])
    parts = []
    for target in range(event, min(event+model_v4.MAX_AHEAD+1, max(e['id'] for e in data['events'])+1)):
        matches = []
        for f in (f for f in data['fixtures'] if f['event'] == target):
            goals, factor, _ = fixture_means(strength, f)
            for side, team in enumerate((f['team_h'], f['team_a'])):
                for player_id in players.index[players.team == team]:
                    real = next((r for r in data['by_round'].get((player_id, target), []) if r['fixture_id'] == f['id']), None)
                    if real is not None and real['team_id'] == team:
                        matches.append((player_id, goals[side], goals[1-side], factor[side], strength['attack'].get(team, 1.), side == 0,
                                        rest[f['id'], team], f['id'], [real.get(k, 0.) for k in OUTCOMES]))
        if matches:
            ids, own, opponent, factor, attack, home, days, fixture, real = zip(*matches)
            part = match_columns(players.loc[list(ids)], own, opponent, factor, attack, home, days)
            parts.append(part.assign(ahead=target-event, event=event, fixture_id=fixture,
                                     **{'real_'+k: v for k, v in zip(OUTCOMES, np.array(real, float).T)}))
    return pd.concat(parts).reset_index()


def tables(names, workers=max(1, (os.cpu_count() or 2)-3)):
    tasks = [(s, e) for s in names for e in range(FIRST.get(s, (1, 4))[1], 39)]
    with ProcessPoolExecutor(workers) as pool:
        return pd.concat(pool.map(table, tasks), ignore_index=True)


def fit_chance(task):
    name, x, y = task
    return name, dict(line=fit_linear(x, y, 'logit', ridge=3.), trees=fit_trees(x, y))


def train(data, defence, workers=max(1, (os.cpu_count() or 2)-3)):
    """All models from one table; `defence` has the seasons with points for defensive contributions."""
    tasks = []
    for ahead in range(model_v4.MAX_AHEAD+1):
        d = data[data.ahead == ahead]
        x, start, minutes = d[list(MINUTES)].to_numpy(float), d.real_starts.to_numpy(), d.real_minutes.to_numpy()
        for name, keep, y in (('start', start >= 0, start), ('sub_given_no_start', start == 0, minutes > 0),
                              ('full_given_start', start == 1, minutes >= FULL_MATCH)):
            tasks.append((f'{name}_{ahead}', x[keep], y[keep].astype(float)))
    with ProcessPoolExecutor(workers) as pool:
        models = dict(pool.map(fit_chance, tasks))
    played = data[(data.ahead == 0) & (data.real_minutes > 0)]
    log_time, sub = np.log(played.real_minutes.to_numpy()/90), (played.real_starts == 0).to_numpy()
    constants = {}
    for name, columns in RATES.items():
        real = {'goals': 'goals_scored'}.get(name, name)
        keep = (played.position == 1).to_numpy() if name == 'saves' else np.ones(len(played), bool)
        x, y = played.loc[keep, list(columns)].to_numpy(float), played.loc[keep, 'real_'+real].to_numpy()
        models[name] = dict(line=fit_linear(x, y, 'poisson', ridge=10., offset=log_time[keep]))
        if name in ('goals', 'assists'):
            expected = np.exp(linear_predict(models[name]['line'], x)+log_time)
            constants['sub_'+name] = float(y[sub].sum()/expected[sub].sum())
    x = bonus_inputs(played[list(BONUS)].to_numpy(float), played.position.to_numpy(), played.real_goals_scored, played.real_assists,
                     played.real_goals_conceded == 0, played.real_minutes >= 60)
    models['bonus'] = dict(line=fit_classes(x, played.real_bonus.to_numpy(), ridge=5.))
    for name in ('red_cards', 'own_goals', 'penalties_missed', 'penalties_saved'):
        everyone = played['real_'+name].sum()/played.real_minutes.sum()*90
        constants[name] = {}
        for p in (1, 2, 3, 4):
            d = played[played.position == p]
            constants[name][str(p)] = float((d['real_'+name].sum()+50*(everyone if name != 'penalties_saved' else 0))/(d.real_minutes.sum()/90+50))
    if defence is None:  # no season with defensive points among the training seasons
        return models, constants
    d = defence[(defence.ahead == 0) & (defence.real_minutes > 0) & (defence.position > 1)]
    hit = d.real_defensive_contribution >= [threshold(p) for p in d.position]
    x = np.column_stack([d[list(DEFENSIVE)].to_numpy(float), np.log(d.real_minutes/90)])
    models['defensive'] = dict(line=fit_linear(x, hit.to_numpy(float), 'logit', ridge=5.))
    return models, constants


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--without', choices=('2022-23', '2025-26'))
    args = parser.parse_args(argv)
    seasons = [s for s in SEASONS if s != args.without]
    data = tables(seasons)
    if args.without == '2022-23':  # no points for defensive contributions then, and no earlier season to know
        defence, defended = data[data.season == '2025-26'], '2025-26'
        output = ROOT/'artifacts/model_v4/without_2022-23.npz'
    elif args.without:
        now = running_season()
        rounds = [e['id'] for e in now['events'] if e['id'] >= 4]
        defence = pd.concat([deadline_table(now, e, totals(args.without)) for e in rounds], ignore_index=True)
        output, defended = ROOT/f'artifacts/model_v4/without_{args.without}.npz', f'2026-27 GW{rounds[0]}-{rounds[-1]}'
        output.parent.mkdir(parents=True, exist_ok=True)
    else:
        defence, output, defended = data[data.season == '2025-26'], model_v4.FILE, '2025-26'
    models, constants = train(data, defence)
    source = json.loads((ROOT/'data/historical/manifest.json').read_text())['commit']
    before = None if args.without == '2022-23' else seasons[-1]
    model_v4.save(output, models, constants, totals(before) if before else {},
                  dict(trained_on=seasons, defensive_points_from=defended, rows=len(data), source_commit=source, previous_season=before))
    print(len(data), 'rækker', constants)


if __name__ == '__main__':
    main()

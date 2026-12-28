"""Train model v6 on finished seasons (rules and results: notes/model_search.md).

Needs scripts/fetch_history.py, scripts/fetch_status_history.py and the matching
runs of train_model_v4.py. `--without` makes one extra run per season named, which
never sees that season and is saved apart from the file the app uses.

The correction of the point spread learns from forecasts of seasons the
playing-time models had not seen; otherwise it would learn their overconfidence.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
sys.path.insert(0, str(ROOT/'scripts'))

from fpl_model import exact_points as exact, model_v4, model_v6
from fpl_model.backtest.seasons import load_crowd, origin_view
from fpl_model.crowd_signals import COMPETITION, competition, crowd_table
from fpl_model.label_contracts import utc
from fpl_model.learners import classes_predict, fit_linear, fit_trees, linear_predict
from fpl_model.player_signals import BONUS, DEFENSIVE, FULL_MATCH, RATES, bonus_inputs, match_columns, player_table, rest_days
from fpl_model.small_nets import fit_net
from fpl_model.status_signals import GONE, for_round, status_table
from fpl_model.team_strength import fit_strength, fixture_means
from train_model_v4 import FIRST, SEASONS
from train_model_v5 import TREES, with_status

WORKERS = max(1, (os.cpu_count() or 2)-1)
KEY = ['season', 'event', 'player_id']
RIDGE = 10_000.  # the correction stays small unless many forecasts agree on it
_crowd = {}


def deadline(task):
    """What was known about every player at one deadline, and what happened in each match of the round."""
    name, event = task
    data, previous = with_status(name)
    if name not in _crowd:
        _crowd[name] = load_crowd(ROOT/'data/historical', name)
    view = origin_view(dict(data, crowd=_crowd[name]), event)
    past = [f for f in view['fixtures'] if f['finished']]
    players = player_table(view['players'], view['histories'], past, view['usable'], previous)
    status = {p['id']: p.get('status') for p in view['players']}
    players = players[[status[i] != GONE for i in players.index]]
    strength, rest = fit_strength(view['histories'], past), rest_days(data['fixtures'])
    kickoffs, days, matches = {}, {}, []
    for f in sorted((f for f in data['fixtures'] if f['event'] == event), key=lambda f: f['id']):
        goals, factor, _ = fixture_means(strength, f)
        for side, team in enumerate((f['team_h'], f['team_a'])):
            kickoffs.setdefault(team, utc(f['kickoff_time']))
            days.setdefault(team, rest[f['id'], team])
            for i in players.index[players.team == team]:
                real = next((r for r in data['by_round'].get((i, event), []) if r['fixture_id'] == f['id']), None)
                if real is not None and real['team_id'] == team:
                    matches.append((i, goals[side], goals[1-side], factor[side], strength['attack'].get(team, 1.), side == 0,
                                    rest[f['id'], team], real['starts'], real['minutes'], real['total_points']))
    ids, own, opponent, factor, attack, home, gap, starts, minutes, points = zip(*matches)
    rows = match_columns(players.loc[list(ids)], own, opponent, factor, attack, home, gap)
    rows = rows.assign(real_starts=starts, real_minutes=minutes, real_points=points, season=name, event=event).reset_index()
    squad = players[players.team.isin(list(kickoffs))]
    gaps = np.array([days[t] for t in squad.team])
    known = for_round(status_table(view['players'], view['histories'], utc(view['status_at'])), kickoffs)
    crowd = crowd_table(view['players'], squad.index)
    table = squad.assign(rest=gaps[:, 0], next_match=gaps[:, 1], places=squad.rival_form+squad.start_form)
    table = table.join(known[[c for c in known if c not in table]]).join(crowd[[c for c in crowd if c not in table]])
    return rows, table[['team', 'position', 'places', *model_v6.KNOWN]].assign(season=name, event=event).reset_index()


def targets(rows):
    start, minutes = rows.real_starts.to_numpy(), rows.real_minutes.to_numpy()
    return dict(start=(start >= 0, start), sub_given_no_start=(start == 0, minutes > 0), full_given_start=(start == 1, minutes >= FULL_MATCH))


def fit_first(x, y):
    return dict(line=fit_linear(x, y, 'logit', ridge=3.), **{f'net{k}': fit_net(x, y, seed=k) for k in range(model_v6.FIRST_NETS)})


def first_stage(task):
    """First guesses for every player; the training seasons get theirs from a guess that never saw them."""
    folder, seasons = task
    rows, squad = (pd.read_pickle(Path(folder)/f'{n}.pkl') for n in ('rows', 'squad'))
    at = pd.MultiIndex.from_frame(squad[KEY]).get_indexer(pd.MultiIndex.from_frame(rows[KEY]))
    known, y = squad[list(model_v6.KNOWN)].to_numpy(float), rows.real_starts.to_numpy(float)
    learn, own = rows.season.isin(seasons).to_numpy(), squad.season.to_numpy()
    model = fit_first(known[at][learn], y[learn])
    guess = model_v6.first_chance(dict(first_start=model), known)
    for s in seasons:
        rest = learn & (rows.season != s).to_numpy()
        guess[own == s] = model_v6.first_chance(dict(first_start=fit_first(known[at][rest], y[rest])), known[own == s])
    rivals = pd.concat([competition(guess[g], squad.places.to_numpy()[g], squad.team.to_numpy()[g], squad.position.to_numpy()[g]).set_index(g)
                        for g in squad.groupby(['season', 'event']).indices.values()]).sort_index()
    return seasons, model, rivals.to_numpy(float)


def second_stage(task):
    """One of the three chances, learned on the named seasons and returned for every row."""
    folder, seasons, name, rivals = task
    rows, squad = (pd.read_pickle(Path(folder)/f'{n}.pkl') for n in ('rows', 'squad'))
    at = pd.MultiIndex.from_frame(squad[KEY]).get_indexer(pd.MultiIndex.from_frame(rows[KEY]))
    x = np.column_stack([squad[list(model_v6.KNOWN)].to_numpy(float), rivals])[at]
    keep, y = targets(rows)[name]
    learn, y = rows.season.isin(seasons).to_numpy() & keep, y.astype(float)
    model = dict(line=fit_linear(x[learn], y[learn], 'logit', ridge=3.), trees=fit_trees(x[learn], y[learn], **TREES),
                 **{f'net{k}': fit_net(x[learn], y[learn], seed=k) for k in range(model_v6.NETS)})
    return (seasons, name), model, model_v6.chance(model, x)


def given_play(rows, chances, models, constants, defensive):
    """v4's exact point distribution for players who play, with the new chances of playing time."""
    position, start = rows.position.to_numpy(), chances['start']
    q = dict(p_start=start, p_sub=(1-start)*chances['sub_given_no_start'], p_full=chances['full_given_start'],
             early_exit_minutes=rows.early_exit_minutes.to_numpy(float), sub_minutes=rows.sub_minutes.to_numpy(float),
             opponent_goals=np.exp(rows.opponent_goals.to_numpy()),
             **{k: np.array([constants[k][str(p)] for p in position]) for k in ('red_cards', 'own_goals', 'penalties_missed', 'penalties_saved')},
             **{k: np.full(len(rows), constants[k]) for k in ('sub_goals', 'sub_assists')},
             **{k: np.exp(linear_predict(models[k]['line'], rows[list(c)].to_numpy(float))) for k, c in RATES.items()})
    signs = rows[list(BONUS)].to_numpy(float)
    bonus = lambda g, a, c, long, i: classes_predict(models['bonus']['line'], bonus_inputs(signs[i], position[i], g, a, c, long))
    extra = model_v4.defensive_chance(models['defensive']['line'], rows[list(DEFENSIVE)].to_numpy(float)) if defensive else None
    return exact.point_distribution(position, q, bonus, defensive=extra)[0], q


def fit_shape(distribution, signs, points, ridge=RIDGE):
    centre, spread = signs.mean(axis=0), signs.std(axis=0)+1e-9
    z, shape = np.column_stack([np.ones(len(signs)), (signs-centre)/spread]), model_v6.shapes()
    before, hit = np.log(np.maximum(distribution, 1e-9)), np.asarray(points, int)-exact.LOWEST

    def loss(b):
        b = b.reshape(z.shape[1], -1)
        e = before+(z@b)@shape.T
        p = np.exp(e-e.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        return (-np.log(np.maximum(p[np.arange(len(hit)), hit], 1e-12)).sum()+.5*ridge*(b**2).sum(),
                (z.T@(p@shape-shape[hit])+ridge*b).ravel())

    fit = minimize(loss, np.zeros(z.shape[1]*shape.shape[1]), jac=True, method='L-BFGS-B', options=dict(maxiter=150))
    return dict(centre=centre, spread=spread, weights=fit.x.reshape(z.shape[1], -1))


def shape_job(task):
    """The correction for one run: each of its seasons is forecast by chances that never saw it."""
    folder, left, chances = task
    rows, squad = (pd.read_pickle(Path(folder)/f'{n}.pkl') for n in ('rows', 'squad'))
    models, info = model_v4._load(str(ROOT/f'artifacts/model_v4/without_{left}.npz' if left else model_v4.FILE))
    if 'defensive' not in models:  # runs without an earlier season have no points for defensive contributions
        models = dict(models, defensive=model_v4._load(str(ROOT/'artifacts/model_v4/without_2025-26.npz'))[0]['defensive'])
    at = pd.MultiIndex.from_frame(squad[KEY]).get_indexer(pd.MultiIndex.from_frame(rows[KEY]))
    crowd, parts = squad[['selected', 'expected', 'ratio']].to_numpy(float)[at], []
    for season, own in chances.items():
        keep = ((rows.season == season) & (rows.real_minutes > 0)).to_numpy()
        d = rows[keep]
        distribution, q = given_play(d, {k: v[keep] for k, v in own.items()}, models, info['constants'], season == '2025-26')
        parts.append((distribution, model_v6.shape_signs(distribution, q, d.position.to_numpy(), d.price.to_numpy(float), crowd[keep]), d.real_points))
    return left, fit_shape(*(np.concatenate(p) for p in zip(*parts)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--without', nargs='*', default=[], choices=SEASONS[1:], help='Extra runs that never see the season named')
    args = parser.parse_args(argv)
    folder = ROOT/'artifacts/model_v6'
    folder.mkdir(parents=True, exist_ok=True)
    runs = {None: tuple(SEASONS), **{left: tuple(s for s in SEASONS if s != left) for left in args.without}}
    sets = sorted({seasons for t in runs.values() for seasons in (t, *(tuple(s for s in t if s != u) for u in t))})
    with ProcessPoolExecutor(WORKERS) as pool:
        tasks = [(s, e) for s in SEASONS for e in range(FIRST.get(s, (1, 4))[1], 39)]
        rows, squad = (pd.concat(p, ignore_index=True) for p in zip(*pool.map(deadline, tasks)))
        rows.to_pickle(folder/'rows.pkl')
        squad.to_pickle(folder/'squad.pkl')
        first = {seasons: (model, rivals) for seasons, model, rivals in pool.map(first_stage, [(folder, s) for s in sets])}
        second = {key: (model, values) for key, model, values in
                  pool.map(second_stage, [(folder, s, name, first[s][1]) for name in model_v6.CHANCES for s in sets])}
        unseen = lambda t: {u: {n: second[tuple(s for s in t if s != u), n][1] for n in model_v6.CHANCES} for u in t}
        shape = dict(pool.map(shape_job, [(folder, left, unseen(t)) for left, t in runs.items()]))
    source = json.loads((ROOT/'data/historical/status/manifest.json').read_text())['commit']
    for left, t in runs.items():
        output = folder/f'without_{left}.npz' if left else model_v6.FILE
        models = dict(first_start=first[t][0], shape=dict(line=shape[left]), **{n: second[t, n][0] for n in model_v6.CHANCES})
        model_v4.save(output, models, {}, {}, dict(trained_on=list(t), rows=int(rows.season.isin(t).sum()), status_commit=source))
        print(output.name, int(rows.season.isin(t).sum()), 'rækker', f'{output.stat().st_size/1e6:.1f} MB')


if __name__ == '__main__':
    main()

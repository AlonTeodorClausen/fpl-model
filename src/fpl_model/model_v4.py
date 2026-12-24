"""Model v4: learned from more signs than minutes and xG, and calculated instead of drawn.

What is new compared with v3 (notes/model_v4.md has rules and results):
- start chances also use price, ownership, competition and last season;
- goal and assist chances also use shots, chances created, price and last season;
- bonus points follow the goals, assists and clean sheet of the same outcome;
- the point distribution is exact, so the forecast has no sampling noise.
Team strength, injury status and the optional odds are the same as in v3.
Everything learned is stored in model_v4.npz by scripts/train_model_v4.py.
"""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np

from fpl_model import exact_points as exact
from fpl_model.learners import classes_predict, linear_predict, sigmoid, trees_predict
from fpl_model.player_signals import (BONUS, DEFENSIVE, MINUTES, RATES, bonus_inputs, match_columns, player_table, rest_days)

VERSION = 'component_v4'
MAX_AHEAD = 3
CHANCES = ('start', 'sub_given_no_start', 'full_given_start')
FILE = Path(__file__).with_name('model_v4.npz')
_file = FILE


def save(path, models, constants, previous, notes):
    """Flat arrays only, so the file can be read without executing anything."""
    flat = {f'{name}|{part}|{key}': value for name, model in models.items() for part, inner in model.items() for key, value in inner.items()}
    np.savez_compressed(path, info=np.array(json.dumps(dict(notes=notes, constants=constants, previous=previous))), **flat)


@lru_cache(maxsize=4)
def _load(path):
    models = {}
    with np.load(path, allow_pickle=False) as saved:
        info = json.loads(str(saved['info']))
        for key in saved.files:
            if key != 'info':
                name, part, field = key.split('|')
                models.setdefault(name, {}).setdefault(part, {})[field] = saved[key]
    info['previous'] = {int(k): v for k, v in info['previous'].items()}
    return models, info


def use(path=None):
    """A season test reads a training run that never saw the season; the app always uses FILE."""
    global _file
    _file = Path(path or FILE)


def trained():
    return _load(str(_file))


def chance(model, x):
    """Half ridge regression, half decision trees."""
    return (sigmoid(linear_predict(model['line'], x))+sigmoid(trees_predict(model['trees'], x)))/2


class Forecast:
    """Player signals for one origin, reused for every match in the forecast round."""

    def __init__(self, data, event, players, histories, past, usable, ahead):
        self.models, info = trained()
        self.constants = info['constants']
        self.ahead = min(max(ahead, 0), MAX_AHEAD)
        self.defensive = data.get('defensive_points') is not False
        self.table = player_table(players, histories, past, usable, info['previous'])
        self.players = set(self.table.index)
        self.rest = rest_days(data['fixtures'])
        self.time = {}
        teams = {p['id']: p['team'] for p in players}
        games = {}
        for f in sorted((f for f in data['fixtures'] if f.get('event') == event), key=lambda f: f['id']):
            for team in (f['team_h'], f['team_a']):
                games.setdefault(team, f['id'])
        if self.players:
            t = self.table
            rest = np.array([self.rest.get((games.get(teams[i]), teams[i]), (14., 14.)) for i in t.index])
            x = t.assign(rest=rest[:, 0], next_match=rest[:, 1])[list(MINUTES)].to_numpy(float)
            start, sub, full = (chance(self.models[f'{name}_{self.ahead}'], x) for name in CHANCES)
            for k, i in enumerate(t.index):
                self.time[i] = dict(start=float(start[k]), sub_given_no_start=float(sub[k]), full=float(full[k]),
                                    early=float(t.early_exit_minutes.iloc[k]), sub_minutes=float(t.sub_minutes.iloc[k]))

    def apply_minutes(self, par, player_id):
        """Replace the three playing-time chances; injury status stays exactly as in v3."""
        own = self.time.get(player_id)
        if own is None:
            return
        e, factor = par['explanation'], par['explanation']['injury_factor']
        start, sub, full = own['start'], (1-own['start'])*own['sub_given_no_start'], own['full']
        par.update(p_start=start*factor, p_sub=sub*factor, full_match_prob=full, early_exit_minutes=own['early'],
                   sub_minutes=own['sub_minutes'], start_minutes=full*90+(1-full)*own['early'])
        e.update(pre_injury_start=start, pre_injury_sub=sub)
        e['role'].update(status='estimated', method=VERSION, rounds_ahead=self.ahead, p_start_given_available=start, p_sub_given_available=sub,
                         p_sub_given_no_start=own['sub_given_no_start'], full_match_prob=full)
        e['role'].pop('features', None)

    def rows(self, matches):
        """Signals for (player, match) pairs, in the same order."""
        own, opponent, factor, attack, home, rest = zip(*((m['own'], m['opponent'], m['factor'], m['attack'], m['home'],
                                                           self.rest.get((m['fixture_id'], m['team']), (14., 14.))) for m in matches))
        return match_columns(self.table.loc[[m['player_id'] for m in matches]], own, opponent, factor, attack, home, rest)

    def distributions(self, matches, params):
        """Exact point distribution per (player, match) for a player who plays."""
        t = self.rows(matches)
        position = t.position.to_numpy()
        own = [params[m['player_id']] for m in matches]
        get = lambda k: np.array([p[k] for p in own], float)
        by_position = lambda k: np.array([self.constants[k][str(p)] for p in position])
        q = dict(p_start=get('p_start'), p_sub=get('p_sub'), p_full=get('full_match_prob'), early_exit_minutes=get('early_exit_minutes'),
                 sub_minutes=get('sub_minutes'), opponent_goals=np.exp(t.opponent_goals.to_numpy()),
                 **{k: by_position(k) for k in ('red_cards', 'own_goals', 'penalties_missed', 'penalties_saved')},
                 **{k: np.full(len(t), self.constants[k]) for k in ('sub_goals', 'sub_assists')})
        for k, columns in RATES.items():
            q[k] = np.exp(linear_predict(self.models[k]['line'], t[list(columns)].to_numpy(float)))
        signs, known = t[list(BONUS)].to_numpy(float), {}
        q = capped(q, own)

        def bonus(goals, assists, clean, long, index):
            return classes_predict(self.models['bonus']['line'],
                                   bonus_inputs(signs[index], position[index], goals, assists, clean, long))

        return (*exact.point_distribution(position, q, bonus, defensive=self.defensive_chance(t, position) if self.defensive else None), q)

    def defensive_chance(self, t, position):
        return defensive_chance(self.models['defensive']['line'], t[list(DEFENSIVE)].to_numpy(float))


def defensive_chance(model, x):
    """Chance of reaching the defensive threshold for each typical number of minutes."""
    return np.column_stack([sigmoid(linear_predict(model, np.column_stack([x, np.full(len(x), np.log(m/90))]))) for m in exact.MINUTES])


def capped(q, own):
    """A user's limit on a returning player's minutes moves him to the shorter classes."""
    for name, key, most in (('start_minutes_cap', 'early_exit_minutes', 88), ('sub_minutes_cap', 'sub_minutes', 59)):
        for k, p in enumerate(own):
            cap = p.get(name)
            if cap is not None:
                q[key][k] = min(q[key][k], cap, most)
                if name == 'start_minutes_cap' and cap < 89:
                    q['p_full'][k] = 0.
    return q


def draw(forecast, matches, params, rng, draws):
    """Scenarios with the exact distribution of each player and shared matches.

    Team-mates share the opponent's goals, so clean sheets still come together.
    The drawn outcomes only decide the ORDER; the values are read off the exact
    distribution (Schaake shuffle, known from weather forecasting).
    """
    distribution, time, parts, q = forecast.distributions(matches, params)
    out = []
    for k, m in enumerate(matches):
        position = int(forecast.table.position.loc[m['player_id']])
        edges = np.cumsum(time[k])
        u = (rng.permutation(draws)+.5)/draws
        role = np.searchsorted(edges, u, side='right')
        played = role < len(exact.MINUTES)
        minutes = np.where(played, exact.MINUTES[np.minimum(role, len(exact.MINUTES)-1)], 0)
        points = np.zeros(draws, np.int32)
        count = int(played.sum())
        if count:
            sub = role < len(exact.SUB_MINUTES)
            entered = np.where(sub, 90-minutes, 0)
            conceded = ((m['times'] >= entered[:, None]) & (m['times'] < (entered+minutes)[:, None])).sum(axis=1)
            share = minutes/90
            luck = exact.GOAL[position]*rng.poisson(q['goals'][k]*share)+3*rng.poisson(q['assists'][k]*share)
            rough = (luck*1.2+(minutes >= 60)+exact.CLEAN[position]*((conceded == 0) & (minutes >= 60))
                     - (conceded//2 if position <= 2 else 0)+rng.random(draws)*1.5)[played]
            rank = np.empty(count, int)
            rank[np.argsort(rough)] = np.arange(count)
            points[played] = exact.quantiles(distribution[k], (rank+.5)/count)
        out.append((minutes, points, {name: float(v[k]) for name, v in parts.items()}))
    return out

"""Model v6: v5 with the crowd's transfers and a corrected spread of points (notes/model_search.md).

Two things are new. For the next round, the chances of playing also use what
other managers buy and sell, FPL's own forecast and how the players on one
place compete with each other. In every round the chances of each total are
moved a little, by a rule learned from where earlier forecasts missed: the
highest expectations were too high, and big scores too common for some.
Goals, assists, bonus, team strength and odds are v4's own and are not touched.
"""
from pathlib import Path

import numpy as np

from fpl_model import exact_points as exact, model_v4, model_v5
from fpl_model.crowd_signals import COMPETITION, CROWD, competition, crowd_table, enough
from fpl_model.learners import linear_predict, sigmoid, trees_predict
from fpl_model.player_signals import MINUTES
from fpl_model.small_nets import net_predict
from fpl_model.status_signals import GONE, SIGNALS, if_ready

VERSION = 'component_v6'
CHANCES = model_v4.CHANCES
KNOWN = (*SIGNALS, *CROWD)
NETS, FIRST_NETS = 5, 2
HIGH = 4.5  # expected points, if he plays, above which a forecast counts as high
FILE = Path(__file__).with_name('model_v6.npz')
_file = FILE


def use(path=None):
    """A season test reads a training run that never saw the season; the app always uses FILE."""
    global _file
    _file = Path(path or FILE)


def trained():
    return model_v4._load(str(_file))[0]


def first_chance(models, x):
    """The first guess at who starts, before the players are compared with each other."""
    guess = models['first_start']
    nets = [net_predict(guess[f'net{k}'], x) for k in range(FIRST_NETS)]
    return np.clip((sigmoid(linear_predict(guess['line'], x))+sum(nets))/(1+FIRST_NETS), 1e-4, 1-1e-4)


def chance(model, x):
    """A third each from ridge regression, decision trees and five small neural nets."""
    nets = np.mean([net_predict(model[f'net{k}'], x) for k in range(NETS)], axis=0)
    return (sigmoid(linear_predict(model['line'], x))+sigmoid(trees_predict(model['trees'], x))+nets)/3


def shapes():
    """The ways the chances of the totals can be moved."""
    v = exact.VALUES.astype(float)
    return np.column_stack([v/5, (v/5)**2/4, v == 0, v == 1, v == 2, (v >= 4) & (v <= 6), v >= 8, v >= 12, v >= 16]).astype(float)


def shape_signs(distribution, q, position, price, crowd):
    """What decides how a player's chances are moved; `distribution` is given that he plays."""
    mean = distribution@exact.VALUES
    spread = np.sqrt(np.maximum(distribution@exact.VALUES**2.-mean**2, 1e-6))
    started = q['p_start']/np.maximum(q['p_start']+q['p_sub'], 1e-6)
    return np.column_stack([started, q['p_full'], np.log(q['goals']), np.log(q['assists']), np.log(q['opponent_goals']), mean, spread,
                            np.maximum(mean-HIGH, 0), price, crowd, *[position == p for p in (1, 2, 3)],
                            *[(position == p)*started for p in (1, 2, 3, 4)]]).astype(float)


def corrected(model, distribution, signs):
    """Chances times exp(shapes times weights), summing to one again."""
    z = np.nan_to_num((signs-model['centre'])/model['spread'])
    e = np.log(np.maximum(distribution, 1e-9))+(np.column_stack([np.ones(len(z)), z])@model['weights'])@shapes().T
    e = np.exp(e-e.max(axis=1, keepdims=True))
    return e/e.sum(axis=1, keepdims=True)


class Forecast(model_v5.Forecast):
    def __init__(self, data, event, players, histories, past, usable, ahead):
        super().__init__(data, event, players, histories, past, usable, ahead)
        self.crowd = crowd_table(players, self.players)
        self.learned = set()
        if self.rounds or not self.players or not enough(players):
            return  # later rounds, and the first days of a week, keep v5's chances
        here = [i for i in self.table.index if self.official[i].get('status') != GONE]
        t = self.table.loc[here]
        crowd, models = crowd_table(players, here).loc[here], trained()
        places = (t.rival_form+t.start_form).to_numpy()
        known = {name: self.record.loc[here].join(signals).join(crowd)[list(KNOWN)].to_numpy(float)
                 for name, signals in (('now', self.status), ('ready', if_ready(self.status)))}
        first = {name: first_chance(models, x) for name, x in known.items()}
        for name, target in (('now', self.time), ('ready', self.ready)):
            rivals = competition(first['now'], places, t.team, t.position, own=first[name])
            x = np.column_stack([known[name], rivals[list(COMPETITION)].to_numpy(float)])
            start, sub, full = (chance(models[k], x) for k in CHANCES)
            for k, i in enumerate(here):
                target[i] = dict(target[i], start=float(start[k]), sub_given_no_start=float(sub[k]), full=float(full[k]))
        self.learned = set(here)

    def apply_minutes(self, par, player_id):
        super().apply_minutes(par, player_id)
        if player_id in self.learned:
            par['explanation']['role']['method'] = VERSION

    def distributions(self, matches, params):
        distribution, time, parts, q = super().distributions(matches, params)
        ids = [m['player_id'] for m in matches]
        own, plays = self.table.loc[ids], np.flatnonzero(time.sum(axis=1) > 0)
        signs = shape_signs(distribution, q, own.position.to_numpy(), own.price.to_numpy(float),
                            self.crowd.loc[ids, ['selected', 'expected', 'ratio']].to_numpy(float))
        moved = distribution.copy()
        moved[plays] = corrected(trained()['shape']['line'], distribution[plays], signs[plays])
        # The explanation per rule is scaled, so it still adds up to the expected points.
        before, after = distribution@exact.VALUES, moved@exact.VALUES
        scale = np.where(before > .1, after/np.maximum(before, .1), 1.)
        return moved, time, {k: v*scale for k, v in parts.items()}, q

"""Model v5: v4 with playing time learned from FPL's own status (notes/model_v5.md).

v4 learned from seasons without injury news, so a returning regular looks like
a dropped player, and an injured one is counted twice: once in the record and
once in FPL's percentage. v5 learns start chances from the record and the
status together, for the next round, each of the three after it and later ones.
Goals, assists, bonus and team strength are v4's own and are not touched.
"""
from pathlib import Path

import numpy as np

from fpl_model import model_v4
from fpl_model.label_contracts import utc
from fpl_model.player_signals import MINUTES
from fpl_model.status_signals import GONE, SIGNALS, chance_of, for_round, if_ready, status_table

VERSION = 'component_v5'
SEPARATE, FURTHEST = 3, 9  # up to three rounds ahead have their own models; the rest share one that knows the distance
CHANCES = model_v4.CHANCES
FILE = Path(__file__).with_name('model_v5.npz')
_file = FILE


def use(path=None):
    """A season test reads a training run that never saw the season; the app always uses FILE."""
    global _file
    _file = Path(path or FILE)


def trained():
    return model_v4._load(str(_file))[0]


def distance(ahead):
    return str(ahead) if ahead <= SEPARATE else 'later'


def inputs(table, ahead):
    """Model columns; the shared model also gets the number of rounds ahead."""
    x = table[list(SIGNALS)].to_numpy(float)
    far = np.broadcast_to(np.minimum(np.asarray(ahead, float), FURTHEST), len(x))
    return x if np.max(ahead, initial=0) <= SEPARATE else np.column_stack([x, far])


class Forecast(model_v4.Forecast):
    """v4's signals and rates with new chances of playing."""

    def __init__(self, data, event, players, histories, past, usable, ahead):
        super().__init__(data, event, players, histories, past, usable, ahead)
        self.rounds = max(ahead, 0)
        self.official = {p['id']: p for p in players}
        self.ready = {}
        if not self.players:
            return
        games = {}
        for f in sorted((f for f in data['fixtures'] if f.get('event') == event), key=lambda f: f['id']):
            for team in (f['team_h'], f['team_a']):
                games.setdefault(team, f)
        kickoffs = {team: utc(f['kickoff_time']) for team, f in games.items() if f.get('kickoff_time')}
        rest = np.array([self.rest.get((games[team]['id'], team), (14., 14.)) if team in games else (14., 14.) for team in self.table.team])
        status = for_round(status_table(players, histories, utc(data.get('status_at') or data['as_of_at'])), kickoffs)
        record = self.table.assign(rest=rest[:, 0], next_match=rest[:, 1])[list(MINUTES)]
        self.record, self.status = record, status  # model v6 builds on the same tables
        models = trained()
        for target, signals in ((self.time, status), (self.ready, if_ready(status))):
            x = inputs(record.join(signals), self.rounds)
            start, sub, full = (model_v4.chance(models[f'{name}_{distance(self.rounds)}'], x) for name in CHANCES)
            for k, i in enumerate(self.table.index):
                own = self.time[i]
                target[i] = dict(start=float(start[k]), sub_given_no_start=float(sub[k]), full=float(full[k]),
                                 early=own['early'], sub_minutes=own['sub_minutes'])

    def apply_minutes(self, par, player_id):
        """Set the chances directly; FPL's percentage is already inside them.

        `pre_injury_*` is the chance if FPL declared him ready today, which is what a
        manual assumption by the user is multiplied on.
        """
        e = par['explanation']
        own, player = self.time.get(player_id), self.official.get(player_id, {})
        if own is None or player.get('status') == GONE:
            # Too short a record for v5: FPL's percentage as in v4, where a 75 % doubt is over after the first round.
            factor = min(e['injury_factor'], chance_of(player))
            factor = 1. if self.rounds and factor == .75 else factor
            par.update(p_start=e['pre_injury_start']*factor, p_sub=e['pre_injury_sub']*factor)
            e['injury_factor'] = factor
            return
        play = lambda v: v['start']+(1-v['start'])*v['sub_given_no_start']
        ready, full = self.ready[player_id], own['full']
        start, sub = own['start'], (1-own['start'])*own['sub_given_no_start']
        par.update(p_start=start, p_sub=sub, full_match_prob=full, early_exit_minutes=own['early'], sub_minutes=own['sub_minutes'],
                   start_minutes=full*90+(1-full)*own['early'])
        e.update(pre_injury_start=ready['start'], pre_injury_sub=(1-ready['start'])*ready['sub_given_no_start'],
                 injury_factor=min(1., play(own)/max(play(ready), 1e-9)))
        e['role'].update(status='estimated', method=VERSION, rounds_ahead=self.rounds, p_start_given_available=e['pre_injury_start'],
                         p_sub_given_available=e['pre_injury_sub'], p_sub_given_no_start=own['sub_given_no_start'], full_match_prob=full)
        e['role'].pop('features', None)

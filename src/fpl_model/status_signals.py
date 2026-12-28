"""What FPL's own status says about playing time, next to the match record.

A missed match looks the same in the record whether the player was injured,
banned or dropped. FPL's status, the date of its news and the return date in
the text tell them apart, and the same goes for the rivals for the place.
The same code builds the table for training, tests and live forecasts.
"""
from collections import defaultdict
from datetime import datetime, time, timezone

import numpy as np
import pandas as pd

from fpl_model.availability import return_date
from fpl_model.label_contracts import utc
from fpl_model.player_signals import MINUTES

OWN = ('chance', 'doubt', 'out', 'banned', 'cleared', 'news_age', 'explained', 'before_start', 'before_last', 'start_played',
       'served_ban', 'since_return', 'last_absence', 'days_back', 'has_date')
RIVALS = ('rival_ready', 'rival_out', 'team_out')
JOINT = ('regular_chance', 'regular_explained', 'regular_ban', 'regular_out', 'regular_back')
SIGNALS = (*MINUTES, *OWN, *RIVALS, *JOINT)
FIELDS = ('status', 'chance_of_playing_next_round', 'news', 'news_added')
GONE = 'u'  # FPL's status for a player who has left the club
CARD_LIMITS = (5, 10, 15)
FAR = 30


def chance_of(player):
    value = player.get('chance_of_playing_next_round')
    return float(player.get('status', 'a') == 'a') if value is None else float(value)/100


def _record(player, rows, now):
    played = [r['minutes'] > 0 for r in rows]
    n, missed = len(rows), next((k for k, v in enumerate(played) if v), len(rows))
    before = rows[missed:] or rows  # the matches up to the last one he played
    weight = .5**(np.arange(len(before))/5)
    starts = np.array([r['starts'] for r in before], float)
    appeared = np.array([r['minutes'] > 0 for r in before], float)
    since = next((k for k, v in enumerate(played) if not v), n) if not missed else 0
    absence = missed or next((k for k, v in enumerate(played[since:]) if v), n-since)
    last = rows[missed] if missed < n else None
    cards = sum(r.get('yellow_cards') or 0 for r in rows)
    status, known = player.get('status', 'a'), player.get('chance_of_playing_next_round') is not None
    added = utc(player['news_added']) if known and player.get('news_added') else None
    return dict(
        player_id=player['id'], team=player['team'], position=player['element_type'], missing=float(missed > 0),
        chance=chance_of(player), doubt=float(status == 'd'), out=float(status in ('i', 'u', 'n')), banned=float(status == 's'),
        cleared=float(status == 'a' and known), news_age=np.log1p(max((now-added).total_seconds()/86400, 0)) if added else np.nan,
        explained=float(bool(missed and added and last and added > utc(last['kickoff_time']))),
        before_start=(starts*weight).sum()/weight.sum(), before_last=starts[0],
        start_played=((starts*weight).sum()+.5)/((appeared*weight).sum()+1),
        served_ban=float(bool(missed and last and (last.get('red_cards') or (last.get('yellow_cards') and cards in CARD_LIMITS)))),
        since_return=min(since, 6)/6, last_absence=min(absence, 8)/8,
        back=return_date(player, now.date()) if status != 'a' else None)


def _joint(t):
    return t.assign(regular_chance=t.before_start*t.chance, regular_explained=t.before_start*t.explained,
                    regular_ban=t.before_start*t.served_ban, regular_out=t.before_start*(t.chance == 0),
                    regular_back=t.before_start*(t.days_back >= 0))


def status_table(players, histories, now):
    """One row per player with at least one match, whatever round is forecast; index is the player id.

    `now` is when the status was read. `for_round` adds what depends on the round.
    """
    own = defaultdict(list)
    for r in histories:
        own[r['player_id']].append(r)
    t = pd.DataFrame([_record(p, sorted(own[p['id']], key=lambda r: (utc(r['kickoff_time']), r['fixture_id']), reverse=True), now)
                      for p in players if own.get(p['id']) and p.get('can_select', True) and not p.get('removed')])
    if t.empty:
        return t
    ready = t.before_start*t.chance
    away, place = t.before_start-ready, [t.team, t.position]
    t['rival_ready'] = ready.groupby(place).transform('sum')-ready
    t['rival_out'] = away.groupby(place).transform('sum')-away
    t['team_out'] = away.groupby(t.team).transform('sum')-away
    return t.set_index('player_id')


def for_round(t, kickoffs):
    """Add the days from FPL's return date to each team's first match in the round (`kickoffs`)."""
    midnight = lambda day: datetime.combine(day, time(), timezone.utc)
    days = np.array([(kickoffs[team]-midnight(back)).total_seconds()/86400 if back is not None and team in kickoffs else np.nan
                     for team, back in zip(t.team, t.back)], float)
    return _joint(t.assign(days_back=np.clip(days, -FAR, FAR), has_date=(~np.isnan(days)).astype(float)))


def if_ready(t):
    """The same table if FPL had just declared every player ready; his rivals keep their own status."""
    unsure = t.chance < 1
    values = dict(chance=1., doubt=0., out=0., banned=0., cleared=1., news_age=0., explained=t.missing, days_back=np.nan, has_date=0.)
    return _joint(t.assign(**{k: t[k].mask(unsure, v) for k, v in values.items()}))

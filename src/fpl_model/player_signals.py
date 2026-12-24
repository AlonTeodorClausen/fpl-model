"""What model v4 knows about each player at a deadline.

One function builds the same table for training, tests and live forecasts:
form over several time spans, price, ownership, team-mates competing for the
place and last season's record. Only rows from earlier matches come in.
Injury news is not here; it is applied afterwards from FPL's own status.
"""
from collections import defaultdict

import numpy as np
import pandas as pd

from fpl_model.label_contracts import utc

EVENTS = ('expected_goals', 'expected_assists', 'goals_scored', 'assists', 'threat', 'creativity', 'influence', 'bps',
          'bonus', 'yellow_cards', 'saves', 'defensive_contribution')
PREVIOUS = ('expected_goals', 'expected_assists', 'goals_scored', 'assists', 'bonus', 'bps', 'yellow_cards')
OWN_MATCHES = 3.  # full matches of position average mixed into a player's own rate
PREVIOUS_MATCHES = 5.
FULL_MATCH = 89

FORM = ('start_1', 'start_2', 'start_3', 'start_recent', 'start_form', 'start_season', 'minutes_1', 'minutes_recent',
        'played_recent', 'played_form', 'missed', 'missed_two', 'keeper', 'defender', 'forward')
MINUTES = FORM+('price', 'price_level', 'owned', 'price_season', 'price_recent', 'previous_starts', 'no_previous',
                'matches', 'team_starts', 'rival_form', 'rival_started', 'owned_rank', 'price_rank', 'rest', 'next_match',
                'full_form', 'minutes_form', 'transfers_last', 'start_price')
POSITION = ('keeper', 'defender', 'forward')
RATES = dict(
    goals=('season_expected_goals', 'recent_expected_goals', 'season_goals_scored', 'season_threat', 'previous_expected_goals',
           'previous_goals_scored', 'no_previous', 'fixture', 'attack', 'price', 'price_defender', 'price_forward', 'owned',
           'price_rank', *POSITION),
    assists=('season_expected_assists', 'recent_expected_assists', 'season_assists', 'season_creativity',
             'previous_expected_assists', 'previous_assists', 'no_previous', 'season_expected_goals', 'fixture', 'attack',
             'price', 'price_defender', 'price_forward', 'owned', 'price_rank', *POSITION),
    yellow_cards=('season_yellow_cards', 'previous_yellow_cards', 'no_previous', 'opponent_goals', 'own_goals_mean', 'home',
                  'price', *POSITION),
    saves=('season_saves', 'opponent_goals', 'own_goals_mean'))
BONUS = ('season_bonus', 'season_bps', 'season_influence', 'price', 'own_goals_mean', 'opponent_goals')
DEFENSIVE = ('season_defensive_contribution', 'hits', 'opponent_goals', 'own_goals_mean', 'home', 'defender', 'forward')


def threshold(position):
    return 10 if position == 2 else 12


def _value(row, name):
    v = row.get(name)
    if v is None:
        v = (row.get('official_history') or {}).get({'price': 'value'}.get(name, name))
    return np.nan if v is None else float(v)


def season_totals(rows, code_of):
    """One finished season per permanent player code, stored with the model for the next season."""
    out = {}
    for r in sorted(rows, key=lambda r: (utc(r['kickoff_time']), r['fixture_id'])):
        t = out.setdefault(code_of[r['player_id']], dict.fromkeys(('matches', 'starts', 'm90', *PREVIOUS), 0.))
        t['matches'] += 1
        t['starts'] += r['starts']
        t['m90'] += r['minutes']/90
        for k in PREVIOUS:
            t[k] += np.nan_to_num(_value(r, k))
    return out


def player_table(players, histories, past, usable, previous):
    """One row per player with a complete record of at least two matches; index is the player id."""
    own = defaultdict(list)
    for r in histories:
        own[r['player_id']].append(r)
    records = []
    for p in players:
        rows = own.get(p['id'], [])
        if len(rows) < 2 or not p.get('can_select', True) or p.get('removed') or any(r.get('starts') not in (0, 1) for r in rows):
            continue
        rows = sorted(rows, key=lambda r: (utc(r['kickoff_time']), r['fixture_id']), reverse=True)
        n = len(rows)
        start = np.array([r['starts'] for r in rows], float)
        minutes = np.array([r['minutes'] for r in rows], float)
        m90, played, age = minutes/90, (minutes > 0).astype(float), np.arange(n)
        recent, form, long = .5**(age/2), .5**(age/5), .5**(age/10)
        lag = lambda x, k: x[k] if n > k else x.mean()
        mean = lambda x, w: (x*w).sum()/w.sum()
        full = (start == 1) & (minutes >= FULL_MATCH)
        early, sub = (start == 1) & ~full, (start == 0) & (minutes > 0)
        worth = [_value(r, 'price')/10 for r in rows]
        pos, now = p['element_type'], p['now_cost']/10 if p.get('now_cost') else worth[0]
        owned, balance = _value(rows[0], 'selected'), _value(rows[0], 'transfers_balance')
        missed = next((k for k, v in enumerate(played) if v), n)
        last = previous.get(p.get('code'))
        record = dict(
            player_id=p['id'], team=p['team'], position=pos, usable=p['id'] in usable, m90=m90.sum(), m90_recent=(m90*long).sum(),
            start_1=lag(start, 0), start_2=lag(start, 1), start_3=lag(start, 2), start_recent=mean(start, recent),
            start_form=mean(start, form), start_season=(start.sum()+.45)/(n+1), minutes_1=lag(m90, 0),
            minutes_recent=mean(m90, recent), minutes_form=mean(m90, form), played_recent=mean(played, recent),
            played_form=mean(played, form), missed=min(missed, 6)/6, missed_two=float(missed >= 2),
            keeper=float(pos == 1), defender=float(pos == 2), forward=float(pos == 4),
            full_form=((full*form).sum()+2*.6)/((start*form).sum()+2),
            early_exit_minutes=np.clip(((minutes*early*form).sum()+2*70)/((early*form).sum()+2), 1, 88),
            sub_minutes=np.clip(((minutes*sub*form).sum()+2*22)/((sub*form).sum()+2), 1, 59),
            cost=now, price=np.log(now), price_season=now-worth[-1], price_recent=now-worth[min(3, n)-1],
            owned=np.log(owned+100), transfers_last=np.arcsinh(balance/(owned*.02+500)), matches=np.log(n),
            previous_starts=last['starts']/last['matches'] if last else np.nan, no_previous=float(last is None),
            hits=((np.array([_value(r, 'defensive_contribution') for r in rows]) >= threshold(pos)).sum()+.25*2)/(m90.sum()+2))
        for k in EVENTS:
            x = np.array([_value(r, k) for r in rows])
            record['sum_'+k], record['long_'+k] = x.sum(), (x*long).sum()
        for k in ('m90', *PREVIOUS):
            record['last_'+k] = last[k] if last else 0.
        records.append(record)
    t = pd.DataFrame(records)
    if t.empty:
        return t
    team, place = t.groupby('team'), t.groupby(['team', 'position'])
    t['team_starts'] = team.start_form.transform('sum')
    t['rival_form'] = place.start_form.transform('sum')-t.start_form
    t['rival_started'] = place.start_1.transform('sum')-t.start_1
    t['owned_rank'], t['price_rank'] = place.owned.rank(ascending=False), place.price.rank(ascending=False)
    t = t[t.usable].set_index('player_id')
    peers = t.groupby('position')
    t['price_level'] = np.log(t.cost/peers.cost.transform('mean'))
    t['start_price'] = t.start_recent*t.price_level
    t['price_defender'], t['price_forward'] = t.price*t.defender, t.price*t.forward
    extra = {}
    for k in EVENTS:
        for name, total, time in (('season_', 'sum_', 'm90'), ('recent_', 'long_', 'm90_recent')):
            average = np.maximum(peers[total+k].transform('sum')/peers[time].transform('sum'), .003)
            extra[name+k] = np.log((t[total+k]+OWN_MATCHES*average+.001)/(t[time]+OWN_MATCHES))
    for k in PREVIOUS:
        average = np.maximum(peers['sum_'+k].transform('sum')/peers.m90.transform('sum'), .003)
        extra['previous_'+k] = np.log((t['last_'+k]+PREVIOUS_MATCHES*average+.001)/(t.last_m90+PREVIOUS_MATCHES))
    return pd.concat([t, pd.DataFrame(extra)], axis=1)


def rest_days(fixtures):
    """Days to the nearest league match before and after, per team and match, at most 14."""
    kickoffs = defaultdict(list)
    for f in fixtures:
        if f.get('kickoff_time'):
            for team in (f['team_h'], f['team_a']):
                kickoffs[team].append((utc(f['kickoff_time']), f['id']))
    out = {}
    for team, games in kickoffs.items():
        games.sort()
        gaps = [min((b[0]-a[0]).total_seconds()/86400, 14.) for a, b in zip(games, games[1:])]
        for k, (_, fixture) in enumerate(games):
            out[fixture, team] = gaps[k-1] if k else 14., gaps[k] if k < len(gaps) else 14.
    return out


def match_columns(table, own_goals, opponent_goals, factor, attack, home, rest):
    """Add what is known about one match to rows of the player table (arrays in the same order)."""
    return table.assign(own_goals_mean=np.log(own_goals), opponent_goals=np.log(opponent_goals), fixture=np.log(factor),
                        attack=np.log(attack), home=np.asarray(home, float), rest=np.asarray(rest, float)[:, 0],
                        next_match=np.asarray(rest, float)[:, 1])


def bonus_inputs(own, position, goals, assists, clean, long):
    """Bonus depends on what happened in the match; `own` holds the BONUS columns."""
    n, one = len(own), np.ones(len(own))
    g, a, c, l = (np.broadcast_to(np.asarray(v, float), n) for v in (goals, assists, clean, long))
    scored = g >= 1
    return np.column_stack([g == 1, g == 2, g >= 3, a == 1, a >= 2, scored & (a >= 1), c*(position == 1), c*(position == 2),
                            c*(position == 3), l, one*(position == 1), one*(position == 2), one*(position == 4),
                            scored & (position == 2), scored & (position == 4), own]).astype(float)

"""What everybody else's transfers say about who will play, next to FPL's own status.

Managers read press conferences and line-up news before a deadline and act on
it. FPL publishes how many bought and sold each player this week, how many own
him and its own points forecast. The same code builds the table for training,
tests and live forecasts. All amounts are shares, so the hour matters less.
"""
import numpy as np
import pandas as pd

FIELDS = ('ep_next', 'form', 'points_per_game', 'selected_by_percent', 'transfers_in_event', 'transfers_out_event', 'cost_change_event',
          'penalties_order', 'direct_freekicks_order', 'corners_and_indirect_freekicks_order', 'expected_goals_conceded_per_90')
OWN = ('bought', 'sold', 'net', 'ratio', 'sold_share', 'bought_share', 'selected', 'expected', 'recent_points', 'price_step',
       'penalties', 'free_kicks', 'corners', 'conceded_rate', 'points_per_match')
PLACE = ('expected_rank', 'selected_rank', 'bought_rank', 'net_rank', 'expected_rivals', 'net_rivals', 'expected_gap', 'ratio_team')
CROWD = (*OWN, *PLACE)
COMPETITION = ('own_chance', 'rivals_chance', 'chance_rank', 'places', 'pressure', 'team_chance', 'chance_gap')
ENOUGH = 300_000  # transfers so far this week; before that they say too little


def _number(value):
    return np.nan if value in (None, '') else float(value)


def enough(players):
    """Whether the week has had enough transfers to say anything (and the fields are there at all)."""
    return sum(p.get('transfers_in_event') or 0 for p in players) >= ENOUGH


def crowd_table(players, ids):
    """One row per player in `ids`; ranks and rivals are counted among them, totals among all players."""
    total = sum(p.get('transfers_in_event') or 0 for p in players)+1
    wanted, rows = set(ids), []
    for p in players:
        if p['id'] not in wanted:
            continue
        came, left = ((p.get(k) or 0)/total*1e6 for k in ('transfers_in_event', 'transfers_out_event'))
        owned, order = _number(p.get('selected_by_percent'))/100, lambda k: 1/p[k] if p.get(k) else 0.
        rows.append(dict(
            player_id=p['id'], team=p['team'], position=p['element_type'], bought=np.log(came+2), sold=np.log(left+2),
            net=np.arcsinh((came-left)/500), ratio=np.log((came+5)/(left+5)), sold_share=np.log((left+50)/(owned*1e6+500)),
            bought_share=np.log((came+50)/(owned*1e6+500)), selected=np.log(owned+1e-4), expected=_number(p.get('ep_next')),
            recent_points=_number(p.get('form')), price_step=_number(p.get('cost_change_event')), penalties=order('penalties_order'),
            free_kicks=order('direct_freekicks_order'), corners=order('corners_and_indirect_freekicks_order'),
            conceded_rate=_number(p.get('expected_goals_conceded_per_90')), points_per_match=_number(p.get('points_per_game'))))
    t = pd.DataFrame(rows, columns=['player_id', 'team', 'position', *OWN])
    place = t.groupby(['team', 'position'])
    for name, column in (('expected_rank', 'expected'), ('selected_rank', 'selected'), ('bought_rank', 'bought_share'), ('net_rank', 'net')):
        t[name] = place[column].rank(ascending=False)
    t['expected_rivals'], t['net_rivals'] = place.expected.transform('sum')-t.expected, place.net.transform('sum')-t.net
    t['expected_gap'] = t.expected-place.expected.transform('max')
    t['ratio_team'] = t.ratio-t.groupby('team').ratio.transform('mean')
    return t.set_index('player_id')[list(CROWD)]


def competition(chance, places, team, position, own=None):
    """The fight for the places, from a first guess at everybody's chance of starting.

    `places` is how many usually start there. `own` replaces a player's own first
    guess ("if he were declared ready") while his rivals keep theirs.
    """
    chance, own = np.asarray(chance, float), np.asarray(chance if own is None else own, float)
    team, position, n = np.asarray(team), np.asarray(position), len(chance)
    rivals, rank, best, others = np.zeros(n), np.ones(n), np.full(n, np.nan), np.zeros(n)
    for club in np.unique(team):
        squad = np.flatnonzero(team == club)
        others[squad] = chance[squad].sum()-chance[squad]
        for place in np.unique(position[squad]):
            group = squad[position[squad] == place]
            for i in group:
                rest = chance[group[group != i]]
                rivals[i] = rest.sum()
                rank[i] = 1+(rest > own[i]).sum()+.5*(rest == own[i]).sum()
                best[i] = rest.max() if len(rest) else own[i]
    places = np.asarray(places, float)
    return pd.DataFrame(dict(own_chance=np.log(own/(1-own)), rivals_chance=rivals, chance_rank=rank, places=places,
                             pressure=rivals+own-places, team_chance=others, chance_gap=own-best))[list(COMPETITION)]

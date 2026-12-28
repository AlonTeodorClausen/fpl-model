"""Play a finished season with one transfer strategy and count the real points.

Rules and strategies were fixed in notes/season_backtest.md before the first run.
Decisions use only forecasts made at that deadline; results are read afterwards.
"""
from collections import Counter

import numpy as np

from fpl_model.optimizer.squad import COUNTS, evaluate_squad
from fpl_model.optimizer.transfer_sequences import optimize_sequence, relevant_rows
from fpl_model.optimizer.transfers import NoTransferSolution
from fpl_model.public_economy import selling_price

FIRST_EVENT, LAST_EVENT, HORIZON, MAX_TRANSFERS = 5, 38, 4, 2
BUDGET = (960, 1000)


def random_squad(view, selected, rng):
    """A legal £96–100m squad drawn by real ownership, so it looks like a normal team."""
    pool = [p for p in view['players'] if p['id'] in view['usable'] and p['can_select']]
    by_position = {pos: [p for p in pool if p['element_type'] == pos] for pos in COUNTS}
    weights = {pos: np.array([selected[p['id']]+1. for p in group]) for pos, group in by_position.items()}
    for _ in range(20000):
        squad = []
        for pos, count in COUNTS.items():
            w = weights[pos]
            squad += [by_position[pos][i] for i in rng.choice(len(w), count, replace=False, p=w/w.sum())]
        cost = sum(p['now_cost'] for p in squad)
        if BUDGET[0] <= cost <= BUDGET[1] and max(Counter(p['team'] for p in squad).values()) <= 3:
            return [p['id'] for p in squad], 1000-cost
    raise ValueError('Fandt ikke et lovligt starthold.')


def table(view, xp, owned):
    """Optimizer rows. Unforecast players cannot be bought; owned ones count as zero."""
    rows = [dict(player_id=p['id'], price=p['now_cost'], position=p['element_type'], team_id=p['team'],
                 can_select=p['can_select'] and p['id'] in xp, xp=float(xp.get(p['id'], 0.)) if p['can_select'] else 0.)
            for p in view['players'] if p['id'] in owned or (p['can_select'] and p['id'] in xp)]
    # A real club move may leave four owned players in one club; FPL lets you keep them.
    clubs = Counter(r['team_id'] for r in rows if r['player_id'] in owned)
    for r in rows:
        if r['player_id'] in owned and clubs[r['team_id']] > 3:
            clubs[r['team_id']] -= 1
            r['team_id'] = 100000+r['player_id']
    return rows


def prune(rows, owned, keep=4):
    """Drop players beaten on both price and points by several others in the position."""
    kept = []
    for pos in COUNTS:
        group = sorted((r for r in rows if r['position'] == pos), key=lambda r: (-r['xp'], r['price']))
        for n, r in enumerate(group):
            better = [q for q in group[:n] if q['price'] <= r['price'] and q['can_select'] and q['player_id'] not in owned]
            # Different clubs keep the three-per-club limit from hiding a real alternative.
            if r['player_id'] in owned or len({q['team_id'] for q in better}) < keep:
                kept.append(r)
    return sorted(kept, key=lambda r: r['player_id'])


def solve(rows, event, season, sales, bank, free, count):
    profile = dict(schema_version=1, season=season, bank=bank, free_transfers=free, transfers_made=0,
                   players=[dict(player_id=i, selling_price=v) for i, v in sales.items()])
    return optimize_sequence({event: rows}, profile, first_count=count, max_per_gw=MAX_TRANSFERS, max_total=MAX_TRANSFERS)


def plan_rounds(view, xp, owned, season, sales, bank, free, *, max_total=4, allow_hits=False, time_limit=20):
    """The app's own planner: every round in `xp` solved together. Returns the first round and whether the search finished."""
    events = sorted(xp)
    tables = {e: table(view, xp[e], owned) for e in events}
    buyable = {r['player_id']: r['can_select'] for r in tables[events[0]]}
    tables = {e: [dict(r, can_select=buyable[r['player_id']]) for r in rows if r['player_id'] in buyable] for e, rows in tables.items()}
    profile = dict(schema_version=1, season=season, bank=bank, free_transfers=free, transfers_made=0,
                   players=[dict(player_id=i, selling_price=v) for i, v in sales.items()])
    settings = dict(first_count=None, free_count=True, max_per_gw=MAX_TRANSFERS, gap=.002, time_limit=time_limit)
    rows = relevant_rows(tables, set(owned), clubs=3)
    try:
        plan = optimize_sequence(rows, profile, max_total=max_total, allow_hits=allow_hits, **settings)
    except NoTransferSolution:  # nothing found in time: keep the team this round
        return optimize_sequence(rows, profile, max_total=0, **settings)['steps'][0], False
    return plan['steps'][0], plan['solver']['optimal']


def play(season, squad, bank, views, forecasts, actual, *, transfers=True, saved_value=0., squads=None,
         horizon=HORIZON, first=None, last=None, free=1, planner=None):
    """One team through the season. forecasts[event][target][player_id] = expected points.

    saved_value: points a free transfer must beat to be used instead of saved.
    A sixth transfer cannot be saved, so the first one is free at the cap of five.
    squads: a dict to fill with each round's prices paid and bank, after transfers.
    horizon: rounds the transfers look ahead; first/last: the rounds played.
    planner: settings for `plan_rounds`, to use the app's planner instead of one plan on the summed rounds.
    """
    first, last = first or FIRST_EVENT, last or LAST_EVENT
    pool = {p['id']: p for p in views[first]['players']}
    paid = {i: pool[i]['now_cost'] for i in squad}
    total, weeks, moves = 0., [], []
    for event in range(first, last+1):
        view = views[event]
        pool = {p['id']: p for p in view['players']}
        targets = [t for t in range(event, min(event+horizon, LAST_EVENT+1))]
        ahead = {i: sum(forecasts[event][t].get(i, 0.) for t in targets) for i in forecasts[event][event]}
        used = hits = 0
        if transfers:
            sales = {i: selling_price(paid[i], pool[i]['now_cost']) for i in paid}
            finished = True
            if planner is not None:
                step, finished = plan_rounds(view, {t: forecasts[event][t] for t in targets}, paid, season, sales, bank, free, **planner)
                used, hits = step['count'], step['hits']
            else:
                rows, plans = prune(table(view, ahead, paid), paid), []
                for count in range(min(free, MAX_TRANSFERS)+1):
                    try:
                        plans.append((solve(rows, event, season, sales, bank, free, count), count))
                    except NoTransferSolution:
                        pass
                cost = lambda count: saved_value*max(0, count-(free == 5))
                plan, used = max(plans, key=lambda p: (p[0]['objective']-cost(p[1]), -p[1]))
                step = plan['steps'][0]
            points = lambda i: sum(actual[t].get(i, (0, 0))[0] for t in targets)
            if used:
                moves.append(dict(event=event, count=used, expected=sum(ahead.get(i, 0.) for i in step['in'])
                                  - sum(ahead.get(i, 0.) if pool[i]['can_select'] else 0. for i in step['out']),
                                  realized=sum(map(points, step['in']))-sum(map(points, step['out'])),
                                  gone=any(not pool[i]['can_select'] for i in step['out']), hits=hits, finished=finished))
            for i in step['out']:
                paid.pop(i)
            for i in step['in']:
                paid[i] = pool[i]['now_cost']
            bank = step['bank_after']
        if squads is not None:
            squads[event] = dict(paid), bank
        rows = table(view, forecasts[event][event], paid)
        rows = [r for r in rows if r['player_id'] in paid]
        lineup = solve(rows, event, season, {i: selling_price(paid[i], pool[i]['now_cost']) for i in paid},
                       bank, free, 0)['lineups']
        lineup = lineup.get(event) or lineup[str(event)]
        result = [actual[event].get(r['player_id'], (0, 0)) for r in rows]
        score = evaluate_squad(lineup, rows, np.array([[r[0] for r in result]], float), np.array([[r[1] > 0 for r in result]]))
        total += float(score['points'][0])-hits
        weeks.append(float(score['points'][0])-hits)
        free = min(5, max(free-used, 0)+1)
    return dict(total=total, weeks=weeks, moves=moves)

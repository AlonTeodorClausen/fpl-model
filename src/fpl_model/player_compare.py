"""A player's season so far beside what the model expected and expects. Reads saved files only."""
from collections import defaultdict
import json

from fpl_model.forecast_review import STANDARD_MODEL
from fpl_model.saved_reports import advice_row, latest_for_deadline

HORIZON = 4      # rounds in a saved forecast
RECENT = 5       # rounds called recent form


def played_events(data):
    """Rounds whose matches are all over, also before FPL has made the points final."""
    games = defaultdict(list)
    for f in data['fixtures']:
        games[f.get('event')].append(bool(f.get('finished') or f.get('finished_provisional')))
    return [e['id'] for e in sorted(data['events'], key=lambda e: e['id']) if games.get(e['id']) and all(games[e['id']])]


def histories(data, wanted, events):
    """{player: {event: dict(points, minutes, price)}}. A round with two matches is added up; without one it is left out."""
    found, events = {i: {} for i in wanted}, set(events)
    for r in data['histories']:
        if r['player_id'] not in found or r['event'] not in events:
            continue
        row = found[r['player_id']].setdefault(r['event'], dict(points=0, minutes=0, matches=0, price=None))
        row['points'] += r['total_points']
        row['minutes'] += r['minutes'] or 0
        row['matches'] += 1
        row['price'] = (r.get('official_history') or {}).get('value') or row['price']
    return found


def read_forecast(path):
    """{event: {player: the few numbers the page needs}} from one saved run."""
    keep = ('xp', 'p10', 'p90', 'expected_minutes', 'p_start')
    return {int(e): {r['player_id']: {k: r.get(k) for k in keep} for r in rows}
            for e, rows in json.loads(path.read_text())['players_by_event'].items()}


def saved_forecast(reports, data, event, use_odds, read=read_forecast):
    """The newest saved run that covers a round: made for that round, or else one of the three before it. None without one."""
    deadlines = {e['id']: e['deadline_time'] for e in data['events']}
    for start in range(event, max(0, event-HORIZON), -1):
        row = start in deadlines and (advice_row(reports, start, deadlines[start], use_odds)
                                      or latest_for_deadline(reports, start, deadlines[start], STANDARD_MODEL))
        if row:
            forecast = read(row['path'])
            if forecast.get(event):  # some runs cover only their first round
                return forecast
    return None


def expected_before(reports, data, events, use_odds, read=read_forecast):
    """{event: {player: points}} that was expected before each played round, where a run was saved."""
    runs = {e: saved_forecast(reports, data, e, use_odds, read) for e in events}
    return {e: {i: r['xp'] for i, r in run[e].items()} for e, run in runs.items() if run}


def summary(history, ahead, played, price):
    """The numbers the comparison table shows for one player; None where there is nothing to show."""
    matches = sum(r['matches'] for r in history.values())
    recent = [history.get(e) for e in played[-RECENT:]]
    points, expected = sum(r['points'] for r in history.values()), sum(r['xp'] for r in ahead.values()) if ahead else None
    first = ahead[min(ahead)] if ahead else {}
    return dict(price=price, points=points if history else None, per_match=points/matches if matches else None,
                recent=sum(r['points'] for r in recent if r) if history else None,
                minutes=sum(r['minutes'] for r in recent if r)/len(recent) if recent and history else None,
                start=first.get('p_start'), expected=expected, value=expected/(price/10) if expected is not None and price else None)


def alternative(data, ahead, player, owned=()):
    """The player in the same position, at most £0.5m dearer, whom the model expects most from in the coming rounds."""
    pool = {p['id']: p for p in data['players']}
    me = pool[player]
    total = {i: sum(rows[i]['xp'] for rows in ahead.values() if i in rows) for i in set().union(*ahead.values())} if ahead else {}
    rivals = [i for i in total if i != player and i in pool and i not in owned and pool[i]['element_type'] == me['element_type']
              and pool[i]['now_cost'] <= me['now_cost']+5]
    return max(rivals, key=lambda i: (total[i], -i), default=None)


def planned_swap(steps, data):
    """The first planned sale and the player who takes the place, or None."""
    position = {p['id']: p['element_type'] for p in data['players']}
    for step in steps:
        if step.get('chip') == 'free_hit':
            continue
        for sold in step['out']:
            bought = next((i for i in step['in'] if position.get(i) == position.get(sold)), None)
            if bought:
                return [sold, bought]
    return None

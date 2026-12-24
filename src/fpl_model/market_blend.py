"""Betting odds as one factor in model v3 (notes/odds_blend.md).

Model v3 has its own expected goals for each club in a match. The odds have
theirs. The blend is a weighted geometric mean of the two. A player's own share
is untouched: the attack changes by the same factor as the club's goals, and
clean sheets follow the opponent's. Minutes are never changed by odds.

Odds exist for the next round only. What they say about two clubs is carried
into the later rounds by moving the clubs' attack and defence part of the way.
"""
import csv
from datetime import datetime, time, timedelta, timezone
import io
import math
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from fpl_model.defensive_odds import PROB_KEYS, fit_market, local_kickoff, match_fixture, remove_margin
from fpl_model.label_contracts import utc

SUFFIX = '_odds'  # added to the version of the model the odds are blended into
VERSION = 'component_v3'+SUFFIX
WEIGHT = .5   # share of the odds in the blend for the next round
CARRY = 1.    # share of that correction kept for the later rounds
MIN_BOOKS = 3
MAX_AGE = timedelta(hours=48)  # older saved odds are not used
LONDON = ZoneInfo('Europe/London')
ARCHIVE_COLUMNS = ('AvgH', 'AvgD', 'AvgA', 'Avg>2.5', 'Avg<2.5')
ARCHIVE_NAMES = {'Man United': 'Man Utd', 'Tottenham': 'Spurs', 'Sheffield United': 'Sheffield Utd'}


def goals(prices):
    """Expected goals (home, away) from five decimal prices; None if they do not fit together."""
    try:
        fitted = fit_market(prices, PROB_KEYS)
    except ValueError:
        return None
    return fitted['home_goals'], fitted['away_goals']


def consensus(event):
    """Median price per outcome over the bookmakers; (prices, why not)."""
    names = {event.get('home_team'): 'home', 'Draw': 'draw', event.get('away_team'): 'away'}
    result, totals = [], []
    for book in event.get('bookmakers') or []:
        for market in book.get('markets') or []:
            try:
                if market['key'] == 'h2h':
                    row = {names[o['name']]: float(o['price']) for o in market['outcomes']}
                    keep, need = result, ('home', 'draw', 'away')
                elif market['key'] == 'totals':
                    row = {o['name'].lower()+'25': float(o['price']) for o in market['outcomes'] if o.get('point') == 2.5}
                    keep, need = totals, ('over25', 'under25')
                else:
                    continue
                if set(row) == set(need):
                    remove_margin([row[k] for k in need])  # refuses impossible prices
                    keep.append(row)
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
    if len(result) < MIN_BOOKS:
        return None, 'for få bookmakere'
    if not totals:
        return None, 'mangler over/under 2,5 mål'
    return {k: median(r[k] for r in rows) for rows in (result, totals) for k in rows[0]}, None


def live_market(rows, source, data, event, origin):
    """Odds goals for a round's matches, from one saved snapshot taken before now and the deadline."""
    deadline = utc(next(e['deadline_time'] for e in data['events'] if e['id'] == event))
    taken = utc(source['available_at'])
    problem = ('hentet efter prognosen' if taken > utc(origin) else 'hentet efter deadline' if taken >= deadline else None)
    found, missing = {}, {}
    matched = {}
    for row in rows:
        match = match_fixture(row, data['teams'], data['fixtures'], api=True)
        if match['status'] == 'matched':
            matched.setdefault(match['fixture_id'], []).append(row)
    for f in sorted((f for f in data['fixtures'] if f.get('event') == event), key=lambda f: f['id']):
        own, reason = matched.get(f['id'], []), problem
        if not reason and len(own) != 1:
            reason = 'ingen odds' if not own else 'flere odds for samme kamp'
        if not reason:
            prices, reason = consensus(own[0])
            fitted = goals(prices) if prices else None
            if fitted:
                found[f['id']] = fitted
                continue
            reason = reason or 'odds passer ikke sammen'
        missing[f['id']] = reason
    return dict(event=event, goals=found, missing=missing, available_at=source['available_at'],
                snapshot=source.get('snapshot_id'), weight=WEIGHT, carry=CARRY)


def latest_market(raw_root, data, event, origin):
    """The newest saved odds that may be used for this round; None if none cover a match."""
    from fpl_model.io import SnapshotError
    from fpl_model.odds_comparison import load_odds
    origin = utc(origin)
    for path in sorted(Path(raw_root).glob('*/manifest.json'), reverse=True):
        try:
            if not (path.parent/'COMPLETE').is_file() or '"the_odds_api"' not in path.read_text():
                continue
            rows, source = load_odds(path.parent, 'the_odds_api')
            if source.get('failure'):
                continue
            taken = utc(source['available_at'])
        except (SnapshotError, OSError, ValueError, KeyError):
            continue
        if taken > origin:
            continue
        if origin-taken > MAX_AGE:
            return None
        market = live_market(rows, source, data, event, origin)
        return market if market['goals'] else None
    return None


def collected_at(kickoff):
    """When the archive took a match's odds: Friday (Fri-Mon matches) or Tuesday (Tue-Thu), 16:00 in London."""
    local = kickoff.astimezone(LONDON)
    back = (local.weekday()-4) % 7 if local.weekday() in (4, 5, 6, 0) else local.weekday()-1
    return datetime.combine(local.date()-timedelta(days=back), time(16), LONDON).astimezone(timezone.utc)


def archive_market(path, teams, fixtures):
    """{fixture_id: (home goals, away goals, collected)} for a finished season; refuses gaps in the match list."""
    names = {t['name']: t['id'] for t in teams}
    games = {(f['team_h'], f['team_a']): f for f in fixtures}
    result = {}
    for row in csv.DictReader(io.StringIO(Path(path).read_text('utf-8-sig'))):
        if row.get('Div') != 'E0':
            continue
        home, away = (names[ARCHIVE_NAMES.get(row[k], row[k])] for k in ('HomeTeam', 'AwayTeam'))
        game = games[home, away]
        kickoff = local_kickoff(row['Date'], row['Time'])
        if abs(kickoff-utc(game['kickoff_time'])) > timedelta(hours=26):
            raise ValueError(f"{row['HomeTeam']}-{row['AwayTeam']}: kampdatoen passer ikke.")
        fitted = goals(dict(zip(PROB_KEYS, (row[c] for c in ARCHIVE_COLUMNS))))
        if fitted:
            result[game['id']] = (*fitted, collected_at(kickoff))
    return result


def archive_round(archive, fixtures, event, deadline, *, weight=WEIGHT, carry=CARRY):
    """The odds that were already collected at a round's deadline."""
    known = {f['id']: archive[f['id']][:2] for f in fixtures
             if f['event'] == event and f['id'] in archive and archive[f['id']][2] <= utc(deadline)}
    return dict(event=event, goals=known, weight=weight, carry=carry)


def carried(strength, market, fixtures):
    """Clubs' attack and defence after part of the odds' correction, for rounds without odds of their own."""
    from fpl_model.team_strength import fixture_means
    share = market['weight']*market['carry']/2  # half to the attack, half to the defence it meets
    attack, defence = dict(strength['attack']), dict(strength['defence'])
    seen = {}
    for f in fixtures:
        if f['id'] not in market['goals']:
            continue
        own = fixture_means(strength, f)[0]
        for team, opponent, model, odds in ((f['team_h'], f['team_a'], own[0], market['goals'][f['id']][0]),
                                            (f['team_a'], f['team_h'], own[1], market['goals'][f['id']][1])):
            step = share*math.log(odds/model)
            for table, key in ((attack, team), (defence, opponent)):
                seen.setdefault((id(table), key), (table, key, []))[2].append(step)
    for table, key, steps in seen.values():
        table[key] = table.get(key, 1.)*math.exp(sum(steps)/len(steps))
    return dict(strength, attack=attack, defence=defence)


def blended_means(strength, moved, fixture, market):
    """Like team_strength.fixture_means, with the odds as a factor. Also what each side of the blend said."""
    from fpl_model.team_strength import fixture_means
    model, player, context = fixture_means(strength, fixture)
    odds = market['goals'].get(fixture['id'])
    if odds is None:
        # A club's own attack is not in the player factor, so its correction is added here.
        goals_, _, context = fixture_means(moved, fixture)
    else:
        w = market['weight']
        goals_ = tuple(m**(1-w)*o**w for m, o in zip(model, odds))
    player = tuple(p*g/m for p, g, m in zip(player, goals_, model))
    detail = dict(model_goals=list(model), odds_goals=list(odds) if odds else None, weight=market['weight'] if odds else 0.,
                  goals=list(goals_))
    return goals_, player, context, detail

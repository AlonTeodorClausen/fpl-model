"""Replay finished seasons as if each deadline were still ahead.

`load_season` turns the historical CSV files into the same shape as an official
snapshot. `origin_view` removes everything that happened after a deadline, so a
forecast made from it cannot use the future. Nothing here changes a model.

Known gaps, all stated in notes/season_backtest.md: old injury news and exact
deadlines are not in the source (a deadline is taken as 90 minutes before the
round's first kickoff), and seasons before 2025-26 had no points for defensive
contributions, so those points are switched off there.
"""
from collections import defaultdict
from datetime import timedelta
import json
import lzma
from pathlib import Path

import numpy as np
import pandas as pd

from fpl_model.crowd_signals import FIELDS
from fpl_model.history_coverage import history_window
from fpl_model.label_contracts import utc
from fpl_model.simulation import simulate

SEASONS = ('2023-24', '2024-25', '2025-26')
POSITIONS = {'GK': 1, 'GKP': 1, 'DEF': 2, 'MID': 3, 'FWD': 4}
RATES = ('expected_goals', 'expected_assists', 'saves', 'yellow_cards', 'red_cards', 'own_goals',
         'penalties_missed', 'penalties_saved', 'bonus', 'defensive_contribution', 'goals_scored', 'assists', 'threat',
         'creativity', 'influence', 'bps', 'goals_conceded', 'transfers_balance')


def load_season(root, season, first_event=1):
    """Rows, fixtures and rounds of one finished season; refuses inconsistent files.

    `first_event` drops earlier rounds entirely: 2022-23 has no starts or xG before GW16.
    """
    folder = Path(root)/season
    rows = pd.read_csv(folder/'gws/merged_gw.csv', low_memory=False)
    fixtures = pd.read_csv(folder/'fixtures.csv')
    raw = pd.read_csv(folder/'players_raw.csv', low_memory=False)
    rows = rows[rows.position.isin(POSITIONS)].drop_duplicates()
    fixtures = fixtures[fixtures.event >= first_event]
    rows = rows[rows.fixture.isin(fixtures.id)]
    if rows.duplicated(['element', 'fixture']).any():
        raise ValueError(f'{season}: samme spiller har to forskellige rækker i en kamp.')
    if not fixtures.finished.all() or rows.isna()[['minutes', 'starts', 'value', 'kickoff_time']].any().any():
        raise ValueError(f'{season}: kampe eller spillerrækker er ufuldstændige.')
    per_match = rows.groupby('fixture').starts.sum()
    if (per_match < 20).any():
        raise ValueError(f'{season}: startere mangler i {int((per_match < 20).sum())} kampe.')
    rows = rows.merge(fixtures[['id', 'event', 'team_h', 'team_a']], left_on='fixture', right_on='id', suffixes=('', '_f'))
    rows['team_id'] = np.where(rows.was_home, rows.team_h, rows.team_a)
    has_defence = 'defensive_contribution' in rows
    histories = []
    for r in rows.sort_values(['kickoff_time', 'fixture', 'element']).to_dict('records'):
        row = dict(player_id=int(r['element']), fixture_id=int(r['fixture']), event=int(r['event']),
                   team_id=int(r['team_id']), kickoff_time=r['kickoff_time'], minutes=int(r['minutes']),
                   starts=int(r['starts']), total_points=int(r['total_points']), label_state='final',
                   price=int(r['value']), selected=int(r['selected']), available_at=r['kickoff_time'])
        row.update({k: float(r[k]) for k in RATES if k in r})
        histories.append(row)
    latest = rows.drop_duplicates('element', keep='last')
    names, codes = dict(zip(raw.id, raw.web_name)), dict(zip(raw.id, raw.code)) if 'code' in raw else {}
    players = [dict(id=int(e), code=int(codes.get(e, 0)), element_type=POSITIONS[p], web_name=str(names.get(e, n)))
               for e, p, n in zip(latest.element, latest.position, latest.name)]
    games = [dict(id=int(f['id']), event=int(f['event']), team_h=int(f['team_h']), team_a=int(f['team_a']),
                  kickoff_time=f['kickoff_time'], finished=True, team_h_score=int(f['team_h_score']),
                  team_a_score=int(f['team_a_score'])) for f in fixtures.to_dict('records')]
    first = {}
    for f in games:
        first[f['event']] = min(first.get(f['event'], utc(f['kickoff_time'])), utc(f['kickoff_time']))
    events = [dict(id=e, deadline_time=(at-timedelta(minutes=90)).isoformat()) for e, at in sorted(first.items())]
    by_player, by_round = defaultdict(list), defaultdict(list)
    for h in histories:
        by_player[h['player_id']].append(h)
        by_round[h['player_id'], h['event']].append(h)
    return dict(season=season, players=players, fixtures=games, events=events, histories=histories,
                by_player=dict(by_player), by_round=dict(by_round), has_defence=has_defence)


def load_status(root, season):
    """FPL's status for every player shortly before each deadline (scripts/fetch_status_history.py)."""
    rows = pd.read_csv(Path(root)/'status/status.csv', dtype=str, keep_default_na=False)
    out = {}
    for r in rows[rows.season == season].to_dict('records'):
        at, players = out.setdefault(int(r['event']), (r['observed_at'], {}))
        chance = r['chance_of_playing_next_round']
        players[int(r['player_id'])] = dict(status=r['status'], chance_of_playing_next_round=float(chance) if chance else None,
                                            news=r['news'], news_added=r['news_added'] or None)
    return out


def load_crowd(root, season):
    """FPL's transfers, ownership and own forecast shortly before each deadline, from the same saved files as the status."""
    out = {}
    for path in sorted((Path(root)/'status/raw').glob(f'{season}_GW*.json.xz')):
        players = json.loads(lzma.decompress(path.read_bytes()))['elements']
        out[int(path.name.split('_GW')[1][:2])] = {p['id']: {k: p.get(k) for k in FIELDS} for p in players}
    return out


def from_snapshot(data):
    """The finished rounds of the running season from an official snapshot, in the same shape as `load_season`."""
    done = {e['id'] for e in data['events'] if e.get('finished')}
    fixtures = [dict(id=f['id'], event=f['event'], team_h=f['team_h'], team_a=f['team_a'], kickoff_time=f['kickoff_time'], finished=True,
                     team_h_score=f['team_h_score'], team_a_score=f['team_a_score'])
                for f in data['fixtures'] if f.get('event') in done and f.get('finished')]
    played, histories = {f['id'] for f in fixtures}, []
    for r in data['histories']:
        if r['fixture_id'] not in played or r.get('label_state') != 'final':
            continue
        source = r['official_history']
        histories.append(dict(player_id=r['player_id'], fixture_id=r['fixture_id'], event=r['event'], team_id=r['team_id'],
                              kickoff_time=r['kickoff_time'], minutes=r['minutes'], starts=r['starts'], total_points=r['total_points'],
                              label_state='final', price=source['value'], selected=source['selected'], available_at=r['kickoff_time'],
                              **{k: float(source[k]) for k in RATES}))
    histories.sort(key=lambda r: (utc(r['kickoff_time']), r['fixture_id'], r['player_id']))
    by_player, by_round = defaultdict(list), defaultdict(list)
    for h in histories:
        by_player[h['player_id']].append(h)
        by_round[h['player_id'], h['event']].append(h)
    players = [dict(id=p['id'], code=p['code'], element_type=p['element_type'], web_name=p['web_name'])
               for p in data['players'] if p['id'] in by_player]
    events = [dict(id=e['id'], deadline_time=e['deadline_time']) for e in data['events'] if e['id'] in done]
    return dict(season=data['season'], players=players, fixtures=fixtures, events=events, histories=histories,
                by_player=dict(by_player), by_round=dict(by_round), has_defence=True)


def origin_view(data, event):
    """What was known at a round's deadline: earlier rows only, and no later scores."""
    deadline = utc(next(e['deadline_time'] for e in data['events'] if e['id'] == event))
    known = lambda r: r['event'] < event and utc(r['kickoff_time']) < deadline
    fixtures = [f if known(f) else {k: v for k, v in f.items() if k not in ('team_h_score', 'team_a_score')} | {'finished': False}
                for f in data['fixtures']]
    past = [f for f in fixtures if f['finished']]
    players, histories, usable = [], [], set()
    for p in data['players']:
        own = [r for r in data['by_player'][p['id']] if known(r)]
        if not own:
            continue
        histories.extend(own)
        team = own[-1]['team_id']
        # The deadline price is the one recorded with the player's row in this round.
        now = data['by_round'].get((p['id'], event))
        players.append(dict(p, team=team, now_cost=(now or own)[-1]['price'], can_select=now is not None))
        if len(own) >= 2 and history_window(own, past, team)['usable']:
            usable.add(p['id'])
    known_status = {}
    if 'status' in data:
        observed_at, saved = data['status'][event]
        if utc(observed_at) >= deadline:
            raise ValueError('Status er gemt efter deadline.')
        players = [dict(p, **saved.get(p['id'], {})) for p in players]
        known_status = dict(status_at=observed_at)
        if 'crowd' in data:  # saved in the same file, so at the same time
            players = [dict(p, **data['crowd'][event].get(p['id'], {})) for p in players]
    return dict(season=data['season'], event=event, as_of_at=deadline.isoformat(), events=data['events'],
                fixtures=fixtures, histories=histories, players=players, role_prior_players=players,
                usable=usable, defensive_points=data['has_defence'], **known_status)


def forecast(view, event, config, *, draws, seed, evolution=None, only_usable=True, market=None):
    """Forecast one round (this one or a later one) from what the view knows.

    With saved status, the models before v5 get FPL's percentages the way the app gives them.
    """
    if event < view['event']:
        raise ValueError('En prognose kan ikke laves for en runde før udgangspunktet.')
    players = [p for p in view['players'] if not only_usable or p['id'] in view['usable']]
    factors = {}
    if view.get('status_at') and not (evolution and evolution.minutes_method in ('model_v5', 'model_v6')):
        factors = app_factors(players, event > view['event'])
    return simulate(dict(view, players=players), event, config, draws=draws, seed=seed+event,
                    retrospective=True, evolution=evolution, market=market, availability_overrides=factors)


def app_factors(players, later):
    """FPL's chance of playing; a 75 % doubt is over after the first round (`short_doubt_next_gw`)."""
    from fpl_model.status_signals import chance_of
    return {p['id']: 1. if later and p['status'] == 'd' and chance == .75 else chance
            for p in players if 'status' in p for chance in (chance_of(p),) if chance < 1}


def load_odds(root, season):
    """Archived odds as expected goals per match (scripts/fetch_historical_odds.py)."""
    from fpl_model.market_blend import archive_market
    teams = pd.read_csv(Path(root)/season/'teams.csv')[['id', 'name']].to_dict('records')
    return archive_market(Path(root)/'odds'/f'{season}.csv', teams, load_season(root, season)['fixtures'])


def model_settings(model, data, view):
    """A model is its evolution settings, or (settings, odds weight, share carried to later rounds)."""
    if not isinstance(model, tuple):
        return dict(evolution=model)
    from fpl_model.market_blend import archive_round
    evolution, weight, carry = model
    return dict(evolution=evolution, market=archive_round(data['odds'], data['fixtures'], view['event'], view['as_of_at'],
                                                         weight=weight, carry=carry))


def outcome(data, player_id, event):
    """Real points and minutes in a round; None if the player had no row."""
    rows = data['by_round'].get((player_id, event))
    return None if rows is None else (sum(r['total_points'] for r in rows), sum(r['minutes'] for r in rows))


def is_regular(rows):
    minutes = [r['minutes'] for r in rows]
    return len(minutes) >= 2 and np.mean(minutes) >= 60 and np.mean([m > 0 for m in minutes]) >= .75


def evaluate_round(data, event, config, models, *, draws=1000, seed=42, ahead=0):
    """Score every model on exactly the same players in one round, forecast `ahead` rounds earlier."""
    view = origin_view(data, event)
    origin, event = event, event+ahead
    scheduled = defaultdict(set)
    for f in data['fixtures']:
        if f['event'] == event:
            scheduled[f['team_h']].add(f['id'])
            scheduled[f['team_a']].add(f['id'])
    sims = {name: forecast(view, event, config, draws=draws, seed=seed, **model_settings(model, data, view))
            for name, model in models.items()}
    records = []
    for i, p in enumerate(next(iter(sims.values())).players):
        target = data['by_round'].get((p['id'], event), [])
        if not target or {r['fixture_id'] for r in target} != scheduled[p['team']]:
            continue  # moved club or blank round
        own = [r for r in data['by_player'][p['id']] if r['event'] < origin and utc(r['kickoff_time']) < utc(view['as_of_at'])]
        actual, minutes = outcome(data, p['id'], event)
        row = dict(season=data['season'], event=event, player_id=p['id'], position=p['element_type'],
                   regular=bool(is_regular(own)), actual=actual, minutes=minutes,
                   reference=float(np.mean([r['total_points'] for r in own])*len(target)),
                   reference_minutes=float(np.mean([r['minutes'] for r in own])*len(target)))
        for name, sim in sims.items():
            points = np.sort(sim.points[:, i].astype(float))
            n = len(points)
            row[name] = dict(points=float(points.mean()), minutes=float(sim.minutes[:, i].mean()),
                             dnp=float((sim.minutes[:, i] == 0).mean()),
                             crps=float(np.abs(points-actual).mean()
                                        - np.sum((2*np.arange(1, n+1)-n-1)*points)/(n*n)),
                             low=float(np.quantile(points, .1)), high=float(np.quantile(points, .9)))
        records.append(row)
    return records

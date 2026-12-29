"""Odds as a factor in v3 and v4: only odds known in time, minutes untouched, no change where odds are missing."""
from datetime import datetime, timedelta, timezone
import json
import math

import pytest

from fpl_model import autopilot, market_blend as mb
from fpl_model.model_evolution import model_v3, model_v4, model_v5, model_v6
from fpl_model.models.baseline import BaselineConfig
from fpl_model.preferences import set_use_odds, use_odds
from fpl_model.saved_reports import ADVICE_MODEL, ODDS_MODEL, PREVIOUS_MODEL, PREVIOUS_ODDS_MODEL, advice_row

STRENGTH = dict(attack={1: 1.2, 2: .9}, defence={1: .8, 2: 1.1}, home_goals=1.55, away_goals=1.25)
GAME = dict(id=7, event=5, team_h=1, team_a=2, kickoff_time='2026-09-12T14:00:00Z')
LATER = dict(id=8, event=6, team_h=2, team_a=1, kickoff_time='2026-09-19T14:00:00Z')


def market(goals, **changes):
    return dict(dict(event=5, goals=goals, weight=.5, carry=1.), **changes)


def book(home=2., draw=3.5, away=4., over=1.9, under=1.9, point=2.5):
    return dict(markets=[dict(key='h2h', outcomes=[dict(name='A', price=home), dict(name='Draw', price=draw), dict(name='B', price=away)]),
                         dict(key='totals', outcomes=[dict(name='Over', price=over, point=point), dict(name='Under', price=under, point=point)])])


def test_version_matches_the_saved_report_family():
    assert mb.VERSION == PREVIOUS_ODDS_MODEL and ADVICE_MODEL+mb.SUFFIX == ODDS_MODEL


def test_next_round_is_the_middle_of_model_and_odds_and_players_follow_their_club():
    from fpl_model.team_strength import fixture_means
    model, player, _ = fixture_means(STRENGTH, GAME)
    odds = market({7: (3., .5)})
    goals, factors, _, detail = mb.blended_means(STRENGTH, mb.carried(STRENGTH, odds, [GAME]), GAME, odds)
    assert goals == pytest.approx((math.sqrt(model[0]*3.), math.sqrt(model[1]*.5)))
    assert [f/p for f, p in zip(factors, player)] == pytest.approx([g/m for g, m in zip(goals, model)])
    assert detail['odds_goals'] == [3., .5]


def test_a_match_without_odds_is_exactly_v3_and_later_rounds_move_the_same_way():
    from fpl_model.team_strength import fixture_means
    empty = market({})
    assert mb.blended_means(STRENGTH, mb.carried(STRENGTH, empty, [GAME]), GAME, empty)[:2] == fixture_means(STRENGTH, GAME)[:2]
    odds = market({7: (3., .5)})  # club 1 stronger and club 2 weaker than the model thinks
    moved = mb.carried(STRENGTH, odds, [GAME, LATER])
    before, after = fixture_means(STRENGTH, LATER)[0], mb.blended_means(STRENGTH, moved, LATER, odds)[0]
    assert after[1] > before[1] and after[0] < before[0]
    assert STRENGTH['attack'] == {1: 1.2, 2: .9}


def test_consensus_is_a_median_and_ignores_other_goal_lines_and_bad_prices():
    event = dict(home_team='A', away_team='B', bookmakers=[book(2.), book(2.2), book(9., point=3.5), book(.5)])
    prices, reason = mb.consensus(event)
    assert reason is None and prices['home'] == 2.2 and prices['over25'] == 1.9
    assert mb.consensus(dict(event, bookmakers=[book()]*2)) == (None, 'for få bookmakere')
    assert mb.consensus(dict(event, bookmakers=[book(point=3.5)]*3)) == (None, 'mangler over/under 2,5 mål')


def live(taken, origin='2026-09-12T09:00:00Z', rows=1):
    data = dict(teams=[dict(id=1, name='Arsenal'), dict(id=2, name='Fulham')], fixtures=[GAME],
                events=[dict(id=5, deadline_time='2026-09-12T12:30:00Z')])
    row = dict(sport_key='soccer_epl', home_team='Arsenal', away_team='Fulham', commence_time=GAME['kickoff_time'], bookmakers=[book()]*3)
    text = json.loads(json.dumps(row).replace('"A"', '"Arsenal"').replace('"B"', '"Fulham"'))
    return mb.live_market([text]*rows, dict(available_at=taken, snapshot_id='x'), data, 5, origin)


def test_only_odds_taken_before_the_forecast_and_the_deadline_count():
    assert list(live('2026-09-12T08:00:00Z')['goals']) == [7]
    assert live('2026-09-12T10:00:00Z')['missing'] == {7: 'hentet efter prognosen'}
    assert live('2026-09-12T13:00:00Z', origin='2026-09-12T14:00:00Z')['missing'] == {7: 'hentet efter deadline'}
    assert live('2026-09-12T08:00:00Z', rows=2)['missing'] == {7: 'flere odds for samme kamp'}
    assert live('2026-09-12T08:00:00Z', rows=0)['missing'] == {7: 'ingen odds'}


def test_archive_odds_count_from_friday_or_tuesday_afternoon_in_london():
    at = lambda *day: datetime(*day, 15, tzinfo=timezone.utc)
    assert mb.collected_at(at(2025, 1, 6)) == datetime(2025, 1, 3, 16, tzinfo=timezone.utc)  # Monday to the Friday before
    assert mb.collected_at(at(2025, 1, 8)) == datetime(2025, 1, 7, 16, tzinfo=timezone.utc)  # Wednesday to Tuesday
    assert mb.collected_at(at(2025, 5, 10)) == datetime(2025, 5, 9, 15, tzinfo=timezone.utc)  # summer time
    late = {7: (2., 1., datetime(2026, 9, 11, 15, tzinfo=timezone.utc))}
    assert mb.archive_round(late, [GAME], 5, '2026-09-11T17:00:00Z')['goals'] == {7: (2., 1.)}
    assert mb.archive_round(late, [GAME], 5, '2026-09-11T14:00:00Z')['goals'] == {}


@pytest.mark.parametrize('settings, family, with_odds', [(model_v3, PREVIOUS_MODEL, PREVIOUS_ODDS_MODEL), (model_v4, ADVICE_MODEL, ODDS_MODEL),
                                                         (model_v5, 'component_v5', 'component_v5_odds'), (model_v6, 'component_v6', 'component_v6_odds')])
def test_forecast_changes_points_but_not_the_chance_of_playing(tmp_path, settings, family, with_odds):
    from fpl_model.transfer_planner import forecast_bundle
    from test_transfer_planner import context
    data = context()
    games = [f for f in data['fixtures'] if f.get('event') == 5]
    odds = market({games[0]['id']: (4., .3)}, missing={}, available_at=data['as_of_at'], snapshot='x')
    kw = dict(origin_at='2026-09-09T13:00:00Z', cache_root=tmp_path, draws=100, evolution=settings())
    plain, blended = (forecast_bundle(data, [5, 6], BaselineConfig(), **kw, **extra) for extra in ({}, dict(market=odds)))
    assert blended['metadata']['model_version'] == with_odds and plain['metadata']['model_version'] == family
    rows = [{r['player_id']: r for r in b['rows'][5]} for b in (plain, blended)]
    assert all(rows[0][i]['p_start'] == rows[1][i]['p_start'] for i in rows[0])
    home = [i for i, r in rows[0].items() if r['team_id'] == games[0]['team_h']]
    assert sum(rows[1][i]['xp'] for i in home) > sum(rows[0][i]['xp'] for i in home)
    with pytest.raises(ValueError):
        forecast_bundle(data, [5], BaselineConfig(), **dict(kw, evolution=None), market=odds)
    with pytest.raises(ValueError):
        forecast_bundle(data, [5], BaselineConfig(), **kw, market=dict(odds, event=6))


def test_choice_is_off_until_chosen_and_the_plain_model_steps_in_when_odds_are_missing_or_old(tmp_path):
    assert not use_odds(tmp_path)
    set_use_odds(tmp_path, True)
    assert use_odds(tmp_path)
    row = lambda model, hour: dict(model=model, event=17, created_at=f'2026-12-25T{hour:02}:10:00Z')
    pick = lambda rows, odds: advice_row(rows, 17, '2026-12-26T11:00:00Z', odds)
    plain, odds = row(ADVICE_MODEL, 9), row(ODDS_MODEL, 9)
    assert pick([plain, odds], False) is plain and pick([plain, odds], True) is odds
    assert pick([plain], True) is plain and pick([], True) is None
    newer = row(ADVICE_MODEL, 16)
    assert pick([plain, odds, newer], True) is newer


def test_the_previous_model_is_shown_until_the_current_one_has_run():
    row = lambda model, hour: dict(model=model, event=17, created_at=f'2026-12-25T{hour:02}:10:00Z')
    pick = lambda rows, odds: advice_row(rows, 17, '2026-12-26T11:00:00Z', odds)
    old, old_odds, reference = row(PREVIOUS_MODEL, 16), row(PREVIOUS_ODDS_MODEL, 16), row('component_baseline_v1', 16)
    assert pick([old, old_odds, reference], False) is old and pick([old, old_odds], True) is old_odds
    assert pick([reference], False) is None
    current = row(ADVICE_MODEL, 9)
    assert pick([old, old_odds, current], False) is current and pick([old, old_odds, current], True) is current


def test_missing_key_or_a_failed_request_never_stops_the_autopilot(tmp_path, monkeypatch):
    from fpl_model.data_sources import the_odds_api as api
    monkeypatch.setattr(api, 'fetch_odds', lambda *a, **k: pytest.fail('request without a key'))
    assert autopilot.fetch_fresh_odds(tmp_path) == 'ingen nøgle til odds'
    (tmp_path/'.env').write_text('ODDS_API_KEY=hemmelig\n')

    def broken(*a, **k):
        raise RuntimeError('https://x?apiKey=hemmelig')
    monkeypatch.setattr(api, 'fetch_odds', broken)
    text = autopilot.fetch_fresh_odds(tmp_path)
    assert 'RuntimeError' in text and 'hemmelig' not in text


def test_briefing_says_when_odds_are_partial_or_missing():
    from test_autopilot import state
    base = state()
    main = dict(base['forecasts'][0], model=ODDS_MODEL)
    text = autopilot.briefing(dict(base, forecasts=[main, base['forecasts'][0]], odds=dict(matches=10, used=9, chosen=True)))
    assert 'Odds dækker 9 af 10 kampe' in text and 'Model v4 (sammenligning) er enig' in text
    assert 'ingen friske odds' in autopilot.briefing(dict(base, odds=dict(matches=10, used=0, chosen=True)))
    assert 'odds' not in autopilot.briefing(dict(base, odds=dict(matches=10, used=0, chosen=False))).lower()


def test_old_saved_odds_are_not_used(tmp_path, monkeypatch):
    from fpl_model import odds_comparison
    folder = tmp_path/'2026-09-10_1'
    folder.mkdir()
    (folder/'manifest.json').write_text('{"files": [{"source": "the_odds_api"}]}')
    (folder/'COMPLETE').write_text('')
    taken = '2026-09-10T09:00:00Z'
    monkeypatch.setattr(odds_comparison, 'load_odds', lambda *a: ([], dict(available_at=taken, snapshot_id='x')))
    monkeypatch.setattr(mb, 'live_market', lambda *a: dict(goals={7: (1., 1.)}))
    at = lambda hours: datetime(2026, 9, 10, 9, tzinfo=timezone.utc)+timedelta(hours=hours)
    find = lambda hours: mb.latest_market(tmp_path, {}, 5, at(hours).isoformat())
    assert find(47) and find(49) is None and find(-1) is None

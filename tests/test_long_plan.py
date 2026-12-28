"""The long plan: return dates, which wildcard rounds are tried, and a page that never replaces the advice."""
from copy import deepcopy
from datetime import date, datetime, timezone
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app_pages import open_tool
from fpl_model import long_plan
from fpl_model.availability import resolve_horizon_availability, return_date
from fpl_model.my_team import save_profile
from fpl_model.optimizer.transfer_sequences import MAX_ROUNDS, optimize_sequence
from fpl_model.saved_reports import counting_reports, saved_reports
from test_chips import context, ready_profile
from test_my_team_app import setup
from test_transfer_planner import bundle
from test_transfer_sequences import case

APP = str(Path(__file__).resolve().parents[1]/'app.py')
ORIGIN = '2026-12-28T09:00:00Z'


def test_return_date_reads_fpls_own_words_and_finds_the_year():
    today = date(2026, 12, 28)
    read = lambda news: return_date(dict(news=news), today)
    assert read('Thigh injury - Expected back 30 Dec') == date(2026, 12, 30)
    assert read('Suspended until 2 Jan') == date(2027, 1, 2)
    assert read('Hamstring injury - Expected back 20 Dec') == date(2026, 12, 20)
    for news in ('Knee injury - Unknown return date', 'Has joined Oxford United on loan until January', 'Expected back 31 Feb', '', None):
        assert read(news) is None


def test_a_player_counts_again_from_fpls_date_but_other_policies_are_unchanged():
    player = lambda i, status, news, chance=0: dict(id=i, team=i, status=status, news=news, chance_of_playing_next_round=chance)
    players = [player(1, 'i', 'Expected back 2 Jan'), player(2, 's', 'Suspended until 2 Jan'), player(3, 'i', 'Unknown return date'), player(4, 'd', '', 75),
               player(5, 'u', 'Expected back 2 Jan')]
    fixtures = [dict(event=e, team_h=a, team_a=b, kickoff_time=day) for e, day in ((18, '2026-12-30T19:30:00Z'), (19, '2027-01-02T15:00:00Z'), (20, '2027-01-06T19:30:00Z'))
                for a, b in ((1, 2), (3, 4), (5, 6))]
    _, derived = resolve_horizon_availability(players, [18, 19, 20], [], ORIGIN, 'return_dates', fixtures)
    assert {(r['player_id'], r['event']): r['factor'] for r in derived} == {(1, 19): .5, (1, 20): 1., (2, 19): 1., (2, 20): 1., (4, 19): 1., (4, 20): 1.}
    _, short = resolve_horizon_availability(players, [18, 19, 20], [], ORIGIN, 'short_doubt_next_gw', fixtures)
    assert {r['player_id'] for r in short} == {4}
    own = [dict(player_id=1, event=19, factor=0., reason='mit valg', observed_at=ORIGIN)]
    records, _ = resolve_horizon_availability(players, [18, 19, 20], own, ORIGIN, 'return_dates', fixtures)
    assert [r['factor'] for r in records if r['player_id'] == 1 and r['event'] == 19] == [0.]


def test_wildcard_rounds_follow_the_reset_after_gw19_and_leave_time_to_pay_off():
    profile = ready_profile()
    halves = profile['chip_inventory']['halves']
    halves['first']['wildcard'].update(status='used', used_event=7)
    assert long_plan.wildcard_rounds(profile, list(range(18, 28))) == [20, 21, 22, 23, 24]
    assert long_plan.wildcard_rounds(profile, list(range(33, 39))) == [33, 34, 35, 36, 37, 38]
    halves['second']['wildcard'].update(status='used', used_event=21)
    assert long_plan.wildcard_rounds(profile, list(range(22, 32))) == []


def test_ten_rounds_are_possible_eleven_are_not_and_wanted_players_are_in_from_the_wildcard():
    profile, rows = case()
    profile = dict(ready_profile(), players=profile['players'], bank=0)
    rows[3]['team_id'] = 10
    events = list(range(6, 6+MAX_ROUNDS))
    solve = lambda span, **k: optimize_sequence({e: deepcopy(rows) for e in span}, profile, first_count=None, free_count=True, chip_context=context(span), **k)
    assert len(solve(events[:4])['steps']) == 4
    with pytest.raises(ValueError, match='1–10'):
        solve([*events, 16])
    outsider = next(r['player_id'] for r in rows if r['player_id'] not in {p['player_id'] for p in profile['players']})
    plan = solve(events[:3], chip_plan={7: 'wildcard'}, wanted=(outsider,), wanted_from=7)
    assert [outsider in s['squad'] for s in plan['steps']] == [False, True, True]
    with pytest.raises(ValueError, match='ønskede'):
        solve(events[:3], wanted=(outsider,))


@pytest.fixture
def report(tmp_path, monkeypatch):
    monkeypatch.setattr(long_plan, 'AFTER', 1)
    forecast = bundle(tmp_path)
    forecast['metadata'].setdefault('source_available_at', ORIGIN)
    forecast['metadata'].setdefault('derived_availability_assumptions', [])
    return forecast, long_plan.make_plan(forecast, ready_profile())


def test_every_wildcard_round_is_compared_with_the_plan_without(report):
    forecast, result = report
    assert [p['wildcard'] for p in result['plans']] == [None, *forecast['events']]
    base = result['plans'][0]
    assert base['gain'] == 0 and all(p['gain'] == pytest.approx(p['total_points']-base['total_points']) for p in result['plans'])
    for p in result['plans']:
        assert [s['event'] for s in p['steps'] if s.get('chip')] == ([p['wildcard']] if p['wildcard'] else [])
    shown = {r['player_id'] for r in result['players_by_event'][forecast['events'][0]]}
    assert all(set(s['squad']) <= shown for p in result['plans'] for s in p['steps'])


def test_the_verdict_saves_a_wildcard_that_is_worth_less_than_the_average():
    plans = [dict(wildcard=None, gain=0.), dict(wildcard=20, gain=5.), dict(wildcard=22, gain=3.)]
    row = dict(events=list(range(18, 28)), plans=plans, best_wildcard=20, use_wildcard=False)
    heading, text = long_plan.verdict(row)
    assert heading == 'Gem dit Wildcard' and 'GW20' in text and '+5 point' in text
    plans[1]['gain'] = 21.
    heading, text = long_plan.verdict(dict(row, use_wildcard=True))
    assert heading == 'Brug Wildcard i GW20' and '+21 point' in text and 'GW22' not in text
    assert long_plan.verdict(dict(row, best_wildcard=None))[0] == 'Plan uden Wildcard'


def test_rounds_with_two_games_or_none_are_found():
    game = lambda e, a, b: dict(event=e, team_h=a, team_a=b)
    fixtures = [game(20, 1, 2), game(20, 3, 4), game(21, 1, 2), game(22, 1, 2), game(22, 3, 4), game(22, 1, 3)]
    assert long_plan.odd_rounds(fixtures, [20, 21, 22, 23], clubs=4) == [21, 22]


def test_the_page_calculates_only_on_request_and_never_replaces_the_advice(monkeypatch, tmp_path, report):
    _, result = report
    setup(monkeypatch, tmp_path)
    save_profile(ready_profile(), tmp_path/'data/processed/my_team.json')
    calls = []
    monkeypatch.setattr(long_plan, 'ready', lambda data, now: data)
    monkeypatch.setattr(long_plan, 'forecast', lambda *a, **k: calls.append('prognose') or {})
    saved = json.loads(json.dumps(dict(result, deadlines={str(e): '2099-10-10T10:00:00Z' for e in result['events']})))
    monkeypatch.setattr(long_plan, 'make_plan', lambda *a, **k: saved)
    app = AppTest.from_file(APP)
    app.query_params['vis'] = 'langplan'
    app.run(timeout=30)
    assert not app.exception and [t.value for t in app.title] == ['Lang plan'] and not calls
    next(b for b in app.button if b.label == 'Lav planen').click().run(timeout=60)
    assert not app.exception and calls == ['prognose']
    html = ' '.join(h.proto.body for h in app.get('html'))
    assert 'aria-label="Lang plan"' in html and html.count('class="home-player') == 15
    assert not counting_reports(tmp_path) and not saved_reports(tmp_path)
    assert len(list((tmp_path/long_plan.FOLDER).glob('*/report.json'))) == 1
    app.run(timeout=30)
    assert calls == ['prognose']                       # opening the page again only reads the saved plan
    next(b for b in app.button if b.label == 'Tilbage til Mit hold').click().run(timeout=30)
    assert not app.exception and 'vis' not in app.query_params

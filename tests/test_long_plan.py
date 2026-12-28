"""The long plan: return dates, which wildcard rounds are tried, and a page that never replaces the advice."""
from collections import Counter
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
from fpl_model.ui.long_plan import chip_rows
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
    assert heading == 'Gem dit nye Wildcard' and 'GW20' in text and '+5 point' in text
    plans[1]['gain'] = 21.
    heading, text = long_plan.verdict(dict(row, use_wildcard=True))
    assert heading == 'Brug dit nye Wildcard i GW20' and '+21 point' in text and 'GW22' not in text
    profile = ready_profile()
    profile['chip_inventory']['halves']['first']['wildcard'].update(status='used', used_event=3)
    assert 'Det første brugte du i GW3.' in long_plan.verdict(dict(row, profile=profile))[1]
    later = dict(row, events=list(range(20, 30)), use_wildcard=False)
    assert long_plan.verdict(later)[0] == 'Gem dit Wildcard' and 'Du får et nyt' not in long_plan.verdict(later)[1]
    assert long_plan.verdict(dict(row, best_wildcard=None))[0] == 'Plan uden Wildcard'


def test_the_plan_continues_the_one_on_mit_hold_until_a_wildcard(report, monkeypatch):
    forecast, free = report
    first, second = forecast['events']
    # The advice is a transfer the long plan would not have chosen itself.
    chosen = set(free['plans'][0]['steps'][0]['squad'])
    owned = {p['player_id'] for p in ready_profile()['players']}
    rows = {r['player_id']: r for r in forecast['rows'][first]}
    squad = next(s for s in (sorted(owned-{out}|{new}) for out in sorted(owned) for new in sorted(set(rows)-owned)
                             if rows[out]['position'] == rows[new]['position'] and rows[new]['price'] <= rows[out]['price'])
                 if set(s) != chosen and max(Counter(rows[i]['team_id'] for i in s).values()) <= 3)
    advice = dict(created_at=ORIGIN, event=first, last_event=second, text='', chips={}, squads={str(first): squad, str(second): sorted(owned)})
    result = long_plan.make_plan(forecast, ready_profile(), advice=advice)
    base, wildcard = result['plans']
    assert [s['squad'] for s in base['steps']] == [squad, sorted(owned)]
    assert wildcard['wildcard'] == second and wildcard['steps'][0]['squad'] == squad and wildcard['steps'][1]['squad'] != sorted(owned)
    hit = dict(advice, chips={str(second): 'free_hit'}, squads={str(first): squad, str(second): sorted(owned)})
    only, = long_plan.make_plan(forecast, ready_profile(), advice=hit)['plans']       # a round has room for one chip
    assert only['steps'][1]['chip'] == 'free_hit' and only['steps'][1]['squad'] == sorted(owned)
    assert only['steps'][1]['permanent_squad_after'] == squad
    newer = dict(advice, created_at='2026-12-28T12:00:00Z')
    assert long_plan.changed(result, advice) is None and long_plan.changed(result, newer) is None
    assert long_plan.changed(result, dict(newer, squads={**advice['squads'], str(first): sorted(owned)})) == 'now'
    assert long_plan.changed(result, dict(newer, squads={**advice['squads'], str(second): squad})) == 'later'
    assert long_plan.changed(result, dict(newer, chips={str(second): 'free_hit'})) == 'later'
    # The user may refuse a player Mit hold suggests; the plan is then made without the advice, and says so only once.
    refused = long_plan.make_plan(forecast, ready_profile(), advice=advice, excluded=sorted(set(squad)-owned))
    assert refused['squads'] == {} and refused['plans'][0]['steps'][0]['squad'] != squad and long_plan.changed(refused, advice) is None
    # A plan that can no longer be afforded keeps at least the next round.
    solve = long_plan.optimize_sequence
    def dearer(*a, fixed, **k):
        if len(fixed) > 1:
            raise long_plan.NoTransferSolution('for dyrt')
        return solve(*a, fixed=fixed, **k)
    monkeypatch.setattr(long_plan, 'optimize_sequence', dearer)
    kept = long_plan.make_plan(forecast, ready_profile(), advice=advice)
    assert kept['squads'] == {str(first): squad} and kept['plans'][0]['steps'][0]['squad'] == squad and long_plan.changed(kept, advice) is None


def test_a_fixed_squad_must_be_a_full_squad_that_the_user_allows(report):
    forecast, _ = report
    first, squad = forecast['events'][0], sorted(p['player_id'] for p in ready_profile()['players'])
    solve = lambda **k: optimize_sequence(forecast['rows'], ready_profile(), first_count=None, free_count=True, **k)
    for wrong in (dict(fixed={first: squad[:14]}), dict(fixed={99: squad}), dict(fixed={first: squad}, excluded=squad[:1])):
        with pytest.raises(ValueError, match='fastlagt'):
            solve(**wrong)


def test_old_chips_follow_mit_hold_and_an_unused_free_hit_is_placed_before_it_expires():
    profile, events = ready_profile(), list(range(18, 28))
    advice = dict(last_event=21, chips={'19': 'free_hit'})
    assert long_plan.planned_chips(profile, events, advice) == {19: 'free_hit'}
    assert long_plan.planned_chips(profile, events, dict(advice, chips={})) == {}       # Mit hold looked and used none
    assert long_plan.planned_chips(profile, events) == {19: 'free_hit'}
    assert long_plan.planned_chips(profile, list(range(20, 30))) == {}
    assert long_plan.wildcard_options(profile, events, advice) == [20, 21, 22, 23, 24]
    assert long_plan.wildcard_options(profile, events) == [18, 20, 21, 22, 23, 24]
    assert long_plan.wildcard_options(profile, list(range(8, 18)), dict(last_event=11, chips={})) == [9, 10, 11, 12, 13, 14]
    profile['chip_inventory']['halves']['first']['free_hit'].update(status='used', used_event=9)
    assert long_plan.planned_chips(profile, events) == {}


def test_the_direction_keeps_names_from_most_plans_and_skips_short_stays_and_the_free_hit_team():
    step = lambda e, team, chip=None: dict(event=e, chip=chip, squad=[90] if chip else team, permanent_squad_after=team)
    plan = lambda w, *steps: dict(wildcard=w, steps=list(steps))
    plans = [plan(None, step(18, [1, 2]), step(19, [1, 2], 'free_hit'), step(20, [1, 3])),
             plan(20, step(18, [1, 2]), step(19, [1, 2], 'free_hit'), step(20, [3, 4])),
             plan(21, step(18, [1, 2]), step(19, [1, 2], 'free_hit'), step(20, [6, 2]), step(21, [1, 3]), *[step(e, [1, 3]) for e in (22, 23)], step(24, [5, 3]))]
    report = dict(events=list(range(18, 28)), plans=plans, profile=dict(players=[dict(player_id=1), dict(player_id=2)]))
    bought, sold = long_plan.direction(report)
    assert bought == [dict(player_id=3, plans=3, first=20, last=21, back=False)]
    assert sold == [dict(player_id=2, plans=3, first=20, last=21, back=False)]
    for p in plans:                                    # sold for a few rounds only
        p['steps'] += [step(25, [1, 2])]
    assert long_plan.direction(report)[1] == [dict(player_id=2, plans=3, first=20, last=21, back=True)]


def test_the_chip_overview_says_what_is_used_and_what_expires():
    profile = ready_profile()
    first = profile['chip_inventory']['halves']['first']
    for name, event in (('wildcard', 3), ('triple_captain', 7), ('bench_boost', 17)):
        first[name].update(status='used', used_event=event)
    before, after = chip_rows(profile, 18)
    assert before == ('Til og med GW19', 'Du har Free Hit tilbage. Skal bruges senest i GW19, ellers mister du det. '
                      'Du har brugt Wildcard i GW3, Triple Captain i GW7 og Bench Boost i GW17.')
    assert 'fire nye' in after[1] and [title for title, _ in chip_rows(profile, 20)] == ['Fra GW20 til GW38']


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
    assert 'Dine chips' in [s.value for s in app.subheader] and not app.warning
    # New advice on Mit hold: the page says that the plan is out of date and calculates only when asked.
    first = saved['plans'][0]['steps'][0]
    new = dict(created_at='2026-12-29T09:00:00Z', event=first['event'], last_event=first['event'], text='sælg A, køb B, anfører C',
               squads={str(first['event']): [*first['squad'][1:], 999]}, chips={})
    monkeypatch.setattr('fpl_model.ui.long_plan.weekly_advice', lambda *a: new)
    app.run(timeout=30)
    assert not app.exception and 'er ændret' in app.warning[0].value and calls == ['prognose']
    assert 'Sælg A, køb B, anfører C. Det er rådet fra Mit hold.' in ' '.join(h.proto.body for h in app.get('html'))
    next(b for b in app.button if b.label == 'Opdatér planen').click().run(timeout=60)
    assert not app.exception and calls == ['prognose', 'prognose']
    next(b for b in app.button if b.label == 'Tilbage til Mit hold').click().run(timeout=30)
    assert not app.exception and 'vis' not in app.query_params

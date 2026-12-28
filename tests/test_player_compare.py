"""Sammenlign spillere: history and forecasts side by side, read from saved files only."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app_pages import open_tool
from fpl_model import player_compare as compare
from fpl_model.ui import compare as page
from test_home import markup, saved  # noqa: F401 (saved is a fixture)

APP = str(Path(__file__).resolve().parents[1]/'app.py')


def data():
    events = [dict(id=e, deadline_time=f'2026-10-{e:02d}T10:00:00Z') for e in range(1, 9)]
    fixtures = [dict(event=e, team_h=1, team_a=2, finished=e < 6, finished_provisional=e < 7) for e in range(1, 9)]
    row = lambda pid, event, points, minutes, value=50: dict(player_id=pid, event=event, total_points=points, minutes=minutes, official_history=dict(value=value))
    players = [dict(id=1, element_type=3, now_cost=60), dict(id=2, element_type=3, now_cost=65), dict(id=3, element_type=3, now_cost=66), dict(id=4, element_type=2, now_cost=40)]
    return dict(events=events, fixtures=fixtures, players=players,
                histories=[row(1, 1, 5, 90), row(1, 2, 2, 60), row(1, 2, 9, 90), row(1, 7, 12, 90), row(2, 1, 1, 10)])


def test_history_adds_up_double_rounds_and_stops_at_the_last_finished_round():
    d = data()
    played = compare.played_events(d)
    assert played == [1, 2, 3, 4, 5, 6]  # GW6 is over, though FPL has not made it final
    history = compare.histories(d, [1, 4], played)
    assert history[1][2]['points'] == 11 and history[1][2]['minutes'] == 150 and history[1][2]['matches'] == 2
    assert 7 not in history[1] and history[4] == {}
    s = compare.summary(history[1], {7: dict(xp=4., p_start=.9), 8: dict(xp=2., p_start=.5)}, played, 60)
    assert (s['points'], s['recent'], s['minutes'], s['start'], s['expected'], s['value']) == (16, 11, 30, .9, 6., 1.)
    assert s['per_match'] == pytest.approx(16/3)
    assert set(compare.summary({}, {}, played, 60).values()) == {60, None}


def test_past_forecast_is_from_before_the_deadline_and_looks_further_back_when_a_run_is_too_short():
    reports = [dict(path='late', model='component_v4', event=4, deadline_at='2026-10-04T10:00:00Z', created_at='2026-10-04T11:00:00Z'),
               dict(path='short', model='component_v4', event=4, deadline_at='2026-10-04T10:00:00Z', created_at='2026-10-04T09:00:00Z'),
               dict(path='long', model='component_baseline_v1', event=3, deadline_at='2026-10-03T10:00:00Z', created_at='2026-10-03T09:00:00Z')]
    runs = dict(late={4: {1: dict(xp=99.)}}, short={4: {1: dict(xp=4.)}}, long={e: {1: dict(xp=float(e)*10)} for e in (3, 4, 5, 6)})
    assert compare.expected_before(reports, data(), range(1, 9), False, runs.get) == {3: {1: 30.}, 4: {1: 4.}, 5: {1: 50.}, 6: {1: 60.}}


def test_suggested_opponent_is_the_planned_swap_or_an_affordable_player_in_the_same_position():
    ahead = {7: {1: dict(xp=3.), 2: dict(xp=4.), 3: dict(xp=9.), 4: dict(xp=8.)}}
    assert compare.alternative(data(), ahead, 1) == 2  # 3 is too dear, 4 plays elsewhere
    assert compare.alternative(data(), ahead, 1, owned={2}) is None
    steps = [dict(out=[1, 4], chip='free_hit', **{'in': [2, 3]}), dict(out=[4, 1], chip=None, **{'in': [3]})]
    assert compare.planned_swap(steps, data()) == [1, 3]
    assert compare.planned_swap([dict(out=[], chip=None, **{'in': []})], data()) is None


def test_verdict_does_not_name_a_winner_when_it_is_close():
    names, stat = {1: 'A', 2: 'B', 3: 'C'}, lambda **k: {i: dict(expected=v) for i, v in zip((1, 2, 3), k.values())}
    assert 'A og B er omtrent lige gode' in page.verdict_html(names, stat(a=10., b=9.5, c=5.), [7, 8])
    assert 'C ventes at give mest' in page.verdict_html(names, stat(a=10., b=9.5, c=12.), [7, 8])
    assert '2,0 point mere end A i GW7–8' in page.verdict_html(names, stat(a=10., b=9.5, c=12.), [7, 8])
    assert 'Ingen prognose' in page.verdict_html(names, stat(a=10., b=None, c=None), [7])


def test_table_marks_only_a_difference_the_reader_can_see():
    stats = {i: dict(price=60, points=p, per_match=4., recent=9, minutes=80., start=s, expected=8., value=1.3) for i, p, s in ((1, 20, .921), (2, 30, .918))}
    html = page.table_html([(1, 'A<b>', 'ARS', None), (2, 'B', 'MUN', None)], stats, {7: {1: dict(xp=4.04), 2: dict(xp=3.96)}}, lambda i, e: ['SUN (H)'])
    assert html.count('is-best') == 1 and '<td class=is-best>30</td>' in html
    assert 'A&lt;b&gt;' in html


def test_page_opens_from_mit_hold_and_from_a_player_without_calculating(saved, monkeypatch):  # noqa: F811
    import fpl_model.ui.my_team as planner
    monkeypatch.setattr(planner, 'forecast_bundle', lambda *a, **k: pytest.fail('calculated'))
    home = AppTest.from_file(APP).run(timeout=30)
    pid = int(markup(home).split('?vis=sammenlign&amp;spiller=')[1].split('"')[0])
    next(b for b in home.button if b.label == 'Sammenlign spillere').click().run(timeout=30)
    assert not home.exception and [t.value for t in home.title] == ['Sammenlign spillere']
    app = AppTest.from_file(APP)
    app.query_params['spiller'] = str(pid)
    app = open_tool(app, 'sammenlign')
    assert not app.exception
    chosen = app.multiselect[0].value
    assert chosen[0] == pid and len(chosen) == 2 and app.multiselect[0].max_selections == 3
    assert 'class="versus versus-2"' in markup(app)
    app.multiselect[0].set_value([]).run(timeout=30)
    assert not app.exception and app.info[0].value == 'Vælg mindst én spiller.'
    app.query_params['spiller'] = 'x'
    assert not open_tool(app, 'sammenlign').exception

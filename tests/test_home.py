"""Mit hold shows the saved answer, the pitch and why, and never calculates."""
import json
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app_pages import open_tool, planner_app, show_page
from fpl_model.my_team import load_profile, save_profile
from fpl_model.ui import home
from test_my_team import profile
from test_my_team_app import setup

APP = str(Path(__file__).resolve().parents[1]/'app.py')


def markup(app):
    return ' '.join(h.proto.body for h in app.get('html'))


@pytest.fixture
def saved(monkeypatch, tmp_path):
    """A team and one suggestion calculated in the full planner, as the autopilot leaves them."""
    setup(monkeypatch, tmp_path)
    save_profile(profile(), tmp_path/'data/processed/my_team.json')
    app = planner_app(APP).run(timeout=30)
    next(b for b in app.button if b.label == 'Sammenlign transferforslag').click().run(timeout=60)
    path = next((tmp_path/'artifacts/transfers').glob('*/report.json'))
    return tmp_path, path


def test_front_page_shows_answer_pitch_and_why_without_controls(saved, monkeypatch):
    import fpl_model.ui.my_team as planner
    monkeypatch.setattr(planner, 'forecast_bundle', lambda *a, **k: pytest.fail('calculated'))
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    html = markup(app)
    assert 'home-card' in html and 'Startopstilling' in html and 'Bænk i rækkefølge' in html
    assert html.count('class="home-player') == 15
    assert [h.value for h in app.subheader] == ['Hvorfor?']
    assert html.count('<div popover id="spiller-5-') == 15
    assert all(html.count(f'popovertarget="{i}"') == 2 for i in re.findall(r'popover id="([^"]+)"', html))
    assert [b.label for b in app.button] == ['Lang plan: op til 10 runder og Wildcard', 'Sammenlign spillere', 'Skriv en transfer ind, eller få et nyt råd']
    assert not app.number_input and not app.selectbox and not app.dataframe


def test_missing_team_or_suggestion_leads_to_juster(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    app = AppTest.from_file(APP).run(timeout=30)
    assert 'Hent dit hold først' in markup(app)
    save_profile(profile(), tmp_path/'data/processed/my_team.json')
    app = AppTest.from_file(APP).run(timeout=30)
    assert 'Intet forslag til GW5 endnu' in markup(app)
    next(b for b in app.button if b.label == 'Gå til Justér').click().run(timeout=30)
    assert not app.exception
    assert [t.value for t in app.title] == ['Justér']


def test_changed_team_is_flagged(saved):
    root, _ = saved
    path = root/'data/processed/my_team.json'
    save_profile(dict(load_profile(path), bank=99), path)
    app = AppTest.from_file(APP).run(timeout=30)
    assert any('Dit hold er ændret' in w.value for w in app.warning)


def test_menu_has_three_pages_and_tools_lead_back(saved):
    app = AppTest.from_file(APP).run(timeout=30)
    assert next(w for w in app.segmented_control if w.label == 'Side').options == ['Mit hold', 'Udvikling', 'Dokumentation']
    next(b for b in app.button if b.label.startswith('Skriv en transfer')).click().run(timeout=60)
    assert not app.exception and [t.value for t in app.title] == ['Justér']
    next(b for b in app.button if b.label == 'Tilbage til Mit hold').click().run(timeout=30)
    assert not app.exception and 'home-card' in markup(app) and 'vis' not in app.query_params
    open_tool(app, 'ukendt')
    assert not app.exception and 'home-card' in markup(app)


def test_player_link_in_the_planner_opens_the_saved_forecast(saved, monkeypatch):
    import fpl_model.ui.my_team as planner
    monkeypatch.setattr(planner, 'forecast_bundle', lambda *a, **k: pytest.fail('calculated'))
    app = AppTest.from_file(APP)
    app.query_params['player_id'] = str(profile()['players'][0]['player_id'])
    app.query_params['gw'] = '6'
    app.run(timeout=60)
    assert not app.exception
    assert [t.value for t in app.title] == ['Alle indstillinger']
    assert any('Spillerprognose' in h.value for h in app.subheader)
    assert any(c.value.startswith('GW6 · ') for c in app.caption)
    next(b for b in app.button if b.label == 'Tilbage til Mit hold').click().run(timeout=30)
    assert not app.exception and 'home-card' in markup(app)
    assert 'player_id' not in app.query_params


def test_player_card_escapes_text_and_marks_the_round():
    row = dict(name='<b>', position=3, xp=4.4, p10=1., p90=9., expected_minutes=80.4, p_start=.94)
    html = home.player_html(7, 17, {17: row, 18: dict(row, xp=2.2)}, media={}, club='A&B', price=62, news='<i>Skadet',
                            games=lambda pid, e: ['LIV (H)'] if e == 17 else [])
    assert '&lt;b&gt;' in html and 'A&amp;B' in html and '&lt;i&gt;Skadet' in html and '<i>Skadet' not in html
    assert html.count('is-shown') == 1 and 'width:50%' in html and 'ingen kamp' in html
    assert '4,4 point' in html and '1 til 9' in html and '94 %' in html and '£6,2m' in html


def test_planner_looks_as_far_ahead_as_the_autopilot(saved):
    app = planner_app(APP).run(timeout=30)
    horizon = next(s for s in app.selectbox if s.label == 'Horisont (GWs)')
    assert horizon.value == int(horizon.options[-1])


def report():
    rows = [dict(player_id=1, name='Gammel', xp=1.1, expected_minutes=17.), dict(player_id=2, name='Ny', xp=4.3, expected_minutes=80.),
            dict(player_id=3, name='<b>', xp=5., expected_minutes=85.)]
    plan = dict(steps=[{'event': 17, 'in': [2], 'out': [1]}, {'event': 18, 'in': [3], 'out': [2]}],
                paired_horizon=dict(p_beat_hold=.67, gain_p10=-11., gain_p90=23.))
    return dict(players_by_event={'17': rows, '18': rows}, forecast=dict(model_version='component_v4__x')), plan


def test_why_is_short_and_uses_saved_numbers():
    data, plan = report()
    decision = dict(event=17, count=1, out=[1], **{'in': [2]}, plan_id='first_1')
    lines = home.why(data, plan, decision, chips=['Chips'])
    assert len(lines) == 3
    assert '4,3 point på 80 minutter' in lines[0] and '1,1 point på 17 minutter' in lines[0]
    assert lines[1] == 'Chips' and '67 %' in lines[2] and '−11 og +23' in lines[2] and '80 %' in lines[2]
    waiting = home.why(data, plan, dict(decision, count=0, out=[], **{'in': []}))
    assert 'bedre end at gemme den' in waiting[0] and 'i GW18' in waiting[0]


def test_chip_line_only_when_a_chip_is_about_to_expire():
    chip = lambda status: dict(status=status)
    team = dict(chip_inventory=dict(halves=dict(first=dict(bench_boost=chip('available'), free_hit=chip('available'), wildcard=chip('used')), second={})))
    assert home.chip_line(team, 17) == ['**Bench Boost og Free Hit** skal bruges senest i GW19, altså inden for 3 runder.']
    assert '1 runde.' in home.chip_line(team, 19)[0]
    assert not home.chip_line(team, 10) and not home.chip_line(team, 20) and not home.chip_line(None, 17)


def test_card_and_pitch_escape_names_and_mark_new_and_captain():
    decision = dict(event=17, count=1, out=[1], **{'in': [3]}, next_gw_gain=.46, horizon_gain=6.1, bank_after=2)
    card = home.card_html(decision, names=lambda ids: ['<b>'], captain='C', last_event=20, days_left='om 2 dage', deadline='lørdag')
    assert 'køb &lt;b&gt;' in card and '<b>' not in card
    assert '+0,5 point' in card and 'GW17–20' in card and 'tæt på lige' in card
    paid = home.card_html(dict(decision, first_hits=4), names=lambda ids: ['X'], captain='C', last_event=20, days_left='', deadline='')
    assert 'Det koster 4 point' in paid and 'koster' not in card
    keep = home.card_html(dict(decision, count=0), names=list, captain='C', last_event=17, days_left='', deadline='')
    assert 'Behold holdet' in keep and 'Gevinst' not in keep
    rows = [dict(player_id=i, name=f'P{i}', position=p, xp=2.) for i, p in enumerate((1, 2, 3, 4, 1), 1)]
    html = home.pitch_html(rows, dict(starters=[1, 2, 3, 4], bench=[5], captain=4, vice_captain=3), new=[2], media={},
                           games=lambda pid: ['LIV (H)'] if pid != 3 else [], flags={1: '75 %'}, event=17)
    assert html.count('home-new') == 1 and html.count('title="Anfører"') == 1
    assert 'ingen kamp' in html and 'LIV (H)' in html and '75 %' in html and 'Målmand' in html


def test_a_nearly_as_good_choice_is_found_and_described():
    from fpl_model.ui.decision_summary import runner_up
    def plan(plan_id, objective, out=(), into=(), chip=None, **more):
        return dict(plan_id=plan_id, objective=objective, steps=[{'event': 18, 'out': list(out), 'in': list(into), 'chip': chip}], **more)
    keep, sell = plan('first_0', 50.), plan('first_1', 49.6, [1], [2])
    saved = lambda chosen, *plans: dict(recommendation=dict(plan_id=chosen), packages=list(plans))
    # Another plan with the same move this round is not another choice, and a hypothetical plan is not an offer.
    other = runner_up(saved('first_0', keep, plan('hold', 49.9), plan('guess', 49.8, [3], [4], hypothetical=True), sell))
    assert other['out'] == [1] and other['in'] == [2] and other['behind'] == pytest.approx(.4)
    assert runner_up(saved('first_0', keep, plan('first_1', 49., [1], [2]))) is None
    assert runner_up(saved('first_0', keep)) is None
    assert runner_up(saved('a', plan('a', 50., [1], [2], 'free_hit'), plan('b', 49.9, [1], [3], 'free_hit'))) is None

    names = lambda ids: [{1: 'Gammel', 2: '<b>', 3: 'Tredje'}[i] for i in ids]
    note = lambda other, chip=None: home.close_note(other, names=names, chip=chip, event=18, last_event=21)
    assert 'At sælge Gammel og købe <b> ventes at give 0,4 point mindre over GW18–21' in note(other)
    assert 'At beholde holdet ventes at give lige så mange point' in note(dict(other, behind=.01, out=[], **{'in': []}))
    assert 'At bruge Bench Boost ventes' in note(dict(other, out=[], chip='bench_boost', **{'in': []}))
    assert 'At gemme Free Hit ventes' in note(dict(other, out=[], **{'in': []}), 'free_hit')
    assert 'og købe <b> og gemme Free Hit ventes' in note(other, 'free_hit')

    decision = dict(event=18, count=0, out=[], **{'in': []}, next_gw_gain=0., horizon_gain=6., bank_after=2)
    card = lambda **more: home.card_html(decision, names=names, captain='C', last_event=21, days_left='', deadline='', **more)
    assert 'tæt på lige' in card(other=other) and '&lt;b&gt;' in card(other=other) and '<b>' not in card(other=other)
    assert 'home-note' not in card()


def test_a_missing_last_run_is_noticed_an_hour_late():
    at = lambda text: home.utc(f'2026-12-29T{text}:00Z')
    deadline = '2026-12-29T18:00:00Z'  # the last planned run is at 13:00
    assert not home.last_run_missing('2026-12-28T12:07:00Z', deadline, at('13:59'))
    assert home.last_run_missing('2026-12-28T12:07:00Z', deadline, at('14:00'))
    assert not home.last_run_missing('2026-12-29T13:31:00Z', deadline, at('17:00'))


def test_opponents_cover_double_and_blank_rounds():
    games = [dict(event=17, team_h=1, team_a=2, kickoff_time='b'), dict(event=17, team_h=3, team_a=1, kickoff_time='a')]
    clubs = {1: 'AAA', 2: 'BBB', 3: 'CCC'}
    assert home.opponents(games, clubs, 1, 17) == ['CCC (U)', 'BBB (H)']
    assert home.opponents(games, clubs, 4, 17) == []


def test_chip_plan_leads_the_card_and_replaces_the_transfer_only_claim():
    data, plan = report()
    plan['steps'][0]['chip'] = 'bench_boost'
    decision = dict(event=17, count=1, out=[1], **{'in': [2]}, plan_id='chip_first_1', next_gw_gain=12.1, horizon_gain=20., bank_after=2)
    card = home.card_html(decision, names=lambda ids: ['X'], captain='C', last_event=20, days_left='', deadline='', chip='bench_boost')
    assert 'home-chip">Brug Bench Boost' in card and 'kun bruges én gang' in card
    lines = home.why(data, plan, decision, chips=['A'])
    assert lines[1] == 'A' and len(lines) == 3 and '80 %' not in lines[2]
    rebuilt = home.card_html(dict(decision, count=11), names=lambda ids: ['X'], captain='C', last_event=20, days_left='', deadline='', chip='free_hit')
    assert '<h1>Brug Free Hit</h1>' in rebuilt and 'Sælg' not in rebuilt


def test_odds_switch_shows_the_other_saved_forecast_and_remembers(saved):
    root, path = saved
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.toggle[0].value
    assert any('henter odds de sidste 36 timer' in c.value for c in app.caption)
    app.toggle[0].set_value(True).run(timeout=30)
    assert not app.exception and any('ingen friske odds endnu' in c.value for c in app.caption)
    report = json.loads(path.read_text())
    report['forecast']['model_version'] = 'component_v4_odds'
    for week in report['players_by_event'].values():
        for row in week:
            row['name'] = 'Odds '+row['name']
    other = path.parent.parent/(path.parent.name+'_odds')/'report.json'
    other.parent.mkdir()
    other.write_text(json.dumps(report))
    app = AppTest.from_file(APP).run(timeout=30)
    assert app.toggle[0].value and 'Odds ' in markup(app)
    assert any(c.value.startswith('Uden odds er rådet: ') for c in app.caption)
    app.toggle[0].set_value(False).run(timeout=30)
    assert 'Odds ' not in markup(app) and any(c.value.startswith('Med odds er rådet: ') for c in app.caption)


def test_a_saved_download_is_checked_once_and_a_new_one_is_seen(monkeypatch, tmp_path):
    from fpl_model import prototype_data
    import fpl_model.ui.my_team as planner
    checked = []
    monkeypatch.setattr(prototype_data, 'snapshot_paths', lambda raw: checked.append(1) or sorted((p.parent for p in raw.glob('*/COMPLETE')), reverse=True))
    monkeypatch.setattr(planner, '_load_local_choice', lambda paths, chosen, season, **k: (None, chosen.name, []))

    def download(name):
        (tmp_path/'data/raw'/name).mkdir(parents=True)
        (tmp_path/'data/raw'/name/'manifest.json').write_text('{}')

    download('a')
    with pytest.raises(ValueError):
        home.official_data(tmp_path)  # not finished yet
    (tmp_path/'data/raw/a/COMPLETE').touch()
    assert [home.official_data(tmp_path) for _ in range(3)] == ['a']*3 and len(checked) == 2
    download('b')
    (tmp_path/'data/raw/b/COMPLETE').touch()
    assert home.official_data(tmp_path) == 'b' and len(checked) == 3

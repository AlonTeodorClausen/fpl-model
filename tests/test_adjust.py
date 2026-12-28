"""Justér: a transfer is written in with two choices, and new advice lands on Mit hold."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from fpl_model.my_team import load_profile, save_profile
from fpl_model.ui import adjust
from test_home import markup
from test_my_team import profile
from test_my_team_app import setup

APP = str(Path(__file__).resolve().parents[1]/'app.py')


@pytest.fixture
def page(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    path = tmp_path/'data/processed/my_team.json'
    save_profile(profile(), path)
    app = AppTest.from_file(APP)
    app.query_params['vis'] = 'juster'
    return app.run(timeout=30), path


def pick(app, label):
    return next(w for w in (*app.selectbox, *app.multiselect, *app.button) if w.label == label)


def test_the_page_is_three_short_steps(page):
    app, _ = page
    assert not app.exception and [t.value for t in app.title] == ['Justér']
    assert [h.value for h in app.subheader] == ['Dit hold', 'Har du lavet en transfer i FPL?', 'Få et nyt råd']
    assert '£1,0m' in markup(app) and 'Målmænd' in markup(app)
    assert pick(app, 'Købt').disabled and pick(app, 'Gem transfer').disabled
    pick(app, 'Alle indstillinger').click().run(timeout=60)
    assert not app.exception and [t.value for t in app.title] == ['Alle indstillinger']


def test_a_transfer_is_saved_and_undone(page):
    app, path = page
    pick(app, 'Solgt').set_value(5).run(timeout=30)
    bought = pick(app, 'Købt')
    assert not bought.disabled
    bought.select_index(0).run(timeout=30)
    app.number_input[0].set_value(.3).run(timeout=30)
    pick(app, 'Gem transfer').click().run(timeout=30)
    assert not app.exception and not app.error
    team = load_profile(path)
    assert team['bank'] == 3 and team['transfers_made'] == 1 and team['free_transfers'] == 0
    assert 5 not in {r['player_id'] for r in team['players']}
    assert any('Skrevet ind før GW5' in m.value for m in app.markdown) and any('Beregn et nyt råd' in s.value for s in app.success)
    pick(app, 'Fortryd det, jeg har skrevet ind').click().run(timeout=30)
    assert load_profile(path) == profile()


def test_new_advice_uses_the_wishes_and_opens_mit_hold(page, monkeypatch):
    app, path = page
    asked = {}
    monkeypatch.setattr(adjust, 'newest_data', lambda root, line: adjust.official_data(root))
    monkeypatch.setattr(adjust, 'advise', lambda root, **k: asked.update(k))
    pick(app, 'Må ikke sælges').set_value([5]).run(timeout=30)
    assert app.toggle[0].value is False and not any('I testen gav det' in c.value for c in app.caption)
    app.toggle[0].set_value(True).run(timeout=30)
    assert any('I testen gav det' in c.value for c in app.caption)
    pick(app, 'Beregn nyt råd').click().run(timeout=60)
    assert not app.exception and asked['locked'] == [5] and asked['excluded'] == [] and asked['hits'] is True
    assert 'vis' not in app.query_params and 'home-card' in markup(app)


def test_the_advice_is_saved_like_the_autopilots(page, monkeypatch):
    _, path = page
    root = path.parents[2]
    monkeypatch.setattr(adjust, 'DRAWS', 100)
    import fpl_model.readiness as readiness
    monkeypatch.setattr(readiness, 'assess_deadline_readiness', lambda data, now: dict(new_forecast_status='ready', reasons=[], limited_reasons=[]))
    report, = adjust.advise(root, locked=[5], excluded=[3])
    saved = json.loads(next((root/'artifacts/transfers').glob('*/report.json')).read_text())
    assert saved['config']['allow_hits'] is False and saved['config']['max_total'] == adjust.MAX_TOTAL
    assert saved['config']['locked'] == [5] and saved['config']['excluded'] == [3]
    assert saved['forecast']['model_version'].startswith('component_v4') and saved['forecast']['draws'] == 100
    plan = next(p for p in report['packages'] if p['plan_id'] == report['recommendation']['plan_id'])
    assert all(5 in s['squad'] and 3 not in s['squad'] for s in plan['steps'])
    config = adjust.advise(root, hits=True)[0]['config']
    assert config['allow_hits'] is True and config['max_total'] == adjust.HITS_TOTAL
    monkeypatch.setattr(readiness, 'assess_deadline_readiness', lambda data, now: dict(new_forecast_status='limited', reasons=[], limited_reasons=['x']))
    with pytest.raises(ValueError, match='ikke komplette'):
        adjust.advise(root)


def test_a_team_from_an_earlier_round_must_be_fetched_first(page):
    app, path = page
    save_profile(dict(profile(), import_provenance=dict(entry_id=1, event=3)), path)
    app.run(timeout=30)
    assert not app.exception and any('Holdet er fra GW3' in m.value for m in app.markdown)
    assert not any(w.label == 'Solgt' for w in app.selectbox) and pick(app, 'Beregn nyt råd')


def test_a_missing_team_is_fetched_with_its_id(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    asked = []
    monkeypatch.setattr(adjust, 'fetch_team', lambda root, data, value: asked.append(value) or save_profile(profile(), root/'data/processed/my_team.json'))
    app = AppTest.from_file(APP)
    app.query_params['vis'] = 'juster'
    app.run(timeout=30)
    app.text_input[0].set_value('1234567').run(timeout=30)
    pick(app, 'Hent holdet').click().run(timeout=30)
    assert asked == ['1234567'] and not app.exception and 'adjust-team' in markup(app)

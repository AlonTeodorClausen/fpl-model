"""The model explanation is a read-only, understandable app destination."""
from app_pages import planner_app
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from test_my_team_app import setup


APP = str(Path(__file__).resolve().parents[1] / 'app.py')


def test_model_tab_explains_the_actual_standard_without_refetching(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    import fpl_model.prototype_data as source

    loaded = []
    original = source.load_data

    def tracked(path, **kwargs):
        loaded.append(path)
        return original(path, **kwargs)

    monkeypatch.setattr(source, 'load_data', tracked)
    app = planner_app(APP).run(timeout=30)
    assert not app.exception
    before = len(loaded)
    next(w for w in app.radio if w.label == 'Side').set_value('Model').run(timeout=30)

    assert not app.exception
    assert len(loaded) == before
    assert any('Sådan virker modellen' in h.value for h in app.title)
    text = ' '.join(x.value for x in app.markdown)
    assert 'Mit hold bruger model v3' in text
    assert any('component_baseline_v1' in c.value for c in app.caption)
    assert 'Officiel FPL API' in text
    assert 'element-summary' in text
    assert 'odds' in text.lower()
    assert any('Spilletid' in e.label for e in app.expander)
    assert any('Begrænsninger' in e.label for e in app.expander)
    assert any('posterior' in x.value.lower() for x in app.markdown)
    assert any('4 starter' in x.value.lower() and '0,636' in x.value for x in app.markdown)
    assert any('CRPS' in x.value for x in app.markdown)
    assert any('MILP' in x.value for x in app.markdown)
    assert not any(b.label == 'Sammenlign transferforslag' for b in app.button)


def test_model_tab_identifies_the_version_of_an_open_report(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    app = planner_app(APP).run(timeout=30)
    app.session_state['transfer_result'] = {
        'forecast': {'model_version': 'component_attacking_odds_v1',
                     'odds_scope': 'attack_and_defence'},
    }
    next(w for w in app.radio if w.label == 'Side').set_value('Model').run(timeout=30)

    assert not app.exception
    text = ' '.join(x.value for x in app.markdown)
    assert 'component_attacking_odds_v1' in text
    assert 'angreb og forsvar' in text.lower()
    assert 'Mit hold bruger model v3' in text


def test_guest_can_read_model_explanation_without_shared_data(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    monkeypatch.setenv('FPL_PUBLIC_GUEST_MODE', '1')
    app = planner_app(APP).run(timeout=30)
    navigation = next(w for w in app.radio if w.label == 'Side')
    assert navigation.options == ['Mit hold', 'Model']
    navigation.set_value('Model').run(timeout=30)
    assert not app.exception
    assert any('Sådan virker modellen' in h.value for h in app.title)


def test_worked_minutes_example_matches_the_baseline_equations():
    from fpl_model.models.baseline import BaselineConfig
    from fpl_model.ui.model_guide import worked_minutes_example

    example = worked_minutes_example(BaselineConfig())
    assert example['p_start_before_status'] == pytest.approx(4.45 / 7)
    assert example['p_sub_before_status'] == pytest.approx(1.10 / 7)
    assert example['p_dnp_before_status'] == pytest.approx(1.45 / 7)
    assert example['p_start_after_status'] == pytest.approx(.75 * 4.45 / 7)
    assert example['p_sub_after_status'] == pytest.approx(.75 * 1.10 / 7)
    assert example['p_dnp_after_status'] == pytest.approx(1 - .75 * 5.55 / 7)
    assert example['start_minutes'] == pytest.approx(82.4)
    assert example['sub_minutes'] == pytest.approx(21)

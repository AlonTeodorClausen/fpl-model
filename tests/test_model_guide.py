"""The model explanation is a read-only, understandable app destination."""
from app_pages import planner_app, show_page
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from fpl_model.experiment_overview import overview_rows
from fpl_model.saved_reports import ADVICE_MODEL, GAIN_KEPT, ODDS_MODEL
from fpl_model.ui import documentation
from test_my_team_app import setup


APP = str(Path(__file__).resolve().parents[1] / 'app.py')


def open_documentation():
    app = AppTest.from_file(APP)
    app.query_params['side'] = 'Dokumentation'
    return app.run(timeout=30)


def markup(app):
    return ' '.join(h.proto.body for h in app.get('html'))


def test_documentation_explains_the_model_without_loading_data(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    import fpl_model.prototype_data as source
    monkeypatch.setattr(source, 'load_data', lambda *a, **k: pytest.fail('loaded'))
    app = open_documentation()

    assert not app.exception
    assert [t.value for t in app.title] == ['Sådan virker modellen']
    assert [t.label for t in app.tabs] == ['Kort fortalt', 'Alle forsøg', 'Formler']
    html = markup(app)
    assert 'Kommer spilleren på banen?' in html and 'Den lovede gevinst er et gennemsnit' in html and '90 %' in html
    assert html.count('class="doc-status') == len(overview_rows())
    text = ' '.join(x.value for x in app.markdown)
    assert any('component_baseline_v1' in c.value for c in app.caption)
    assert 'Officiel FPL API' in text and 'element-summary' in text and 'odds' in text.lower()
    assert any('Spilletid' in e.label for e in app.expander) and any('Begrænsninger' in e.label for e in app.expander)
    assert 'posterior' in text.lower() and 'CRPS' in text and 'MILP' in text
    assert '4 starter' in text and '0,636' in text
    assert not app.button


def test_published_results_match_the_notes():
    note = (Path(APP).parent/'notes/model_v4.md').read_text()
    assert '| RMSE, alle | 1,952 | 1,947 | 1,941 | **1,937** |' in note
    assert 'simpelt gennemsnit RMSE 2,092 og den tidligere model 2,050' in note
    assert dict(documentation.FORECAST_ERROR) == {'v4 med odds': 1.937, 'Model v4': 1.941, 'Model v3': 1.952,
                                                  'Tidligere model': 2.050, 'Simpelt gennemsnit': 2.092}
    assert [(n, round(v, 1)) for n, v in documentation.error_saved()] == [('v4 med odds', 7.4), ('Model v4', 7.2), ('Model v3', 6.7), ('Tidligere model', 2.0)]
    for name, value in (('Ingen transfers', 1586), ('Simpel form', 1819), ('v3', 1854), ('v4', 1914), ('v4 med odds', 1922)):
        assert f'| {name} | {value} |' in note
    assert {v for _, v in documentation.SEASON_POINTS} == {1586, 1819, 1854, 1914, 1922}
    assert '| v4 | 1914 | 90 % |' in note and '| v4 med odds | 1922 | 94 % |' in note
    assert (GAIN_KEPT[ADVICE_MODEL], GAIN_KEPT[ODDS_MODEL]) == (.90, .94)


def test_example_numbers_come_from_the_saved_advice():
    row = dict(p_start=.93, expected_minutes=79.4, xp=5.23, p10=2., p90=10., weeks=4)
    html = documentation.steps_html(row)
    assert '93 %' in html and '79 min.' in html and '5,2 point' in html and 'typisk 2 til 10' in html
    assert 'doc-number' not in documentation.steps_html()


def test_guest_can_read_documentation_without_shared_data(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    monkeypatch.setenv('FPL_PUBLIC_GUEST_MODE', '1')
    monkeypatch.setattr(documentation, 'saved_reports', lambda *a, **k: pytest.fail('read shared advice'))
    app = planner_app(APP).run(timeout=30)
    assert next(w for w in app.segmented_control if w.label == 'Side').options == ['Mit hold', 'Dokumentation']
    show_page(app, 'Dokumentation')
    assert not app.exception
    assert [t.value for t in app.title] == ['Sådan virker modellen']
    assert 'Det sker af sig selv' not in [h.value for h in app.header]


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

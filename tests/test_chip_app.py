from app_pages import open_tool, planner_app
from pathlib import Path
from streamlit.testing.v1 import AppTest
from test_my_team_app import setup
from test_chips import ready_profile
from fpl_model.my_team import save_profile,load_profile

ROOT=Path(__file__).resolve().parents[1]


def test_standard_main_and_chip_workflow(monkeypatch,tmp_path):
    setup(monkeypatch,tmp_path)
    import requests
    monkeypatch.setattr(requests.sessions.Session,'request',lambda *a,**k: (_ for _ in ()).throw(AssertionError('network')))
    save_profile(ready_profile(),tmp_path/'data/processed/my_team.json')
    app=planner_app(str(ROOT/'app.py')).run(timeout=30)
    assert not app.exception
    assert not any(w.label=='Prognosemodel' for w in app.selectbox)
    assert any('Model v4' in w.value for w in app.caption)
    widget=next(w for w in app.selectbox if w.label=='Chip · GW5')
    widget.set_value('triple_captain').run()
    next(b for b in app.button if b.label=='Sammenlign transferforslag').click().run(timeout=60)
    assert not app.exception
    assert app.session_state['transfer_result']['config']['chip_plan']=={5:'triple_captain'}
    assert app.session_state['transfer_result']['forecast']['model_version'].split('__')[0]=='component_v4'
    assert any('Triple Captain' in d.value.to_string() for d in app.dataframe)
    assert 'chip_advice' not in app.session_state['transfer_result']
    next(b for b in app.button if b.label=='Gem hold').click().run()
    assert load_profile(tmp_path/'data/processed/my_team.json')['chip_inventory']['halves']['first']['wildcard']['status']=='available'


def test_analysis_still_has_model_choices(monkeypatch,tmp_path):
    setup(monkeypatch,tmp_path);save_profile(ready_profile(),tmp_path/'data/processed/my_team.json')
    app=planner_app(str(ROOT/'app.py')).run(timeout=30)
    open_tool(app, 'analyse')
    next(w for w in app.radio if w.label=='Analysevisning').set_value('Transferlaboratorium').run(timeout=30)
    assert not app.exception
    assert next(w for w in app.selectbox if w.label=='Prognosemodel').options==['Model v4 · bruges på Mit hold','Model v4 med odds','Model v6 · på prøve','Model v6 med odds · på prøve','Model v5 · på prøve','Model v5 med odds · på prøve','Model v3','Model v3 med odds','Tidligere model','Odds til angreb og forsvar · William Hill']


def test_unsaved_chip_choice_provenance_is_stable_across_reruns(monkeypatch,tmp_path):
    setup(monkeypatch,tmp_path)
    from test_my_team import profile
    save_profile(profile(),tmp_path/'data/processed/my_team.json')
    app=planner_app(str(ROOT/'app.py')).run(timeout=30)
    next(w for w in app.selectbox if w.label=='Triple Captain · Første sæt · GW1–19').set_value('available').run()
    next(w for w in app.selectbox if w.label=='Chip · GW5').set_value('triple_captain').run()
    next(b for b in app.button if b.label=='Sammenlign transferforslag').click().run(timeout=60)
    assert not app.exception
    app.run(timeout=30)
    assert not any('Viser en gemt beregning' in w.value for w in app.warning)


def test_recommended_plan_is_initially_displayed_and_report_labels_are_clear(monkeypatch,tmp_path):
    setup(monkeypatch,tmp_path);save_profile(ready_profile(),tmp_path/'data/processed/my_team.json')
    app=planner_app(str(ROOT/'app.py')).run(timeout=30)
    next(w for w in app.selectbox if w.label=='Chip · GW5').set_value('triple_captain').run()
    next(b for b in app.button if b.label=='Sammenlign transferforslag').click().run(timeout=60)
    r=app.session_state['transfer_result'];selected=next(w for w in app.selectbox if w.label=='Vis strategi').value
    assert r['packages'][selected]['plan_id']==r['recommendation']['plan_id']
    assert not any('bench_contribution_kind' in d.value.columns for d in app.dataframe)


def test_lab_editor_uses_its_own_widget_keys(monkeypatch,tmp_path):
    # Shared keys with Mit hold let the browser send empty values after a page switch.
    setup(monkeypatch,tmp_path);save_profile(ready_profile(),tmp_path/'data/processed/my_team.json')
    app=planner_app(str(ROOT/'app.py')).run(timeout=30)
    saved=ready_profile()
    assert app.session_state['owned_free']==saved['free_transfers']
    open_tool(app, 'analyse')
    next(w for w in app.radio if w.label=='Analysevisning').set_value('Transferlaboratorium').run(timeout=30)
    assert not app.exception
    assert app.session_state['lab_owned_free']==saved['free_transfers']
    assert app.session_state['lab_owned_id_0'] in {p['player_id'] for p in saved['players']}


def test_saved_chip_plan_is_preselected_for_the_same_team_only(monkeypatch,tmp_path):
    import json
    setup(monkeypatch,tmp_path)
    path=tmp_path/'data/processed/my_team.json'
    save_profile(ready_profile(),path)
    app=planner_app(str(ROOT/'app.py')).run(timeout=30)
    next(b for b in app.button if b.label=='Sammenlign transferforslag').click().run(timeout=60)
    saved=next((tmp_path/'artifacts/transfers').glob('*/report.json'))
    report=json.loads(saved.read_text())
    report['chip_advice']=dict(last_event=19,chosen=dict(chips={'5':'triple_captain'}),chips={})
    saved.write_text(json.dumps(report))
    choice=lambda app:next(w.value for w in app.selectbox if w.label=='Chip · GW5')
    app=planner_app(str(ROOT/'app.py')).run(timeout=30)
    assert not app.exception and choice(app)=='triple_captain'
    next(b for b in app.button if b.label=='Sammenlign transferforslag').click().run(timeout=60)
    assert app.session_state['transfer_result']['chip_advice']==report['chip_advice']
    save_profile(dict(ready_profile(),bank=77),path)
    app=planner_app(str(ROOT/'app.py')).run(timeout=30)
    assert not app.exception and choice(app) is None

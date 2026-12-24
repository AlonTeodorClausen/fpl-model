"""Streamlit smoke test uses synthetic offline data, not local user snapshots."""
from app_pages import open_tool, planner_app
from pathlib import Path
from streamlit.testing.v1 import AppTest
from test_prototype import data


def open_analysis():
    app = planner_app(str(Path(__file__).resolve().parents[1]/'app.py')).run(timeout=30)
    open_tool(app, 'analyse')
    return app


def test_app_runs_forecasts_optimization_and_evaluation(monkeypatch,tmp_path):
    import fpl_model.prototype_data as source
    import fpl_model.prototype as service
    d=data();d['teams']=[dict(id=i,short_name=f'T{i}') for i in range(1,11)]
    d['quarantine']=[]
    monkeypatch.setattr(source,'snapshot_paths',lambda root:[tmp_path])
    monkeypatch.setattr(source,'load_data',lambda path:d)
    monkeypatch.setattr(service,'save_run',lambda report,output=None:tmp_path/'saved')
    app=open_analysis()
    assert not app.exception
    next(b for b in app.button if b.label=='Kør prognose, simulation og optimering').click().run(timeout=60)
    assert not app.exception
    assert len(app.metric)==4 and len(app.dataframe)>=2
    next(w for w in app.number_input if w.label=='Budget (£m, ny trup)').set_value(90.).run(timeout=30)
    assert any('Indstillingerne er ændret' in w.value for w in app.warning)


def test_app_shows_coverage_and_grouped_evaluation_without_fetching(monkeypatch,tmp_path):
    from test_history_coverage_evaluation import history_data
    import fpl_model.prototype_data as source
    import fpl_model.prototype as service
    d=history_data();d['teams']=[dict(id=i,short_name=f'T{i}') for i in range(1,11)]
    d['coverage']=dict(attempted_players=3,successful_responses=2,empty_history_players=[9],
        failed_players=[10],missing_response_players=[10],quarantined_rows=0,
        accepted_rows=8,explicit_zero_minute_rows=4,players=[])
    monkeypatch.setattr(source,'snapshot_paths',lambda root:[tmp_path])
    monkeypatch.setattr(source,'load_data',lambda path:d)
    # Artifact writing is separately integration-tested; no writes into user data.
    assert hasattr(service,'save_run')
    monkeypatch.setattr(service,'save_run',lambda report,output=None:tmp_path/'saved')
    app=open_analysis()
    assert not app.exception
    assert any('Dækning' in e.value for e in app.markdown)
    next(b for b in app.button if b.label=='Kør prognose, simulation og optimering').click().run(timeout=60)
    assert not app.exception
    assert any('Pr. position' in e.value for e in app.markdown)
    assert any('Pr. gameweek' in e.value for e in app.markdown)
    assert any('Brier' in e.value for e in app.markdown)
    assert any('Spillerforklaring' in e.value for e in app.markdown)
    assert any('Minutdiagnostik' in e.value for e in app.markdown)
    assert any('regelmæssig' in e.value.lower() for e in app.markdown)
    assert any('dobbelt' in e.value for e in app.markdown)
    player_picker=next(w for w in app.selectbox if w.label=='Pointfordeling for spiller')
    player_picker.set_value(5).run(timeout=30)
    assert not app.exception
    assert app.session_state['result'][1].explanations[5]['history']['dnp_frequency']==1



def test_analysis_page_shows_one_experiment_overview(monkeypatch,tmp_path):
    import fpl_model.prototype_data as source
    from test_minutes_experiment import anchor
    d,_=anchor();d['teams']=[dict(id=i,short_name=f'T{i}') for i in range(1,11)]
    monkeypatch.setattr(source,'snapshot_paths',lambda root:[tmp_path])
    monkeypatch.setattr(source,'load_data',lambda path:d)
    app=open_analysis()
    assert not app.exception
    table=next(t.value for t in app.table if t.value.index.name=='Forsøg')
    assert set(table.Status)=={'Bruges','Sammenligning','Tilvalg','Afprøves','Pensioneret'}
    assert not any(e.label.startswith('Tre frekvenspriorer') for e in app.expander)

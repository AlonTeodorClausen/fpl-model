"""Udvikling: final rounds only, the protocol's choice of forecast, and an honest empty page."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from fpl_model.season_progress import duel, latest_history, model_record, past_seasons, scored_reviews, season_rows
from fpl_model.ui import progress
from test_home import markup
from test_my_team_app import setup

APP = str(Path(__file__).resolve().parents[1]/'app.py')
OLD, PREVIOUS, NEW = 'component_baseline_v1', 'component_v3', 'component_v4'


def week(event, points, cost=0, total=0, rank=2_000_000, top='18'):
    return dict(event=event, points=points, event_transfers_cost=cost, event_transfers=1, total_points=total, overall_rank=rank,
                overall_rank_percentage=top, points_on_bench=3, value=1010)


def season(root, name='2026-12-23_1', complete=True):
    folder = root/'data/raw'/name
    team = folder/'raw/fpl_team/7'
    team.mkdir(parents=True)
    history = dict(current=[week(2, 50, total=130, rank=1_500_000), week(1, 84, cost=4, total=80), week(3, 10, total=140)],
                   chips=[dict(name='3xc', event=2)],
                   past=[dict(season_name='2024/25', total_points=2042, rank=5, rank_percentage='44'),
                         dict(season_name='2025/26', total_points=2049, rank=3, rank_percentage='24')])
    events = [dict(id=i, finished=i < 3, data_checked=i < 3, average_entry_score=60) for i in (1, 2, 3)]
    (team/'history.json').write_text(json.dumps(history))
    (team/'bootstrap.json').write_text(json.dumps(dict(events=events)))
    if complete:
        (folder/'COMPLETE').write_text('')
    return folder


def review(root, name, event, model, made, *, mae=1.1, crps=.7, suggested=60., hold=50., deadline='2026-12-26T11:00:00Z'):
    path = root/'artifacts/forecast_reviews'/name/'report.json'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(
        model_version=model, forecast_origin_at=made, deadline_at=deadline,
        events={str(event): dict(model=dict(n=5, points=dict(mae=mae, crps=crps)), reference=dict(points=dict(mae=1.2)))},
        team_comparison=dict(per_gw=[dict(event=event, suggested_net_points=suggested, hold_net_points=hold, predicted_gain=2.)]))))


def test_season_uses_final_rounds_after_hits_from_the_newest_complete_import(tmp_path):
    folder = season(tmp_path)
    season(tmp_path, '2026-12-24_1', complete=False)
    saved = latest_history(tmp_path/'data/raw')
    assert saved['folder'] == folder and latest_history(tmp_path/'data/raw', 8) is None
    rows = season_rows(saved['history'], saved['bootstrap'])
    assert [(r['event'], r['points'], r['difference']) for r in rows] == [(1, 80, 20), (2, 50, -10)]
    assert rows[1]['chip'] == 'triple_captain' and rows[1]['percentile'] == 18.
    assert [s['ahead'] for s in past_seasons(saved['history'])] == [56., 76.]


def test_record_counts_the_last_forecast_before_the_deadline_for_each_model(tmp_path):
    review(tmp_path, 'a', 17, OLD, '2026-12-24T09:00:00Z', mae=1.3)
    review(tmp_path, 'b', 17, OLD+'__x', '2026-12-26T09:00:00Z', mae=1.2, suggested=40.)
    review(tmp_path, 'c', 17, OLD, '2026-12-26T12:00:00Z', mae=.1)  # after the deadline
    review(tmp_path, 'd', 17, 'component_minutes_v2', '2026-12-26T10:00:00Z', mae=.1)  # never gave the advice
    best = scored_reviews(tmp_path)
    assert list(best) == [(17, OLD)] and best[17, OLD]['error'] == 1.2 and best[17, OLD]['gain'] == -10
    assert duel(best)[0] == dict(event=17, new=None, old=None)
    review(tmp_path, 'e', 17, NEW, '2026-12-26T09:00:00Z', crps=.6)
    review(tmp_path, 'f', 17, PREVIOUS, '2026-12-26T09:00:00Z', crps=.65)
    best = scored_reviews(tmp_path)
    assert [r['model'] for r in model_record(best)] == [NEW]
    assert duel(best)[0] == dict(event=17, new=.6, old=.65)
    assert duel(best, model=PREVIOUS, against=OLD)[0] == dict(event=17, new=.65, old=.7)
    html = progress.duel_html(duel(best), 'Model v4', 'Model v3')
    assert html.count('Model v4 bedst') == 1 and html.count('Ikke afgjort') == 3 and '0,600 mod 0,650' in html


def test_the_model_on_trial_is_scored_but_never_counted_as_the_advice(tmp_path):
    for name, model, crps in (('a', NEW, .6), ('b', 'component_v5', .5)):
        review(tmp_path, name, 18, model, '2026-12-26T09:00:00Z', crps=crps)
    review(tmp_path, 'c', 19, 'component_v5', '2026-12-26T09:00:00Z')
    best = scored_reviews(tmp_path)
    assert [r['model'] for r in model_record(best)] == [NEW]
    assert duel(best, (18, 19), model='component_v5', against=NEW) == [dict(event=18, new=.5, old=.6), dict(event=19, new=None, old=None)]


def test_error_chart_leaves_rounds_without_a_forecast_open():
    row = dict(model=OLD, error=1.1, simple_error=1.2)
    data = progress.error_chart([dict(row, event=6), dict(row, event=8)]).to_dict()
    values = next(iter(data['datasets'].values()))
    assert [v['value'] for v in values if v['event'] == 7] == [None, None]


def test_signed_numbers_have_no_plus_or_minus_zero():
    assert [progress.signed(v) for v in (13, -26, 0, -.2)] == ['+13', '−26', '0', '0']


def open_progress():
    app = AppTest.from_file(APP)
    app.query_params['side'] = 'Udvikling'
    return app.run(timeout=30)


def test_page_shows_season_and_record(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    season(tmp_path)
    review(tmp_path, 'a', 6, OLD, '2026-10-09T09:00:00Z', suggested=64., hold=90., deadline='2026-10-10T10:00:00Z')
    app = open_progress()
    assert not app.exception
    assert 'Top 18 % efter 2 runder' in markup(app) and '+10 point' in markup(app) and 'din bedste sæson' in markup(app)
    assert [s.value for s in app.subheader] == ['Placering', 'Point mod gennemsnittet', 'Sæson for sæson', 'Prognosens fejl pr. spiller',
                                               'Hvad rådene gav', 'Model v4 mod v3, GW17–20', 'Model v5 mod v4, GW18–21', 'Model v6 mod v5, GW19–22']
    assert any(c.value.startswith('−26 point i GW6') for c in app.caption)
    assert len(app.dataframe[0].value) == 2


def test_page_without_data_says_so(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    app = open_progress()
    assert not app.exception
    assert 'Ingen runder endnu' in markup(app) and markup(app).count('Ikke afgjort') == 12
    assert not app.dataframe

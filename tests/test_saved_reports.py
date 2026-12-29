"""Mit hold lists only standard-model runs; the lab sees every model."""
import json

from fpl_model.saved_reports import model_label, report_summary, saved_reports


def write(root, name, model, created):
    path = root/'artifacts/transfers'/name/'report.json'
    path.parent.mkdir(parents=True)
    forecast = dict(deadlines={'11': '2026-11-21T11:00:00Z'})
    if model:
        forecast['model_version'] = model
    path.write_text(json.dumps(dict(created_at=created, forecast=forecast,
                                    players_by_event={'11': []})))
    return path


def test_model_filter_hides_experiments_and_keeps_unnamed_reports(tmp_path):
    write(tmp_path, '20261115T172725Z_a', 'component_baseline_v1__short_doubt_scenario_v1', '2026-11-15T17:27:25Z')
    write(tmp_path, '20261115T180833Z_b', 'component_minutes_v2', '2026-11-15T18:08:33Z')
    write(tmp_path, '20261023T133449Z_c', None, '2026-10-23T13:34:49Z')
    every = saved_reports(tmp_path)
    assert [r['model'] for r in every] == ['component_minutes_v2', 'component_baseline_v1', 'component_baseline_v1']
    standard = saved_reports(tmp_path, models=('component_baseline_v1',))
    assert [r['path'].parent.name for r in standard] == ['20261115T172725Z_a', '20261023T133449Z_c']
    assert standard[0]['event'] == 11 and standard[0]['deadline_at'] == '2026-11-21T11:00:00Z'
    assert model_label('component_minutes_v2') == 'Minutmodel v2 (første udgave)'


def test_unreadable_report_is_skipped(tmp_path):
    path = tmp_path/'artifacts/transfers/x/report.json'
    path.parent.mkdir(parents=True)
    path.write_text('{not json')
    assert report_summary(path) is None
    assert saved_reports(tmp_path) == []


def test_week_checklist_counts_last_run_before_deadline_per_model():
    from pathlib import Path
    from fpl_model.saved_reports import week_checklist
    row = lambda model, event, created: dict(path=Path('x'), model=model, event=event,
                                             deadline_at=None, created_at=created)
    deadline = '2026-12-26T11:00:00Z'
    reports = [row('component_v4', 17, '2026-12-25T10:00:00Z'), row('component_v3', 17, '2026-12-25T10:00:00Z'),
               row('component_baseline_v1', 17, '2026-12-27T10:00:00Z'),  # after deadline: does not count
               row('component_baseline_v1', 11, '2026-11-20T10:00:00Z')]
    steps = week_checklist(event=17, deadline_at=deadline, last_finished_event=16, data_ready=True,
                           data_at='i dag', team_ready=True, team_detail='Bank £2,9m',
                           reports=reports, reviewed={10})
    states = {s['title']: s['state'] for s in steps}
    assert states == {'Hent nye data': 'done', 'Opdatér dit hold': 'done',
                      'Få ugens forslag': 'done',
                      'Gem sammenligning': 'todo', 'Efterkontrol af GW16': 'skip'}
    gw11 = week_checklist(event=11, deadline_at='2026-11-21T11:00:00Z', last_finished_event=10,
                          data_ready=False, data_at='', team_ready=False, team_detail='',
                          reports=reports, reviewed={10})
    states = {s['title']: s['state'] for s in gw11}
    assert 'Gem sammenligning' not in states
    assert states['Efterkontrol af GW10'] == 'done' and states['Hent nye data'] == 'todo'


def test_comparison_step_needs_every_model_the_round_compares():
    from fpl_model.saved_reports import week_checklist
    def step(event, *models):
        rows = [dict(path=None, model=m, event=event, deadline_at=None, created_at='2026-12-28T10:00:00Z') for m in models]
        steps = week_checklist(event=event, deadline_at='2026-12-29T18:00:00Z', last_finished_event=None, data_ready=True, data_at='',
                               team_ready=True, team_detail='', reports=rows, reviewed=set())
        return next((s['state'] for s in steps if s['title'] == 'Gem sammenligning'), None)
    old = 'component_v4', 'component_v3', 'component_baseline_v1'
    assert step(18, *old) == 'todo' and step(18, *old, 'component_v5') == 'done'
    assert step(17, *old) == 'done' and step(21, *old, 'component_v5') == 'todo' and step(23, *old) is None
    assert step(21, 'component_v4', 'component_v5', 'component_v6') == 'done' == step(22, 'component_v4', 'component_v5', 'component_v6')


def test_checklist_html_marks_states_for_screen_readers():
    from fpl_model.ui.presentation import week_checklist_html
    html = week_checklist_html([dict(title='<Hent>', state='done', detail='i dag'),
                                dict(title='Gem', state='todo', detail='mangler'),
                                dict(title='v2', state='skip', detail='ikke nu')],
                               deadline_text='GW12 · deadline')
    assert '1 af 2 klar' in html and '&lt;Hent&gt;' in html
    assert ' · klar' in html and ' · mangler' in html and ' · ikke nødvendig' in html


def test_review_step_needs_a_forecast_saved_before_that_deadline():
    from fpl_model.saved_reports import week_checklist
    row = dict(path=None, model='component_baseline_v1', event=16, deadline_at='2026-12-19T11:00:00Z',
               created_at='2026-12-19T10:00:00Z')
    step = lambda reports: week_checklist(event=17, deadline_at='2026-12-26T11:00:00Z', last_finished_event=16,
        data_ready=True, data_at='', team_ready=True, team_detail='', reports=reports, reviewed=set())[-1]['state']
    assert step([row]) == 'todo'
    assert step([dict(row, created_at='2026-12-19T12:00:00Z')]) == 'skip'


def test_same_team_requires_equal_squad_and_economy():
    from fpl_model.saved_reports import same_team
    team = dict(players=[dict(player_id=2, selling_price=50), dict(player_id=1, selling_price=40)],
                bank=3, free_transfers=1, transfers_made=0)
    assert same_team(dict(profile=team), dict(team, players=team['players'][::-1]))
    assert not same_team(dict(profile=team), dict(team, bank=4))
    assert not same_team(dict(profile=team), None)

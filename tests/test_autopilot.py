"""The unattended routine: when it runs, what it saves and what it says."""
from datetime import datetime, timedelta, timezone
import json

import pytest

from fpl_model import autopilot
from fpl_model.autopilot import briefing, current_team, due, single_run

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
iso = lambda **delta: (NOW+timedelta(**delta)).isoformat()


def test_due_only_near_deadline_after_deadline_or_while_waiting_for_results():
    state = lambda deadline, last, waiting=False: dict(
        deadlines={'17': iso(hours=deadline)}, finished_at=iso(hours=-last), awaiting_results=waiting)
    assert due({}, NOW) == 'første kørsel'
    assert due(state(72, 5), NOW) is None
    assert due(state(30, 7), NOW) == 'deadline nærmer sig'      # the 36-hour mark passed 6 hours ago
    assert due(state(30, 5), NOW) is None                       # and has had its run
    assert due(state(17, 5), NOW) == due(state(4, 5), NOW) == 'deadline nærmer sig'
    assert due(state(10, 5), NOW) is None and due(state(2, 1), NOW) is None
    starts = [h for h in range(40, 0, -1) if due(state(h, 0), NOW+timedelta(minutes=1)) is None]
    assert len(starts) == 40                                    # hourly starts never repeat a run
    assert due(dict(state(30, 3), status='problem'), NOW) == 'sidste forsøg gav intet råd'
    assert due(dict(state(30, 1), status='problem'), NOW) is None
    assert due(state(72, 21, True), NOW) == 'afventer resultater'
    assert due(state(72, 5, True), NOW) is None
    passed = dict(state(72, 5), deadlines={'16': iso(hours=-1), '17': iso(hours=72)})
    assert due(passed, NOW) == 'en deadline er passeret siden sidst'


def test_v4_gives_the_advice_and_every_other_model_is_always_saved_too():
    from fpl_model.saved_reports import (ADVICE_MODEL, CANDIDATE_MODEL, CANDIDATE_ODDS_MODEL, NEWEST_MODEL, NEWEST_ODDS_MODEL, ODDS_MODEL,
                                         PREVIOUS_MODEL, PREVIOUS_ODDS_MODEL)
    from fpl_model.ui.forecast_controls import standard_forecast_settings
    (first, settings), (second, previous), (third, reference), (fourth, candidate), (fifth, newest) = autopilot.MODELS
    assert first == ADVICE_MODEL == settings().version == 'component_v4'
    assert second == PREVIOUS_MODEL == previous().version == 'component_v3'
    assert third == 'component_baseline_v1' and reference() is None
    assert fourth == CANDIDATE_MODEL == candidate().version == 'component_v5'
    assert fifth == NEWEST_MODEL == newest().version == 'component_v6'
    assert {m: s().version for m, s in autopilot.WITH_ODDS} == {ODDS_MODEL: ADVICE_MODEL, PREVIOUS_ODDS_MODEL: PREVIOUS_MODEL,
                                                               CANDIDATE_ODDS_MODEL: CANDIDATE_MODEL, NEWEST_ODDS_MODEL: NEWEST_MODEL}
    assert standard_forecast_settings()['evolution'] == settings()


def test_the_model_on_trial_is_one_line_in_the_briefing_and_never_the_advice():
    base = state()
    trial = [dict(base['forecasts'][0], model=m) for m in ('component_v5', 'component_v5_odds', 'component_v6', 'component_v6_odds')]
    text = autopilot.briefing(dict(base, forecasts=[*base['forecasts'], *trial]))
    assert 'Model v5 (på prøve) er enig' in text and 'v5 med odds' not in text and 'v6' not in text
    from fpl_model.saved_reports import advice_row
    row = dict(model='component_v5', event=17, created_at='2026-12-25T09:10:00Z')
    assert advice_row([row], 17, '2026-12-26T11:00:00Z', False) is None


def test_overlapping_runs_are_refused_and_an_old_lock_is_replaced(tmp_path):
    now = datetime.now(timezone.utc)
    with single_run(tmp_path, now):
        with pytest.raises(RuntimeError):
            with single_run(tmp_path, now):
                pass
        with single_run(tmp_path, now+timedelta(hours=3)):
            pass
    assert not (tmp_path/'artifacts/autopilot/lock').exists()


def test_idle_run_makes_no_request(tmp_path, monkeypatch):
    path = tmp_path/'artifacts/autopilot/state.json'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(deadlines={'17': iso(hours=72)}, finished_at=iso(hours=-1))))
    monkeypatch.setattr(autopilot, 'refresh_official_data', lambda *a, **k: pytest.fail('network'))
    assert autopilot.run(tmp_path, entry_id=1, now=NOW)['status'] == 'idle'


def test_team_is_rebuilt_when_old_kept_when_confirmed_and_refused_when_unclear(tmp_path, monkeypatch):
    from fpl_model.my_team import load_profile, save_profile
    from test_my_team import profile
    from test_prototype import players
    data = dict(players=players(), season='2026-2027')
    path = tmp_path/'data/processed/my_team.json'
    old = dict(profile(), import_provenance=dict(event=10))
    save_profile(old, path)
    fresh = dict(profile(), bank=3, price_estimate_ids=[], import_provenance=dict(event=16))
    imported = dict(event=16, economy=dict(bank=3))
    monkeypatch.setattr(autopilot, 'capture_team', lambda *a, **k: imported)
    monkeypatch.setattr(autopilot, 'make_draft', lambda *a: fresh)
    team, source = current_team(tmp_path, data, 1, NOW)
    assert team['bank'] == 3 and source.startswith('beregnet')
    assert load_profile(path.with_name('my_team.previous.json')) == old
    confirmed = dict(fresh, transfers_made=1)
    save_profile(confirmed, path)
    assert current_team(tmp_path, data, 1, NOW) == (confirmed, 'gemt hold')
    save_profile(old, path)
    imported.update(economy=None, economy_error='Banken passer ikke')
    with pytest.raises(ValueError, match='Banken passer ikke'):
        current_team(tmp_path, data, 1, NOW)
    assert load_profile(path) == old


def state(**changes):
    plan = dict(event=17, model='component_v4', sell=['A'], buy=['B'], gain_next=1.24, p_beat=.56,
                gain_p10=-5.0, gain_p90=7.0, gain_horizon=3.1, horizon=[17, 18, 19, 20], bank_after=4,
                free_transfers_left=0, captain='C', vice_captain='D', starters=[], bench=['E'], expected_points=60)
    return dict(dict(problem=None, forecasts=[plan, dict(plan, model='component_baseline_v1', sell=[], buy=[])],
                     deadlines={'17': '2026-12-26T11:00:00Z'}, next_event=17, reviews=[],
                     team=dict(source='gemt hold', bank=24, free_transfers=1, transfers_made=0,
                               doubts=[dict(name='A', news='Knæ', chance=50)],
                               chips=dict(last_event=19, names=['Bench Boost']))), **changes)


def test_briefing_leads_with_the_decision_and_warns_about_expiring_chips():
    text = briefing(state())
    assert text.startswith('# GW17: Sælg A · køb B')
    assert '+1,2 point' in text and '56 %' in text and '−5 til +7' in text
    assert 'Tidligere model (sammenligning) beholder holdet, anfører C' in text
    assert 'cirka 80 % af den lovede gevinst' in text
    assert 'senest i GW19 (3 runder tilbage)' in text and 'A (Knæ)' in text
    assert 'udløber' not in briefing(state(next_event=10))


def test_briefing_says_plainly_when_there_is_no_forecast():
    text = briefing(state(problem='Data er ikke komplette', forecasts=[]))
    assert text.startswith('# FPL: ingen ny anbefaling') and 'Data er ikke komplette' in text


def test_briefing_reports_the_advice_that_was_given_in_each_round():
    row = lambda event, model, points: dict(event=event, model=model, suggested=points, hold=50., predicted_gain=2.)
    text = briefing(state(reviews=[row(16, 'component_baseline_v1', 48.), row(17, 'component_baseline_v1', 40.),
                                   row(17, 'component_v3', 57.), row(18, 'component_v3', 41.), row(18, 'component_v4', 58.)]))
    assert 'GW16 bagefter:** forslaget gav 48' in text and 'GW17 bagefter:** forslaget gav 57' in text
    assert 'GW18 bagefter:** forslaget gav 58' in text and 'gav 40' not in text and 'gav 41' not in text


def test_briefing_names_the_chip_to_use_now_and_drops_the_transfer_only_claim():
    base = state()
    chips = dict(last_event=19, chosen=dict(chips={'17': 'bench_boost'}),
                 chips=dict(bench_boost=dict(event=17, gain=12.2, rounds={'17': 0., '18': -1.7})))
    main = dict(base['forecasts'][0], chip='bench_boost', chip_advice=chips)
    text = briefing(dict(base, forecasts=[main]))
    assert text.startswith('# GW17: Sælg A · køb B · brug Bench Boost')
    assert 'Brug Bench Boost i GW17' in text and 'af den lovede gevinst' not in text and 'udløber:' not in text
    rebuilt = briefing(dict(base, forecasts=[dict(main, sell=[], buy=[], chip='free_hit')]))
    assert rebuilt.startswith('# GW17: brug Free Hit')


def test_a_search_that_ran_out_of_time_is_said_in_the_briefing():
    def report(status='optimal', reason='Dette antal transfers nu kræver pointfradrag.'):
        step = dict(event=17, **{'out': [1], 'in': [2]}, bank_after=5, remaining=0)
        plan = dict(plan_id='p', steps=[step], per_gw=[dict(gain_mean=1, p_beat_hold=.6, gain_p10=-1, gain_p90=3, mean=50)],
                    lineups={17: dict(captain=1, vice_captain=2, starters=[1], bench=[2])}, total_gain=2, solver=dict(status=status))
        return dict(packages=[plan], recommendation=dict(plan_id='p'), forecast=dict(model_version='component_v4__x'),
                    players_by_event={17: [dict(player_id=1, name='A'), dict(player_id=2, name='B')]},
                    unavailable_packages=[dict(reason=reason)])
    assert autopilot.advice(report())['searched'] is True
    assert autopilot.advice(report('feasible_time_limit'))['searched'] is False
    late = autopilot.advice(report(reason='Ingen plan fundet inden solverens tidsgrænse.'))
    assert late['searched'] is False
    whole = lambda forecast: briefing(dict(state(), forecasts=[forecast]))
    assert 'nåede ikke alle planer' in whole(late) and 'nåede ikke' not in whole(autopilot.advice(report()))


def test_a_round_costs_three_runs_however_often_the_clock_starts():
    deadline, last, runs = NOW+timedelta(hours=60), NOW-timedelta(hours=1), []
    for step in range(60*2):
        now = NOW+timedelta(minutes=30*step+7)
        value = dict(deadlines={'17': deadline.isoformat(), '18': (deadline+timedelta(days=7)).isoformat()}, finished_at=last.isoformat())
        if due(value, now):
            runs.append((deadline-now).total_seconds()/3600)
            last = now
    assert len(runs) == 3 and all(mark-1 < left <= mark for left, mark in zip(runs, (36, 18, 5)))


def test_matches_that_are_over_count_before_fpl_confirms_them_but_not_a_match_being_played():
    from fpl_model.readiness import assess_deadline_readiness
    fixture = lambda i, **k: dict(dict(id=i, event=16, started=True, finished=False, finished_provisional=True), **k)
    data = dict(as_of_at=NOW.isoformat(), events=[dict(id=17, deadline_time=iso(hours=30))], fixtures=[fixture(1), fixture(2, finished=True)])
    original = data['fixtures'][0]
    assert assess_deadline_readiness(data, NOW)['new_forecast_status'] == 'limited'
    assert autopilot.count_played(data) == 1 and assess_deadline_readiness(data, NOW)['new_forecast_status'] == 'ready'
    assert original['finished'] is False                        # the official record itself is not changed
    data['fixtures'].append(fixture(3, finished_provisional=False))
    assert autopilot.count_played(data) == 0 and assess_deadline_readiness(data, NOW)['new_forecast_status'] == 'limited'
    assert 'foreløbige' in briefing(state(unconfirmed_matches=10)) and 'foreløbige' not in briefing(state())


def test_a_failing_trial_model_or_review_never_costs_the_user_the_advice(tmp_path, monkeypatch):
    from fpl_model.saved_reports import ADVICE_MODEL, TRIAL_MODELS
    deadline = (datetime.now(timezone.utc)+timedelta(hours=60)).isoformat()
    source = dict(snapshot_id='s', snapshot_path='p', manifest_sha256='m', available_at='t')
    data = dict(players=[], histories={}, fixtures=[], as_of_at='t', input_sources=dict(history=source), events=[dict(id=18, deadline_time=deadline)])
    fake = dict(refresh_official_data=lambda *a, **k: dict(selected_snapshot='c', status='ok'), snapshot_paths=lambda raw: [],
                select_history_snapshot=lambda *a, **k: 'h', load_current_inputs=lambda *a, **k: data, read_official_context=lambda p: {},
                pending_reviews=lambda *a: [], count_played=lambda d: 0, assess_deadline_readiness=lambda *a: dict(new_forecast_status='ready', reasons=[]),
                current_team=lambda *a: (dict(players=[], bank=0, free_transfers=1, transfers_made=0), 'test'), latest_market=lambda *a: None,
                plan_chips=lambda *a, **k: None, compare_sequences=lambda bundle, *a, **k: dict(model=bundle), save_report=lambda *a: tmp_path/'r',
                advice=lambda report: dict(model=report['model']), briefing=lambda state: '')
    for name, value in fake.items():
        monkeypatch.setattr(autopilot, name, value)

    def failing(broken):
        def bundle(*a, evolution=None, **k):
            family = evolution.version if evolution else 'component_baseline_v1'
            if family in broken:
                raise ValueError('i stykker')
            return family
        return bundle

    log = []
    monkeypatch.setattr(autopilot, 'forecast_bundle', failing(TRIAL_MODELS))
    state = autopilot.run(tmp_path, entry_id=1, force=True, log=log.append)
    assert [f['model'] for f in state['forecasts']] == [ADVICE_MODEL, 'component_v3', 'component_baseline_v1']
    assert sum('blev sprunget over' in line for line in log) == 2
    monkeypatch.setattr(autopilot, 'forecast_bundle', failing((ADVICE_MODEL,)))
    with pytest.raises(ValueError, match='i stykker'):
        autopilot.run(tmp_path, entry_id=1, force=True, log=log.append)

    # A round that cannot be scored is only looked back on; it is said in the log and tried again next time.
    empty = dict(n=0, points=None, minutes=None, by_history_group=dict(regular=dict(n=0, points=None, minutes=None)))
    unscored = dict(events={'17': dict(model=empty, reference=empty)}, team_comparison=dict(per_gw=[]))
    monkeypatch.setattr(autopilot, 'forecast_bundle', failing(()))
    monkeypatch.setattr(autopilot, 'pending_reviews', lambda *a: [dict(path='p', event=17, model=ADVICE_MODEL)])
    monkeypatch.setattr(autopilot, 'review_forecast', lambda *a, **k: (None, unscored))
    state = autopilot.run(tmp_path, entry_id=1, force=True, log=log.append)
    assert state['reviews'] == [] and state['forecasts'][0]['model'] == ADVICE_MODEL
    assert any('kunne ikke gøres op: ValueError: ingen endelige' in line for line in log)

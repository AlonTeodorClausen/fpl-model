"""The unattended routine: when it runs, what it saves and what it says."""
from datetime import datetime, timedelta, timezone
import json

import pytest

from fpl_model import autopilot
from fpl_model.autopilot import briefing, current_team, due, models_for, single_run

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
iso = lambda **delta: (NOW+timedelta(**delta)).isoformat()


def test_due_only_near_deadline_after_deadline_or_while_waiting_for_results():
    state = lambda deadline, last, waiting=False: dict(
        deadlines={'17': iso(hours=deadline)}, finished_at=iso(hours=-last), awaiting_results=waiting)
    assert due({}, NOW) == 'første kørsel'
    assert due(state(72, 5), NOW) is None
    assert due(state(30, 5), NOW) == 'deadline nærmer sig'
    assert due(state(30, 1), NOW) is None
    assert due(state(72, 21, True), NOW) == 'afventer resultater'
    assert due(state(72, 5, True), NOW) is None
    passed = dict(state(72, 5), deadlines={'16': iso(hours=-1), '17': iso(hours=72)})
    assert due(passed, NOW) == 'en deadline er passeret siden sidst'


def test_candidate_runs_only_in_its_assessment_rounds():
    assert [m for m, _ in models_for(16)] == ['component_baseline_v1']
    assert [m for m, _ in models_for(17)] == ['component_baseline_v1', 'component_minutes_v2_1']
    assert models_for(17)[1][1].version == 'component_minutes_v2_1'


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
    plan = dict(event=17, model='component_baseline_v1', sell=['A'], buy=['B'], gain_next=1.24, p_beat=.56,
                gain_p10=-5.0, gain_p90=7.0, gain_horizon=3.1, horizon=[17, 18, 19, 20], bank_after=4,
                free_transfers_left=0, captain='C', vice_captain='D', starters=[], bench=['E'], expected_points=60)
    return dict(dict(problem=None, forecasts=[plan, dict(plan, model='component_minutes_v2_1', sell=[], buy=[])],
                     deadlines={'17': '2026-12-26T11:00:00Z'}, next_event=17, reviews=[],
                     team=dict(source='gemt hold', bank=24, free_transfers=1, transfers_made=0,
                               doubts=[dict(name='A', news='Knæ', chance=50)],
                               chips=dict(last_event=19, names=['Bench Boost']))), **changes)


def test_briefing_leads_with_the_decision_and_warns_about_expiring_chips():
    text = briefing(state())
    assert text.startswith('# GW17: Sælg A · køb B')
    assert '+1,2 point' in text and '56 %' in text and '−5 til +7' in text
    assert 'beholder holdet, anfører C' in text
    assert 'senest i GW19 (3 runder tilbage)' in text and 'A (Knæ)' in text
    assert 'udløber' not in briefing(state(next_event=10))


def test_briefing_says_plainly_when_there_is_no_forecast():
    text = briefing(state(problem='Data er ikke komplette', forecasts=[]))
    assert text.startswith('# FPL: ingen ny anbefaling') and 'Data er ikke komplette' in text

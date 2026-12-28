"""Chips that are about to expire: which placements are tried and what is said."""
from copy import deepcopy

import numpy as np
import pytest

from fpl_model.chip_planner import chip_lines, expiring_chips, placements, plan_chips
from fpl_model.optimizer.transfer_sequences import optimize_sequence, relevant_rows
from test_chips import context, ready_profile
from test_transfer_sequences import case


def profile_with(*names):
    profile = ready_profile()
    for row in profile['chip_inventory']['halves']['first'].values():
        row.update(status='used', used_event=None)
    for name in names:
        profile['chip_inventory']['halves']['first'][name].update(status='available', used_event=None)
    return profile


def test_only_unused_chips_that_expire_inside_the_horizon():
    profile = profile_with('bench_boost', 'free_hit')
    assert set(expiring_chips(profile, [17, 18, 19, 20])[0]) == {'bench_boost', 'free_hit'}
    assert expiring_chips(profile, [12, 13, 14, 15])[0] == []
    assert expiring_chips(profile, [20, 21, 22, 23])[0] == []
    assert expiring_chips(profile, [35, 36, 37, 38])[1] == 38


def test_two_chips_in_three_rounds_give_thirteen_placements_never_two_in_one_round():
    plans = placements(['bench_boost', 'free_hit'], [17, 18, 19], profile_with('bench_boost', 'free_hit'), context((17, 18, 19)))
    assert len(plans) == 13 and {} in plans and {17: 'bench_boost', 19: 'free_hit'} in plans


def test_leaving_out_beaten_players_keeps_the_same_answer():
    profile, rows = case()
    rng = np.random.default_rng(3)
    extra = [dict(rows[k % len(rows)], player_id=1000+k, name=str(k), team_id=100+k % 12, can_select=True,
                  price=int(rng.integers(40, 90)), xp=float(rng.uniform(0, 6))) for k in range(80)]
    week = {e: [dict(r, xp=r['xp']*(1+.1*(r['player_id'] % (e-3)))) for r in deepcopy(rows)+extra] for e in (6, 7)}
    owned = {r['player_id'] for r in profile['players']}
    small = relevant_rows(week, owned)
    assert owned <= {r['player_id'] for r in small[6]} and len(small[6]) < len(week[6])
    assert [r['player_id'] for r in small[6]] == [r['player_id'] for r in small[7]]
    solve = lambda table: optimize_sequence(table, profile, first_count=None, free_count=True)['objective']
    assert solve(small) == pytest.approx(solve(week), abs=.02)


def test_an_excluded_player_is_not_a_reason_to_leave_others_out():
    row = lambda i, xp: dict(player_id=i, position=4, team_id=i, price=50, xp=xp, can_select=True)
    rows = {6: [row(i, 9.) for i in range(1, 6)]+[row(9, 1.)]}
    assert 9 not in {r['player_id'] for r in relevant_rows(rows, ())[6]}
    assert 9 in {r['player_id'] for r in relevant_rows(rows, (), excluded=[1])[6]}


def test_free_count_finds_the_best_number_of_transfers():
    profile, rows = case()
    week = {e: rows for e in (6, 7)}
    fixed = [optimize_sequence(week, profile, first_count=n)['objective'] for n in range(profile['free_transfers']+1)]
    assert optimize_sequence(week, profile, first_count=None, free_count=True)['objective'] == pytest.approx(max(fixed), abs=.02)
    with pytest.raises(ValueError):
        optimize_sequence(week, profile, first_count=1, free_count=True)


def test_plan_credits_a_chip_with_its_difference_and_says_none_when_nothing_expires(tmp_path, monkeypatch):
    from fpl_model import chip_planner
    from test_transfer_planner import bundle
    from test_my_team import profile
    b, p = bundle(tmp_path), profile()
    p['chip_inventory'] = ready_profile()['chip_inventory']
    assert plan_chips(b, p) is None
    first = b['events'][0]
    monkeypatch.setattr(chip_planner, 'expiring_chips', lambda *a: (['bench_boost'], first))
    advice = plan_chips(b, p)
    assert advice['tried'] == advice['legal'] == 2
    assert advice['chosen']['chips'] == {str(first): 'bench_boost'}
    assert advice['chips']['bench_boost']['gain'] == pytest.approx(advice['chosen']['points']-advice['without_chips']['points'])


def advice(**changes):
    return dict(dict(last_event=19, other=None, chips=dict(
        free_hit=dict(event=19, gain=1.6, rounds={'17': -1.7, '18': .1, '19': 0.}),
        bench_boost=dict(event=17, gain=12.2, rounds={'17': .1, '18': -1.7, '19': -2.3}))), **changes)


def test_lines_name_the_round_the_gain_and_doubt_between_models():
    first, second = chip_lines(advice(), 17)
    assert first.startswith('**Brug Bench Boost i GW17.** Den ventes at give +12 point') and 'GW18, 1,7 point efter' in first
    assert second.startswith('**Brug dit Free Hit i GW19.** Bagefter udløber det.') and 'forsikring' in second
    early = advice(chips=dict(free_hit=dict(event=18, gain=1.6, rounds={'18': 0., '19': -1.5})))
    assert chip_lines(early, 17)[0].startswith('**Brug dit Free Hit i GW18.** Det udløber efter GW19.')
    disagree = chip_lines(advice(other=dict(chips=dict(bench_boost=dict(event=19)))), 17)[0]
    assert 'foretrækker GW19, så valget er tæt' in disagree
    named = lambda model: chip_lines(advice(other=dict(model=model, chips=dict(bench_boost=dict(event=19)))), 17)[0]
    assert 'Model v3 foretrækker GW19' in named('component_v3') and 'Den tidligere model foretrækker GW19' in named('component_baseline_v1')
    unused = advice(chips=dict(free_hit=dict(event=None, gain=None, rounds={})))
    assert 'ikke ud til at give flere point' in chip_lines(unused, 17)[0]
    assert chip_lines(None, 17) == []

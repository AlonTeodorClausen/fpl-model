"""v3: learned playing time and opponent-adjusted team strength."""
import json

import numpy as np
import pytest

from fpl_model import minutes_v3, team_strength
from fpl_model.model_evolution import EvolutionConfig
from fpl_model.models.baseline import BaselineConfig
from fpl_model.simulation import simulate
from test_role_minutes import pool

V3 = EvolutionConfig(shared_goals=False, minutes_method='minutes_v3')


def rows(minutes):
    return [dict(minutes=m, starts=int(m >= 60)) for m in minutes]


def chance(minutes, ahead=0, position=3, name='start'):
    return minutes_v3._chance(name, ahead, minutes_v3.features(rows(minutes), position))


def test_coefficients_were_trained_without_the_test_season():
    saved = minutes_v3.coefficients()
    assert saved['trained_on'] == ['2023-24', '2024-25'] and tuple(saved['features']) == minutes_v3.NAMES
    for model in saved['models'].values():
        assert np.array(model).shape == (4, len(minutes_v3.NAMES))


def test_start_chance_follows_recent_minutes_and_fades_with_distance():
    regular, benched, lost, won = [90]*10, [0]*10, [90]*7+[0]*3, [0]*7+[90]*3
    assert chance(regular) > .85 and chance(benched) < .05
    assert chance(lost) < .5 < chance(won)
    assert chance(regular, 3) < chance(regular, 0)
    assert chance([90]*9+[70]) > chance([90]*9+[20])


def test_fit_bench_player_gets_few_minutes_live_and_in_replay():
    d = pool()
    live = simulate(d, 5, BaselineConfig(), draws=400, seed=1, evolution=V3)
    replay = simulate(d, 5, BaselineConfig(), draws=400, seed=1, evolution=V3, retrospective=True)
    index = [p['id'] for p in live.players].index(2)  # fit, never plays
    assert live.minutes[:, index].mean() < 10
    assert live.parameters[2]['p_start'] == pytest.approx(replay.parameters[2]['p_start'])
    for p in live.parameters.values():
        assert 0 <= p['p_start'] and 0 <= p['p_sub'] and p['p_start']+p['p_sub'] <= 1+1e-12


def test_short_history_falls_back_and_injury_chance_still_applies():
    d = pool()
    d['histories'] = [r for r in d['histories'] if r['player_id'] != 1 or r['event'] == 1]
    next(p for p in d['players'] if p['id'] == 3).update(status='d', chance_of_playing_next_round=50)
    sim = simulate(d, 5, BaselineConfig(), draws=200, seed=1, evolution=V3)
    assert sim.explanations[1]['role']['status'] == 'fallback'
    role = sim.explanations[3]['role']
    assert sim.parameters[3]['p_start'] == pytest.approx(role['p_start_given_available']*.5)


def league(xg):
    """Four clubs, double round-robin; club 1's xG is given, goals are always 1–1."""
    fixtures, histories, n = [], [], 0
    for h in range(1, 5):
        for a in range(1, 5):
            if h == a:
                continue
            n += 1
            fixtures.append(dict(id=n, event=n, team_h=h, team_a=a, team_h_score=1, team_a_score=1,
                                 kickoff_time=f'2026-09-{n:02d}T14:00:00Z'))
            histories += [dict(fixture_id=n, team_id=t, expected_goals=str(xg if t == 1 else 1.)) for t in (h, a)]
    return histories, fixtures


def test_strength_uses_xg_beyond_the_score_and_adjusts_for_opponent():
    s = team_strength.fit_strength(*league(3.))
    assert s['attack'][1] > 1.3 > 1.05 > s['attack'][2]
    even = team_strength.fit_strength(*league(1.))
    assert even['attack'][1] == pytest.approx(even['attack'][2], abs=.02)
    goals, player, _ = team_strength.fixture_means(s, dict(team_h=1, team_a=2))
    against = team_strength.fixture_means(s, dict(team_h=2, team_a=1))[0]
    assert goals[0] > against[0]
    # A player's own rate is scaled by opponent and venue, not by his own club's attack.
    boosted = dict(s, attack=dict(s['attack'], **{}) | {1: 5.})
    assert team_strength.fixture_means(boosted, dict(team_h=1, team_a=2))[1] == player


def test_strength_without_matches_or_xg_is_neutral():
    empty = team_strength.fit_strength([], [])
    goals, player, _ = team_strength.fixture_means(empty, dict(team_h=1, team_a=2))
    assert goals == (1.55, 1.25) and player[0] > 1 > player[1]
    only_goals = team_strength.fit_strength([dict(fixture_id=1, team_id=1, expected_goals=None)],
                                            [dict(id=1, event=1, team_h=1, team_a=2, team_h_score=4, team_a_score=0,
                                                  kickoff_time='2026-09-01T14:00:00Z')])
    assert only_goals['attack'][1] > 1 > only_goals['attack'][2]

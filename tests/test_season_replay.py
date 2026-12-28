"""The replay follows FPL's money and transfer rules and scores real results."""
from collections import Counter

import numpy as np
import pytest

from fpl_model.backtest import replay
from fpl_model.optimizer.squad import COUNTS


def view(event, prices=None):
    """Twenty clubs with one player per position and club."""
    players = [dict(id=pos*100+club, element_type=pos, team=club, can_select=True,
                    now_cost=(prices or {}).get(pos*100+club, 65)) for pos in COUNTS for club in range(1, 21)]
    return dict(event=event, players=players, usable={p['id'] for p in players})


def test_random_squad_is_legal_and_within_budget():
    v = view(5)
    squad, bank = replay.random_squad(v, {p['id']: 10 for p in v['players']}, np.random.default_rng(1))
    pool = {p['id']: p for p in v['players']}
    assert Counter(pool[i]['element_type'] for i in squad) == COUNTS
    assert max(Counter(pool[i]['team'] for i in squad).values()) <= 3
    assert bank == 1000-15*65 and 0 <= bank <= 40


def test_pruning_keeps_the_optimal_transfer():
    rng = np.random.default_rng(3)
    for _ in range(3):
        v = view(5, {pos*100+club: int(rng.integers(40, 90)) for pos in COUNTS for club in range(1, 21)})
        squad, _ = replay.random_squad(dict(v, players=[dict(p, now_cost=65) for p in v['players']]),
                                       {p['id']: 1 for p in v['players']}, rng)
        cost = {p['id']: p['now_cost'] for p in v['players']}
        rows = replay.table(v, {p['id']: float(rng.uniform(0, 8)) for p in v['players']}, set(squad))
        sales = {i: cost[i] for i in squad}
        full, pruned = (replay.solve(r, 5, 'x', sales, 10, 2, 2)['objective'] for r in (rows, replay.prune(rows, set(squad))))
        assert pruned == pytest.approx(full, abs=1e-6)


def test_owned_players_survive_club_moves_and_departures():
    v = view(5)
    owned = {201, 202, 203, 204}
    for p in v['players']:
        if p['id'] in owned:
            p['team'] = 1
        if p['id'] == 204:
            p['can_select'] = False
    rows = {r['player_id']: r for r in replay.table(v, {p['id']: 3. for p in v['players']}, owned)}
    assert Counter(rows[i]['team_id'] for i in owned)[1] == 3
    assert rows[204]['xp'] == 0 and not rows[204]['can_select']


def test_season_pays_real_points_and_half_of_price_rises(monkeypatch):
    monkeypatch.setattr(replay, 'LAST_EVENT', 6)
    v5, v6 = view(5), view(6, {301: 70})
    squad, bank = [101, 102, 201, 202, 203, 204, 205, 301, 302, 303, 304, 305, 401, 402, 403], 0
    ids = [p['id'] for p in v5['players']]
    flat = {i: 2. for i in ids}
    # In GW6 player 306 (£6.7m) looks best; 301 bought at 6.5 now sells for 6.7, not 7.0.
    v6 = view(6, {301: 70, 306: 67, 307: 68})
    later = flat | {301: 0., 306: 9., 307: 20.}
    forecasts = {5: {5: flat, 6: flat}, 6: {6: later}}
    actual = {5: {i: (2, 90) for i in ids}, 6: {i: (3, 90) for i in ids}}
    result = replay.play('x', squad, bank, {5: v5, 6: v6}, forecasts, actual)
    assert result['weeks'] == [24., 36.]  # eleven starters plus the captain twice
    assert [m['event'] for m in result['moves']] == [6]
    assert result['moves'][0]['expected'] == pytest.approx(9.)
    held = replay.play('x', squad, bank, {5: v5, 6: v6}, forecasts, actual, transfers=False)
    assert held['moves'] == []


def two_rounds(gain):
    """Two rounds where two different bargains are each worth `gain` more than an owned player, every round."""
    flat = {p['id']: 2. for p in view(5)['players']}
    better = flat | {301: 0., 302: 0., 306: gain, 307: gain}
    return {5: {5: better, 6: better}, 6: {6: better}}


@pytest.mark.parametrize('gain,allowed,hits', [(9., True, 4), (9., False, 0), (3., True, 0)])
def test_the_apps_planner_pays_for_an_extra_transfer_only_when_it_is_worth_it(monkeypatch, gain, allowed, hits):
    monkeypatch.setattr(replay, 'LAST_EVENT', 6)
    v5, v6 = view(5), view(6)
    squad = [101, 102, 201, 202, 203, 204, 205, 301, 302, 303, 304, 305, 401, 402, 403]
    actual = {e: {p['id']: (2, 90) for p in v5['players']} for e in (5, 6)}
    result = replay.play('x', squad, 0, {5: v5, 6: v6}, two_rounds(gain), actual, planner=dict(max_total=4, allow_hits=allowed))
    assert sum(m['hits'] for m in result['moves']) == hits
    assert result['weeks'][0] == 24.-hits and result['total'] == sum(result['weeks'])
    assert all(m['finished'] for m in result['moves'])
    if not allowed:
        assert [m['count'] for m in result['moves']] == [1, 1]  # one free transfer per round


def test_the_decision_on_points_hits_follows_the_written_rule():
    from scripts.points_hits_test import interval, verdict
    whole = {'2023-24': 30., '2024-25': 100., '2025-26': -5.}
    assert verdict(whole | {'2022-23': 1.}, 2.) == 'bruges i rådet'
    assert verdict(whole | {'2022-23': 1.}, -2.) == 'et valg, slået fra'
    assert verdict(whole | {'2022-23': -1.}, 2.) == 'bygges ikke'
    assert verdict({k: -v for k, v in whole.items()} | {'2022-23': 50.}, -90.) == 'bygges ikke'
    low, high = interval([np.full(34, 1.)]*3)
    assert low <= 34 <= high

"""Model v4: the exact distribution must agree with counting, and nothing may see the future."""
import copy
import json

import numpy as np
import pytest

from fpl_model import exact_points as exact, model_v4
from fpl_model.backtest import seasons
from fpl_model.learners import fit_classes, fit_linear, fit_trees, classes_predict, linear_predict, sigmoid, trees_predict
from fpl_model.model_evolution import model_v4 as settings
from fpl_model.models.baseline import BaselineConfig
from fpl_model.player_signals import MINUTES, player_table, season_totals
from fpl_model.scoring import score_points
from fpl_model.simulation import simulate
from test_season_backtest import write_season

NAMES = ('p_start', 'p_sub', 'p_full', 'early_exit_minutes', 'sub_minutes', 'opponent_goals', 'goals', 'assists', 'saves',
         'yellow_cards', 'red_cards', 'own_goals', 'penalties_missed', 'penalties_saved', 'sub_goals', 'sub_assists')


def one_player(position, **changes):
    q = dict(zip(NAMES, (.7, .2, .6, 70., 20., 1.3, .4, .3, 3., .2, .01, .01, .01, .02, 1.4, 1.4)), **changes)
    return np.array([position]), {k: np.array([float(v)]) for k, v in q.items()}


def bonus(goals, assists, clean, long, index):
    p = np.array([.8, .1, .05, .05]) if goals+assists == 0 else np.array([.3, .2, .2, .3])
    return np.tile(p, (len(index), 1))


@pytest.mark.parametrize('position', [1, 2, 3, 4])
def test_exact_distribution_agrees_with_counting_drawn_matches(position):
    scoring = .4 if position > 1 else .02  # a keeper with four goals is beyond the table
    pos, q = one_player(position, goals=scoring)
    hit = np.full((1, len(exact.MINUTES)), .2)
    chances, time, parts = exact.point_distribution(pos, q, bonus, defensive=hit)
    assert chances.sum() == pytest.approx(1) and time.sum() == pytest.approx(.9)
    mean = float(chances[0]@exact.VALUES)*time.sum()
    assert mean == pytest.approx(sum(v[0] for v in parts.values()), abs=1e-4)
    rng, n = np.random.default_rng(1), 200_000
    role = rng.choice(len(exact.MINUTES), n, p=time[0]/time.sum())
    m = exact.MINUTES[role]/90
    extra = np.where(role < 3, 1.4, 1.)
    goals, assists = rng.poisson(scoring*m*extra), rng.poisson(.3*m*extra)
    red = rng.random(n) < .01*m
    yellow = (rng.random(n) < .2*m/(1-.01*m)) & ~red
    drawn = np.where(goals+assists == 0, rng.choice(4, n, p=[.8, .1, .05, .05]), rng.choice(4, n, p=[.3, .2, .2, .3]))
    points = score_points(position, minutes=exact.MINUTES[role], goals=goals, assists=assists, goals_conceded=rng.poisson(1.3*m),
                          saves=rng.poisson(3*m), defensive_contribution=np.where(rng.random(n) < .2, 12, 0),
                          penalties_saved=(rng.random(n) < .02*m).astype(int) if position == 1 else 0,
                          own_goals=(rng.random(n) < .02*m).astype(int), yellow_cards=yellow.astype(int), red_cards=red.astype(int), bonus=drawn)
    counted = np.array([(points == v).mean() for v in exact.VALUES])
    assert abs(counted-chances[0]).max() < .004


def test_trees_and_regressions_learn_simple_rules():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(6000, 3))
    x[::7, 2] = np.nan
    y = (rng.random(6000) < np.where((x[:, 0] > 0) & (x[:, 1] > 0), .9, .1)).astype(float)
    p = sigmoid(trees_predict(fit_trees(x, y, trees=200, depth=3), np.array([[1., 1., np.nan], [1., -1., 0.]])))
    assert p[0] > .75 and p[1] < .25
    line = fit_linear(x, rng.poisson(np.exp(.2+.5*x[:, 0])).astype(float), 'poisson', ridge=1.)
    assert np.exp(linear_predict(line, np.zeros((1, 3))))[0] == pytest.approx(np.exp(.2), rel=.08)
    chances = classes_predict(fit_classes(x[:, :2], (x[:, 0] > 1)*3, ridge=1.), np.array([[3., 0.], [-3., 0.]]))
    assert chances.sum(axis=1) == pytest.approx([1, 1]) and chances[0, 3] > .9 > .1 > chances[1, 3]


def test_the_stored_model_is_plain_numbers_and_names_its_seasons():
    with np.load(model_v4.FILE, allow_pickle=False) as saved:
        info = json.loads(str(saved['info']))
        assert all(saved[k].dtype.kind in 'fiU' for k in saved.files)
    assert info['notes']['trained_on'] == ['2022-23', '2023-24', '2024-25', '2025-26'] and len(info['previous']) > 500
    models, _ = model_v4.trained()
    for name in model_v4.CHANCES:
        for ahead in range(model_v4.MAX_AHEAD+1):
            assert len(models[f'{name}_{ahead}']['line']['weights']) == len(MINUTES)+1


def rewritten(data, event):
    changed = copy.deepcopy(data)
    for f in changed['fixtures']:
        if f['event'] >= event:
            f.update(team_h_score=9, team_a_score=9)
    for h in changed['histories']:
        if h['event'] >= event:
            h.update(minutes=0, starts=0, total_points=99, expected_goals=5., bonus=3., selected=10**6)
    match = {(h['player_id'], h['fixture_id']): h for h in changed['histories']}
    for key in ('by_player', 'by_round'):
        changed[key] = {k: [match[r['player_id'], r['fixture_id']] for r in v] for k, v in changed[key].items()}
    return changed


def test_forecast_is_identical_when_the_future_is_rewritten(tmp_path):
    data = seasons.load_season(write_season(tmp_path), '2025-26')
    for target in (4, 5):
        a, b = (seasons.forecast(seasons.origin_view(d, 4), target, BaselineConfig(), draws=200, seed=1, evolution=settings())
                for d in (data, rewritten(data, 4)))
        assert np.array_equal(a.points, b.points) and np.array_equal(a.minutes, b.minutes)
        assert a.explanations[101]['role']['method'] == model_v4.VERSION


def test_scenarios_keep_the_exact_mean_and_share_the_clean_sheet(tmp_path):
    data = seasons.load_season(write_season(tmp_path), '2025-26')
    sim = seasons.forecast(seasons.origin_view(data, 5), 5, BaselineConfig(), draws=4000, seed=1, evolution=settings())
    index = {p['id']: i for i, p in enumerate(sim.players)}
    for player, e in sim.explanations.items():
        assert e['expected_points'] == pytest.approx(sum(e['point_components'].values()), abs=.02)
        assert (sim.minutes[:, index[player]] > 0).mean() == pytest.approx(e['p_start']+e['p_sub'], abs=.001)
    full = (sim.minutes[:, index[101]] == 90) & (sim.minutes[:, index[102]] == 90)
    mates = np.corrcoef(sim.points[full, index[101]], sim.points[full, index[102]])[0, 1]
    others = np.corrcoef(sim.points[:, index[101]], sim.points[:, index[202]])[0, 1]
    assert mates > .3 > abs(others)
    again = seasons.forecast(seasons.origin_view(data, 5), 5, BaselineConfig(), draws=4000, seed=1, evolution=settings())
    assert np.array_equal(sim.points, again.points)


def test_injury_status_and_own_overrides_still_decide(tmp_path):
    from test_transfer_planner import context
    data = context()
    data['as_of_at'] = '2026-09-09T12:00:00Z'
    player = next(p for p in data['players'] if p['status'] == 'a')
    fit = simulate(data, 5, BaselineConfig(), draws=200, seed=1, evolution=settings())
    player.update(status='d', chance_of_playing_next_round=50)
    doubt = simulate(data, 5, BaselineConfig(), draws=200, seed=1, evolution=settings())
    out = simulate(data, 5, BaselineConfig(), draws=200, seed=1, evolution=settings(), availability_overrides={player['id']: 0.})
    chance = lambda s: s.parameters[player['id']]['p_start']
    assert chance(doubt) == pytest.approx(chance(fit)*.5) and chance(out) == 0
    assert out.points[:, [p['id'] for p in out.players].index(player['id'])].max() == 0


def test_a_player_without_a_full_record_uses_model_v3(tmp_path):
    data = seasons.load_season(write_season(tmp_path), '2025-26')
    view = seasons.origin_view(data, 5)
    view['histories'] = [r for r in view['histories'] if not (r['player_id'] == 101 and r['event'] == 2)]
    table = player_table(view['players'], view['histories'], [f for f in view['fixtures'] if f['finished']], view['usable']-{101}, {})
    assert 101 not in table.index and 102 in table.index
    sim = seasons.forecast(view, 5, BaselineConfig(), draws=200, seed=1, evolution=settings(), only_usable=False)
    assert sim.explanations[101]['role']['status'] == 'fallback' and sim.points.shape[1] == len(view['players'])


def test_last_season_is_summed_per_permanent_code():
    rows = [dict(player_id=1, fixture_id=f, kickoff_time=f'2025-09-0{f}T14:00:00Z', starts=1, minutes=45, expected_goals=.5) for f in (1, 2)]
    totals = season_totals(rows, {1: 777})
    assert totals[777]['m90'] == 1 and totals[777]['expected_goals'] == 1 and totals[777]['matches'] == 2

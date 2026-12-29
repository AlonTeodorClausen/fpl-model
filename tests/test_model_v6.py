"""Model v6: the crowd's transfers must help the next round only, and nothing may see the future."""
import json

import numpy as np
import pytest

from fpl_model import exact_points as exact, model_v6
from fpl_model.backtest import seasons
from fpl_model.crowd_signals import COMPETITION, CROWD, ENOUGH, competition, crowd_table
from fpl_model.model_evolution import model_v5 as v5_settings, model_v6 as settings
from fpl_model.models.baseline import BaselineConfig
from fpl_model.small_nets import fit_net, net_predict
from test_model_v4 import rewritten
from test_model_v5 import saved_season


def with_crowd(data, bought=(), sold=(), size=2*ENOUGH):
    """Everyone is bought and sold equally, except the players named."""
    share = size//len(data['players'])
    row = lambda i: dict(ep_next='3.0', form='2.0', points_per_game='3.0', selected_by_percent='5.0', cost_change_event=0,
                         transfers_in_event=share*(9 if i in bought else 1), transfers_out_event=share*(9 if i in sold else 1))
    data['crowd'] = {e['id']: {p['id']: row(p['id']) for p in data['players']} for e in data['events']}
    return data


def forecast(data, target=5, evolution=None):
    return seasons.forecast(seasons.origin_view(data, 5), target, BaselineConfig(), draws=400, seed=1, evolution=evolution or settings())


def test_crowd_signals_are_shares_and_compare_team_mates():
    row = lambda i, team, came, left, expected: dict(id=i, team=team, element_type=3, transfers_in_event=came, transfers_out_event=left,
                                                     selected_by_percent='10.0', ep_next=expected, penalties_order=1 if i == 1 else None)
    players = [row(1, 1, 300, 100, '6.0'), row(2, 1, 100, 300, '2.0'), row(3, 2, 100, 100, '4.0')]
    t = crowd_table(players, [1, 2, 3])
    more = crowd_table([dict(p, transfers_in_event=p['transfers_in_event']*1000, transfers_out_event=p['transfers_out_event']*1000)
                        for p in players], [1, 2, 3])
    assert np.allclose(t.fillna(0), more.fillna(0), atol=.01)  # the hour of the week does not matter, only the shares
    assert list(t.expected_rank) == [1, 2, 1] and list(t.expected_gap) == [0, -4, 0] and list(t.penalties) == [1, 0, 0]
    assert t.ratio[1] > 0 > t.ratio[2] and list(crowd_table(players, [2]).index) == [2] and tuple(t.columns) == CROWD


def test_competition_counts_only_rivals_for_the_same_place():
    t = competition([.9, .6, .5, .8], [2, 2, 2, 1], [1, 1, 1, 1], [3, 3, 3, 4])
    assert list(t.chance_rank) == [1, 2, 3, 1] and t.rivals_chance[0] == pytest.approx(1.1) and t.pressure[0] == pytest.approx(0)
    assert t.chance_gap.tolist() == pytest.approx([.3, -.3, -.4, 0]) and t.team_chance[3] == pytest.approx(2.0)
    ready = competition([.1, .6, .5, .8], [2, 2, 2, 1], [1, 1, 1, 1], [3, 3, 3, 4], own=[.9, .6, .5, .8])
    assert ready.chance_rank[0] == 1 and ready.rivals_chance[1] == pytest.approx(.6)  # his rivals still see his real chance


def test_a_net_learns_what_a_straight_line_cannot():
    x = np.random.default_rng(1).normal(size=(6000, 2))
    y = (x[:, 0]*x[:, 1] > 0).astype(float)
    p = net_predict(fit_net(x, y, epochs=30, hidden=32), x)
    assert ((p > .5) == y).mean() > .9 and net_predict(fit_net(x, y, epochs=1), np.array([[np.nan, 0.]])).shape == (1,)


def test_the_correction_keeps_chances_and_does_nothing_without_weights():
    p = np.random.default_rng(1).dirichlet(np.ones(len(exact.VALUES)), 5)
    signs, shape = np.zeros((5, 3)), model_v6.shapes()
    model = dict(centre=np.zeros(3), spread=np.ones(3), weights=np.zeros((4, shape.shape[1])))
    assert np.allclose(model_v6.corrected(model, p, signs), p)
    model['weights'][0, 6] = 1.  # more weight on eight points and up
    moved = model_v6.corrected(model, p, signs)
    assert np.allclose(moved.sum(axis=1), 1) and (moved@exact.VALUES > p@exact.VALUES).all()


def test_the_stored_model_is_plain_numbers_and_names_its_seasons():
    with np.load(model_v6.FILE, allow_pickle=False) as saved:
        info = json.loads(str(saved['info']))
        assert all(saved[k].dtype.kind in 'fiU' for k in saved.files)
    assert info['notes']['trained_on'] == ['2022-23', '2023-24', '2024-25', '2025-26']
    models = model_v6.trained()
    for name in model_v6.CHANCES:
        assert len(models[name]['line']['weights']) == len(model_v6.KNOWN)+len(COMPETITION)+1
    assert set(models['first_start']) == {'line', 'net0', 'net1'}


def test_the_crowd_moves_the_next_round_only(tmp_path):
    chance = lambda sim: sim.parameters[101]['p_start']
    plain, bought, sold = (with_crowd(saved_season(tmp_path/n), **k) for n, k in (('a', {}), ('b', dict(bought=[101])), ('c', dict(sold=[101]))))
    a, b, c = (forecast(d) for d in (plain, bought, sold))
    assert chance(b) > chance(c) and a.explanations[101]['role']['method'] == model_v6.VERSION
    last = max(e['id'] for e in plain['events'])
    later = [forecast(d, last) for d in (bought, sold)]
    assert chance(later[0]) == chance(later[1]) == chance(forecast(plain, last, v5_settings()))


def test_too_few_transfers_or_no_crowd_keep_v5s_chances(tmp_path):
    for n, data in (('a', saved_season(tmp_path/'a')), ('b', with_crowd(saved_season(tmp_path/'b'), size=ENOUGH//2))):
        new, old = forecast(data), forecast(data, evolution=v5_settings())
        assert new.parameters[101]['p_start'] == old.parameters[101]['p_start']
        assert new.explanations[101]['role']['method'] == 'component_v5'


def test_the_explanation_adds_up_to_the_expected_points(tmp_path):
    sim = forecast(with_crowd(saved_season(tmp_path)))
    for i, e in sim.explanations.items():
        assert sum(e['point_components'].values()) == pytest.approx(e['expected_points'], abs=.03), i


def test_forecast_is_identical_when_the_future_is_rewritten(tmp_path):
    data = with_crowd(saved_season(tmp_path))
    changed = rewritten(data, 4)
    changed['crowd'] = {e: c if e <= 4 else {i: dict(r, transfers_in_event=0) for i, r in c.items()} for e, c in data['crowd'].items()}
    for target in (4, 5):
        a, b = (seasons.forecast(seasons.origin_view(d, 4), target, BaselineConfig(), draws=200, seed=1, evolution=settings()) for d in (data, changed))
        assert np.array_equal(a.points, b.points)


def test_the_crowd_file_is_read_per_round(tmp_path):
    import lzma
    folder = tmp_path/'status/raw'
    folder.mkdir(parents=True)
    (folder/'2025-26_GW07.json.xz').write_bytes(lzma.compress(json.dumps(dict(elements=[dict(id=5, ep_next='4.0', web_name='X')])).encode()))
    assert seasons.load_crowd(tmp_path, '2025-26')[7][5]['ep_next'] == '4.0'

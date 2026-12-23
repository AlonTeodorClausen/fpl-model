"""A replayed deadline must not see the future, and broken files must be refused."""
import copy

import numpy as np
import pandas as pd
import pytest

from fpl_model.backtest import seasons
from fpl_model.models.baseline import BaselineConfig


def write_season(root, *, defence=True, rounds=6, change=None):
    """Two clubs meeting every round, eleven starters and one unused player each."""
    folder = root/'2025-26'
    (folder/'gws').mkdir(parents=True)
    fixtures, rows, players = [], [], []
    shape = ['GK']+['DEF']*4+['MID']*4+['FWD']*2+['MID']
    for event in range(1, rounds+1):
        kickoff = f'2025-09-{event*3:02d}T14:00:00Z'
        fixtures.append(dict(id=event, event=event, team_h=1, team_a=2, kickoff_time=kickoff, finished=True,
                             team_h_score=event % 3, team_a_score=1))
        for team in (1, 2):
            for n, position in enumerate(shape):
                starts = int(n < 11)
                row = dict(name=f'P{team}{n}', element=team*100+n, position=position, fixture=event, GW=event,
                           round=event, was_home=team == 1, opponent_team=3-team, kickoff_time=kickoff,
                           minutes=90*starts, starts=starts, total_points=2*starts+event % 2, value=50+event,
                           selected=1000, expected_goals=.1, expected_assists=.1, saves=0, yellow_cards=0, red_cards=0,
                           own_goals=0, penalties_missed=0, penalties_saved=0, bonus=0)
                if defence:
                    row['defensive_contribution'] = 5
                rows.append(row)
    for team in (1, 2):
        players += [dict(id=team*100+n, web_name=f'P{team}{n}') for n in range(12)]
    tables = dict(rows=pd.DataFrame(rows), fixtures=pd.DataFrame(fixtures))
    if change:
        change(tables)
    tables['rows'].to_csv(folder/'gws/merged_gw.csv', index=False)
    tables['fixtures'].to_csv(folder/'fixtures.csv', index=False)
    pd.DataFrame(players).to_csv(folder/'players_raw.csv', index=False)
    return root


def test_forecast_is_identical_when_the_future_is_rewritten(tmp_path):
    data = seasons.load_season(write_season(tmp_path), '2025-26')
    changed = copy.deepcopy(data)
    for f in changed['fixtures']:
        if f['event'] >= 4:
            f.update(team_h_score=9, team_a_score=9)
    for h in changed['histories']:
        if h['event'] >= 4:
            h.update(minutes=0, starts=0, total_points=99, expected_goals=5., bonus=3.)
    for key in ('by_player', 'by_round'):
        changed[key] = {k: [next(h for h in changed['histories'] if (h['player_id'], h['fixture_id']) == (r['player_id'], r['fixture_id'])) for r in v]
                        for k, v in changed[key].items()}
    for target in (4, 5):
        a, b = (seasons.forecast(seasons.origin_view(d, 4), target, BaselineConfig(), draws=200, seed=1) for d in (data, changed))
        assert np.array_equal(a.points, b.points) and np.array_equal(a.minutes, b.minutes)
    view = seasons.origin_view(data, 4)
    assert max(r['event'] for r in view['histories']) == 3
    assert not any('team_h_score' in f for f in view['fixtures'] if f['event'] >= 4)
    with pytest.raises(ValueError):
        seasons.forecast(view, 3, BaselineConfig(), draws=200, seed=1)


def test_defensive_points_are_off_only_for_seasons_without_them(tmp_path):
    for name, defence in (('with', True), ('without', False)):
        data = seasons.load_season(write_season(tmp_path/name, defence=defence), '2025-26')
        sim = seasons.forecast(seasons.origin_view(data, 5), 5, BaselineConfig(), draws=200, seed=1)
        rates = {sim.parameters[p['id']]['defensive_contribution'] for p in sim.players}
        assert (rates == {0.}) is not defence


def test_copies_are_dropped_but_conflicts_and_missing_starts_refused(tmp_path):
    def copies(t): t['rows'] = pd.concat([t['rows'], t['rows'].head(3)])
    clean = seasons.load_season(write_season(tmp_path/'a'), '2025-26')
    assert len(seasons.load_season(write_season(tmp_path/'b', change=copies), '2025-26')['histories']) == len(clean['histories'])

    def conflict(t): t['rows'] = pd.concat([t['rows'], t['rows'].head(1).assign(minutes=1)])
    with pytest.raises(ValueError, match='forskellige'):
        seasons.load_season(write_season(tmp_path/'c', change=conflict), '2025-26')

    def no_starts(t): t['rows']['starts'] = 0
    with pytest.raises(ValueError, match='startere mangler'):
        seasons.load_season(write_season(tmp_path/'d', change=no_starts), '2025-26')


def test_round_scores_every_model_on_the_same_players(tmp_path):
    data = seasons.load_season(write_season(tmp_path), '2025-26')
    rows = seasons.evaluate_round(data, 5, BaselineConfig(), {'a': None, 'b': None}, draws=200)
    assert len(rows) == 24 and all(r['a'] == r['b'] for r in rows)
    assert sum(r['regular'] for r in rows) == 22
    assert rows[0]['reference'] == pytest.approx(2.5) and rows[0]['actual'] == 3

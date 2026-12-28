"""Model v5: FPL's status must tell a returning regular from a dropped one, and nothing may see the future."""
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from fpl_model import model_v4, model_v5
from fpl_model.backtest import seasons
from fpl_model.model_evolution import model_v4 as v4_settings, model_v5 as settings
from fpl_model.models.baseline import BaselineConfig
from fpl_model.simulation import simulate
from fpl_model.status_signals import SIGNALS, chance_of, for_round, if_ready, status_table
from test_model_v4 import rewritten
from test_season_backtest import write_season

NOW = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)


def record(player_id, minutes, *, cards=(), team=1):
    """Matches a week apart, the last one three days ago; `cards` are the numbers of the matches with a yellow."""
    n = len(minutes)
    return [dict(player_id=player_id, team_id=team, fixture_id=k, event=k+1, minutes=m, starts=int(m >= 60), yellow_cards=int(k in cards),
                 red_cards=0, kickoff_time=(NOW-timedelta(days=3+7*(n-1-k))).isoformat()) for k, m in enumerate(minutes)]


def player(player_id, status='a', chance=None, news='', added=None, position=3, team=1):
    return dict(id=player_id, team=team, element_type=position, status=status, chance_of_playing_next_round=chance, news=news,
                news_added=added and (NOW-timedelta(days=added)).isoformat())


def test_signals_explain_why_a_player_missed_matches():
    regular = [90]*6
    players = [player(1, chance=100, added=2), player(2), player(3, 's', 0, 'Suspended until 02 Jan', 3),
               player(4, 'd', 75, 'Knock - 75% chance of playing', 1)]
    rows = (record(1, regular+[0, 0]) + record(2, regular+[0, 0]) + record(3, [90]*8, cards=(0, 1, 2, 3, 7)) + record(4, [90]*8))
    t = status_table(players, rows, NOW)
    assert list(t.explained) == [1, 0, 0, 0] and list(t.cleared) == [1, 0, 0, 0]
    assert list(t.chance) == [1, 1, 0, .75] and list(t.banned) == [0, 0, 1, 0]
    assert (t.before_start == 1).all()  # all four were regulars before
    assert t.last_absence[1] == t.last_absence[2] == 2/8 and t.since_return[1] == 0 and t.since_return[4] == 1
    # Rivals for the same place: everybody else's form times his chance.
    assert t.rival_ready[1] == pytest.approx(1.75) and t.rival_out[1] == pytest.approx(1.25)
    soon, later = (for_round(t, {1: datetime(2027, 1, day, 15, tzinfo=timezone.utc)}) for day in (1, 5))
    assert soon.days_back[3] == pytest.approx(-.375) and later.days_back[3] == pytest.approx(3.625)
    assert soon.regular_back[3] == 0 and later.regular_back[3] == 1 and np.isnan(later.days_back[1]) and later.has_date[1] == 0


def test_a_match_missed_after_the_fifth_yellow_is_a_ban():
    rows = record(1, [90]*6+[0], cards=(0, 1, 2, 3, 5))+record(2, [90]*6+[0], cards=(0, 1, 5))
    assert list(status_table([player(1), player(2)], rows, NOW).served_ban) == [1, 0]


def test_declared_ready_changes_only_the_player_himself():
    players = [player(1, 'i', 0, 'Hamstring injury - Expected back 20 Jan', 5), player(2)]
    t = for_round(status_table(players, record(1, [90]*6+[0])+record(2, [90]*7), NOW), {1: NOW+timedelta(days=2)})
    ready = if_ready(t)
    assert ready.chance[1] == 1 and ready.explained[1] == 1 and ready.has_date[1] == 0 and ready.regular_out[1] == 0
    assert ready.loc[2].drop('back').equals(t.loc[2].drop('back')) and ready.rival_out[2] == t.rival_out[2] == 1


def test_the_stored_model_is_plain_numbers_and_names_its_seasons():
    with np.load(model_v5.FILE, allow_pickle=False) as saved:
        info = json.loads(str(saved['info']))
        assert all(saved[k].dtype.kind in 'fiU' for k in saved.files)
    assert info['notes']['trained_on'] == ['2022-23', '2023-24', '2024-25', '2025-26']
    models = model_v5.trained()
    for name in model_v5.CHANCES:
        for ahead in range(model_v5.FURTHEST+1):
            extra = ahead > model_v5.SEPARATE  # the shared model also knows the distance
            assert len(models[f'{name}_{model_v5.distance(ahead)}']['line']['weights']) == len(SIGNALS)+1+extra


def saved_season(tmp_path, **changed):
    """A small finished season where everyone is ready, except the players in `changed`."""
    data = seasons.load_season(write_season(tmp_path), '2025-26')
    ready = dict(status='a', chance_of_playing_next_round=None, news='', news_added=None)
    data['status'] = {}
    for e in data['events']:
        at = datetime.fromisoformat(e['deadline_time'])-timedelta(hours=4)
        data['status'][e['id']] = at.isoformat(), {p['id']: dict(ready, **changed.get(f"p{p['id']}", {})) for p in data['players']}
    return data


def one_round(data, target=5, evolution=None, **more):
    return seasons.forecast(seasons.origin_view(data, 5), target, BaselineConfig(), draws=400, seed=1, evolution=evolution or settings(), **more)


def test_forecast_is_identical_when_the_future_is_rewritten(tmp_path):
    data = saved_season(tmp_path)
    changed = rewritten(data, 4)
    changed['status'] = {e: s if e <= 4 else (s[0], {i: dict(p, status='i', chance_of_playing_next_round=0.) for i, p in s[1].items()})
                         for e, s in data['status'].items()}
    for target in (4, 5):
        a, b = (seasons.forecast(seasons.origin_view(d, 4), target, BaselineConfig(), draws=200, seed=1, evolution=settings())
                for d in (data, changed))
        assert np.array_equal(a.points, b.points) and a.explanations[101]['role']['method'] == model_v5.VERSION


def test_status_from_after_the_deadline_is_refused(tmp_path):
    data = saved_season(tmp_path)
    deadline = next(e['deadline_time'] for e in data['events'] if e['id'] == 5)
    data['status'][5] = deadline, data['status'][5][1]
    with pytest.raises(ValueError, match='efter deadline'):
        seasons.origin_view(data, 5)


def test_an_injured_player_is_out_now_and_may_return_later(tmp_path):
    injured = dict(p101=dict(status='i', chance_of_playing_next_round=0., news='Knee injury', news_added='2025-08-20T10:00:00Z'))
    start = lambda sim: sim.parameters[101]['p_start']
    fit, hurt = saved_season(tmp_path/'a'), saved_season(tmp_path/'b', **injured)
    assert start(one_round(hurt)) < .1 < start(one_round(fit))
    assert one_round(hurt).explanations[101]['pre_injury_start'] > .3  # what a manual assumption builds on
    # v4 keeps him at zero in every round of the plan; v5 has learned that injuries end.
    last = max(e['id'] for e in hurt['events'])
    assert start(one_round(hurt, last, v4_settings())) == 0 < start(one_round(hurt, last))


def test_a_team_mates_injury_only_changes_playing_time(tmp_path):
    hurt = saved_season(tmp_path, p102=dict(status='i', chance_of_playing_next_round=0., news_added='2025-08-20T10:00:00Z'))
    a, b = one_round(hurt), one_round(hurt, evolution=v4_settings())
    assert a.parameters[101]['goals'] == b.parameters[101]['goals'] and a.parameters[101]['early_exit_minutes'] == b.parameters[101]['early_exit_minutes']


def test_players_who_left_or_have_a_short_record_use_fpls_percentage(tmp_path):
    from test_transfer_planner import context
    data = context()
    data['as_of_at'] = '2026-09-09T12:00:00Z'
    chosen = [p for p in data['players'] if p['status'] == 'a'][:2]
    chosen[0].update(status='u', chance_of_playing_next_round=0)
    chosen[1].update(status='d', chance_of_playing_next_round=50, news='Knock', news_added='2026-09-08T12:00:00Z')
    sim = simulate(data, 5, BaselineConfig(), draws=200, seed=1, evolution=settings())
    assert sim.parameters[chosen[0]['id']]['p_start'] == 0
    data['histories'] = [r for r in data['histories'] if r['player_id'] != chosen[1]['id']]
    e = simulate(data, 5, BaselineConfig(), draws=200, seed=1, evolution=settings()).explanations[chosen[1]['id']]
    assert e['role']['status'] == 'fallback' and e['p_start'] == pytest.approx(e['pre_injury_start']*.5)


def test_a_manual_assumption_still_decides():
    from test_transfer_planner import context
    data = context()
    data['as_of_at'] = '2026-09-09T12:00:00Z'
    target = next(p for p in data['players'] if p['status'] == 'a')
    target.update(status='i', chance_of_playing_next_round=0, news='Knee injury', news_added='2026-09-08T12:00:00Z')
    chance = lambda **k: simulate(data, 5, BaselineConfig(), draws=200, seed=1, evolution=settings(), **k)
    own = chance(availability_overrides={target['id']: .5})
    ready = own.explanations[target['id']]['pre_injury_start']
    assert own.parameters[target['id']]['p_start'] == pytest.approx(ready*.5) and chance().parameters[target['id']]['p_start'] < ready*.5


def test_earlier_models_get_the_percentages_the_app_gives_them():
    out, doubt = player(1, 'i', 0.), player(2, 'd', 75.)
    assert chance_of(player(3)) == 1 and chance_of(player(4, 's')) == 0
    assert seasons.app_factors([out, doubt, player(3)], later=False) == {1: 0., 2: .75}
    assert seasons.app_factors([out, doubt, player(3)], later=True) == {1: 0., 2: 1.}


def test_goals_and_bonus_come_from_v4():
    assert model_v5.Forecast.distributions is model_v4.Forecast.distributions
    assert set(k.split('_')[0] for k in model_v5.trained()) == {'start', 'sub', 'full'}

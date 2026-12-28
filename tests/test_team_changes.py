"""A transfer made on FPL is written into the saved team, and can be taken back."""
from datetime import datetime, timezone

import pytest

from fpl_model.my_team import validate_profile
from fpl_model.team_changes import at_current_prices, bank_after, made_since, register_transfer, undo_transfers
from test_my_team import profile
from test_prototype import players

NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)


def swap(team, pool):
    """Someone on the team, and a player in the same position who is not."""
    owned = {r['player_id'] for r in team['players']}
    clubs = {p['id']: p['team'] for p in pool}
    for sold in owned:
        kind = next(p['element_type'] for p in pool if p['id'] == sold)
        for p in pool:
            if p['id'] not in owned and p['element_type'] == kind and sum(clubs[i] == p['team'] for i in owned-{sold}) < 3:
                yield sold, p['id']
                break


def test_a_transfer_moves_money_and_uses_a_free_transfer_and_can_be_undone():
    team, pool = profile(), players()
    sold, bought = next(swap(team, pool))
    price = next(p['now_cost'] for p in pool if p['id'] == bought)
    after = register_transfer(team, pool, sold, bought, event=18, now=NOW)
    assert after['bank'] == bank_after(team, pool, sold, bought) == 10+40-price
    assert (after['free_transfers'], after['transfers_made']) == (0, 1)
    assert made_since(after, 18) == ([sold], [bought]) and made_since(after, 19) is None and made_since(team, 18) is None
    validate_profile(after, pool, season='2026-2027')
    assert undo_transfers(after) == team == profile()  # the saved team itself is not touched


def test_the_second_transfer_costs_points_and_keeps_the_team_from_before_the_first():
    team, pool = profile(), players()
    one = register_transfer(team, pool, *next(swap(team, pool)), event=18, now=NOW, bank=30)
    assert one['bank'] == 30 and one['pre_transfer_state']['existing_hits'] == 0
    two = register_transfer(one, pool, *next(swap(one, pool)), event=18, now=NOW, bank=0)
    assert two['pre_transfer_state']['existing_hits'] == 4 and two['transfers_made'] == 2 and two['free_transfers'] == 0
    assert undo_transfers(two) == team
    with pytest.raises(ValueError, match='anden runde'):
        register_transfer(one, pool, *next(swap(one, pool)), event=19, now=NOW, bank=0)


def test_impossible_transfers_are_refused():
    team, pool = profile(), players()
    sold, bought = next(swap(team, pool))
    kind = next(p['element_type'] for p in pool if p['id'] == sold)
    other = next(p['id'] for p in pool if p['element_type'] != kind and p['id'] not in {r['player_id'] for r in team['players']})
    for wrong in ((sold, other), (sold, sold), (bought, sold), (sold, 10**6)):
        with pytest.raises(ValueError):
            register_transfer(team, pool, *wrong, event=18, now=NOW)
    dear = [dict(p, now_cost=999) if p['id'] == bought else p for p in pool]
    with pytest.raises(ValueError, match='penge'):
        register_transfer(team, dear, sold, bought, event=18, now=NOW)


def test_a_price_fall_lowers_the_sale_and_keeps_the_team():
    team, pool = profile(), players()
    team = register_transfer(team, pool, *next(swap(team, pool)), event=18, now=NOW, bank=0)
    fallen = team['players'][0]['player_id']
    cheaper = [dict(p, now_cost=39) if p['id'] == fallen else p for p in pool]
    with pytest.raises(ValueError):
        validate_profile(team, cheaper, season='2026-2027')
    fixed = at_current_prices(team, cheaper)
    validate_profile(fixed, cheaper, season='2026-2027')
    assert [r['selling_price'] for r in fixed['players'] if r['player_id'] == fallen] == [39]
    assert at_current_prices(team, pool) == team

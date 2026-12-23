"""Bank, free transfers, chips and sale prices follow from public history or raise."""
import copy

import pytest

from fpl_model.public_economy import (check_bank, chip_inventory, derive_economy,
                                      free_transfers_after, purchase_prices, selling_price)


def week(event, made=0, cost=0, bank=0):
    return dict(event=event, event_transfers=made, event_transfers_cost=cost, bank=bank)


def trade(event, out, out_cost, into, in_cost, day):
    return dict(event=event, element_out=out, element_out_cost=out_cost, element_in=into,
                element_in_cost=in_cost, time=f'2026-09-{day:02d}T10:00:00Z')


def test_sale_price_keeps_half_the_rise_rounded_down_and_all_of_a_fall():
    assert [selling_price(50, n) for n in (50, 51, 52, 53, 47)] == [50, 50, 51, 51, 47]


def test_free_transfers_are_capped_and_kept_through_a_wildcard():
    weeks = [week(1), week(2), week(3, 9), week(4, 2), week(5, 1), week(6, 2, 4)]
    history = dict(current=weeks, chips=[dict(event=3, name='wildcard')])
    assert free_transfers_after(history) == 1
    assert free_transfers_after(dict(current=[week(e) for e in range(1, 12)])) == 5
    with pytest.raises(ValueError, match='GW6'):
        free_transfers_after(dict(history, current=weeks[:-1]+[week(6, 2, 0)]))
    with pytest.raises(ValueError, match='huller'):
        free_transfers_after(dict(current=[week(1), week(3)]))


def test_bank_must_reconcile_with_listed_trades():
    history = dict(current=[week(1, bank=5), week(2, 1, bank=8)])
    trades = [trade(2, 1, 60, 2, 57, 5)]
    check_bank(history, trades)
    history['current'][1]['bank'] = 9
    with pytest.raises(ValueError, match='GW2'):
        check_bank(history, trades)


def test_purchase_price_is_last_buy_or_season_start_and_ignores_free_hit():
    elements = [dict(id=i, now_cost=60, cost_change_start=4) for i in (1, 2, 3)]
    trades = [trade(2, 9, 50, 1, 55, 5), trade(3, 1, 57, 8, 50, 6), trade(4, 8, 50, 1, 58, 7),
              trade(5, 2, 60, 3, 60, 8)]
    chips = [dict(event=5, name='freehit')]
    assert purchase_prices([1, 2], trades, elements, chips) == {1: 58, 2: 56}


def test_economy_after_free_hit_uses_the_permanent_bank():
    history = dict(current=[week(1, bank=5), week(2, 6, bank=30)], chips=[dict(event=2, name='freehit')])
    result = derive_economy([1], history, [], [dict(id=1, now_cost=62, cost_change_start=2)])
    assert result['bank'] == 5 and result['free_transfers'] == 1
    assert result['selling_prices'] == {1: 61}
    assert result['chips']['remaining'] == ['wildcard', 'triple_captain', 'bench_boost']


def test_chip_inventory_is_valid_in_the_app():
    from fpl_model.chips import normalize_chip_inventory
    history = dict(current=[week(1), week(2)], chips=[dict(event=2, name='3xc')])
    inventory = chip_inventory(history, season='2026-2027', confirmed_at='2026-12-23T12:00:00Z')
    checked = normalize_chip_inventory(dict(season='2026-2027', chip_inventory=copy.deepcopy(inventory)))
    assert checked['halves']['first']['triple_captain']['used_event'] == 2
    assert checked['halves']['first']['bench_boost']['status'] == 'available'
    assert checked['entry_start_event'] == 1


def test_import_fills_the_draft_only_when_the_history_reconciles(tmp_path):
    import json
    from test_fpl_api import NOW, response, session_for
    from test_team_import import payloads
    from fpl_model.my_team import validate_profile
    from fpl_model.team_import import capture_team, make_draft
    boot, entry, picks = payloads()
    for p in boot['elements']:
        p['cost_change_start'] = 0
    history = dict(current=[week(4, bank=7), week(5, bank=7)], chips=[])
    data = dict(players=boot['elements'], events=boot['events'], season='2026-2027')

    def run(name, public):
        session = session_for(*(response(json.dumps(x).encode()) for x in (boot, entry, picks, public, [])))
        return capture_team('3533723', tmp_path/name, session=session, clock=lambda: NOW, with_economy=True)

    draft = make_draft(run('ok', history), data)
    assert (draft['bank'], draft['free_transfers'], draft['transfers_made']) == (7, 2, 0)
    assert draft['price_estimate_ids'] == []
    validate_profile(draft, data['players'], season='2026-2027')
    broken = run('bad', dict(history, current=[week(4, bank=7), week(5, bank=99)]))
    assert broken['economy'] is None and 'GW5' in broken['economy_error']
    assert make_draft(broken, data)['bank'] is None

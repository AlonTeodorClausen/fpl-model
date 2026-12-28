"""Transfers the user has already made on FPL, written into the saved team.

FPL only publishes a team at each deadline, so the autopilot cannot see a transfer
made since. The team as it was before the round's first transfer is kept in
`pre_transfer_state`, which a Wildcard or Free Hit also needs.
"""
from copy import deepcopy

from fpl_model.my_team import validate_profile

HIT = 4


def register_transfer(profile, players, sold, bought, *, event, now, bank=None):
    """The team after one transfer. `bank` in tenths replaces the calculated one if prices have moved since."""
    pool = {p['id']: p for p in players}
    owned = {r['player_id']: r['selling_price'] for r in profile['players']}
    if sold not in owned or bought in owned or bought not in pool:
        raise ValueError('Vælg en spiller på dit hold og en, du ikke har.')
    if pool[sold]['element_type'] != pool[bought]['element_type']:
        raise ValueError('De to spillere skal have samme position.')
    left = bank_after(profile, players, sold, bought) if bank is None else bank
    if left < 0:
        raise ValueError('Der er ikke penge nok i banken til den transfer.')
    result = deepcopy(profile)
    if not profile['transfers_made']:
        result['pre_transfer_state'] = dict(
            event=event, bank=profile['bank'], free_transfers=profile['free_transfers'], existing_hits=0,
            players=deepcopy(profile['players']), confirmed_at=now.isoformat())
    elif (profile.get('pre_transfer_state') or {}).get('event') != event:
        raise ValueError('Holdet har transfers fra en anden runde. Hent det fra FPL igen først.')
    if not profile['free_transfers']:
        result['pre_transfer_state']['existing_hits'] += HIT
    result.update(bank=left, free_transfers=max(0, profile['free_transfers']-1), transfers_made=profile['transfers_made']+1,
                  players=[r for r in profile['players'] if r['player_id'] != sold]
                  + [dict(player_id=bought, selling_price=pool[bought]['now_cost'])])
    if 'price_estimate_ids' in result:
        result['price_estimate_ids'] = [i for i in result['price_estimate_ids'] if i != sold]
    validate_profile(result, players, season=profile['season'])
    return result


def bank_after(profile, players, sold, bought):
    price = next(p['now_cost'] for p in players if p['id'] == bought)
    return profile['bank']+next(r['selling_price'] for r in profile['players'] if r['player_id'] == sold)-price


def made_since(profile, event):
    """(sold, bought) since the last deadline, or None when nothing is written down for this round."""
    state = profile.get('pre_transfer_state')
    if not state or state['event'] != event or not profile['transfers_made']:
        return None
    before, now = ({r['player_id'] for r in p['players']} for p in (state, profile))
    return sorted(before-now), sorted(now-before)


def undo_transfers(profile):
    """The team as it was before the round's first transfer."""
    result = deepcopy(profile)
    state = result.pop('pre_transfer_state')
    result.update(players=state['players'], bank=state['bank'], free_transfers=state['free_transfers'], transfers_made=0)
    return result


def at_current_prices(profile, players):
    """A player whose price has fallen sells for the new price. Without this the whole saved team would be refused."""
    price = {p['id']: p['now_cost'] for p in players}
    result = deepcopy(profile)
    for part in (result, result.get('pre_transfer_state') or {}):
        for row in part.get('players', []):
            row['selling_price'] = min(row['selling_price'], price.get(row['player_id'], row['selling_price']))
    return result

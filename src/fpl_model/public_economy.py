"""Derive bank, free transfers, chips and selling prices from public FPL history.

FPL does not publish these numbers directly, but the public entry history
(transfers, hits, bank and chips per GW) and transfer list (price of every
purchase) determine them by the game's own rules. The derivation is checked
against the published bank and hits; any mismatch raises instead of guessing.

Everything describes the state right after the latest passed deadline.
Transfers made since then are not public, so callers must say that they are
assumed to be zero.
"""
from fpl_model.label_contracts import utc

MAX_FREE_TRANSFERS = 5
REBUILD_CHIPS = ('wildcard', 'freehit')
CHIP_NAMES = {'wildcard': 'wildcard', 'freehit': 'free_hit', '3xc': 'triple_captain',
              'bboost': 'bench_boost'}
FIRST_HALF_LAST_EVENT = 19


def selling_price(bought, now):
    """Half of any rise, rounded down to £0.1m; a fall is passed on in full."""
    return now if now <= bought else bought+(now-bought)//2


def free_transfers_after(history):
    """Free transfers for the GW after the latest one in the public history.

    One is earned per GW up to five. Wildcard and Free Hit keep what was saved.
    Replayed hits must equal the published transfer cost in every GW.
    """
    weeks = sorted(history['current'], key=lambda r: r['event'])
    if not weeks:
        raise ValueError('Ingen offentlig rundehistorik endnu.')
    if [w['event'] for w in weeks] != list(range(weeks[0]['event'], weeks[-1]['event']+1)):
        raise ValueError('Den offentlige rundehistorik har huller.')
    chips = {c['event']: c['name'] for c in history.get('chips', [])}
    free = None
    for week in weeks:
        event, made, cost = week['event'], week['event_transfers'], week['event_transfers_cost']
        if free is None:
            free = 1  # The first squad is free; one transfer is available for the next GW.
            continue
        if chips.get(event) in REBUILD_CHIPS:
            continue
        hits = 4*max(0, made-free)
        if hits != cost:
            raise ValueError(f'Gratis transfers kan ikke beregnes: GW{event} har {cost} pointfradrag, '
                             f'men reglerne giver {hits}.')
        free = min(MAX_FREE_TRANSFERS, max(0, free-made)+1)
    return free


def purchase_prices(squad_ids, transfers, elements, chips=()):
    """What the owner paid for each current player.

    A player never bought in the transfer list was in the first squad and cost
    the season's start price. Free Hit purchases are temporary and skipped.
    """
    temporary = {c['event'] for c in chips if c['name'] == 'freehit'}
    pool = {e['id']: e for e in elements}
    bought = {}
    for row in sorted(transfers, key=lambda r: utc(r['time'])):
        if row['event'] in temporary:
            continue
        bought.pop(row['element_out'], None)
        bought[row['element_in']] = row['element_in_cost']
    return {i: bought.get(i, pool[i]['now_cost']-pool[i]['cost_change_start']) for i in squad_ids}


def check_bank(history, transfers):
    """Every published bank must follow from the previous one and the listed trades."""
    weeks = sorted(history['current'], key=lambda r: r['event'])
    temporary = {c['event'] for c in history.get('chips', []) if c['name'] == 'freehit'}
    for before, week in zip(weeks, weeks[1:]):
        if week['event'] in temporary or before['event'] in temporary:
            continue
        rows = [t for t in transfers if t['event'] == week['event']]
        expected = before['bank']+sum(t['element_out_cost']-t['element_in_cost'] for t in rows)
        if expected != week['bank']:
            raise ValueError(f'Banken i GW{week["event"]} passer ikke med de offentlige transfers '
                             f'({expected/10:.1f} mod {week["bank"]/10:.1f}).')


def chip_status(history, *, next_event):
    """Used chips per half-season set; every other chip of the set is available."""
    used = {'first': {}, 'second': {}}
    for chip in history.get('chips', []):
        name = CHIP_NAMES.get(chip['name'])
        if name is None:
            raise ValueError(f'Ukendt chip i den offentlige historik: {chip["name"]}')
        used['first' if chip['event'] <= FIRST_HALF_LAST_EVENT else 'second'][name] = chip['event']
    half = 'first' if next_event <= FIRST_HALF_LAST_EVENT else 'second'
    return dict(used=used, half=half,
                remaining=[c for c in CHIP_NAMES.values() if c not in used[half]],
                last_event=FIRST_HALF_LAST_EVENT if half == 'first' else 38)


def chip_inventory(history, *, season, confirmed_at):
    """The app's chip inventory, filled from the public list of played chips."""
    used = chip_status(history, next_event=1)['used']
    halves = {half: {name: dict(status='used' if name in used[half] else 'available',
                                used_event=used[half].get(name), source='public_history',
                                confirmed_at=confirmed_at) for name in CHIP_NAMES.values()}
              for half in ('first', 'second')}
    return dict(version=1, season=season, active_chip=None, halves=halves,
                entry_start_event=min(r['event'] for r in history['current']))


def derive_economy(squad_ids, history, transfers, elements):
    """Verified public economy after the latest deadline; money in £0.1m."""
    check_bank(history, transfers)
    latest = max(history['current'], key=lambda r: r['event'])
    # A Free Hit squad and its bank are undone after the GW.
    temporary = {c['event'] for c in history.get('chips', []) if c['name'] == 'freehit'}
    permanent = max((r for r in history['current'] if r['event'] not in temporary),
                    key=lambda r: r['event'])
    pool = {e['id']: e for e in elements}
    paid = purchase_prices(squad_ids, transfers, elements, history.get('chips', []))
    return dict(event=latest['event'], bank=permanent['bank'],
                free_transfers=free_transfers_after(history),
                purchase_prices=paid,
                selling_prices={i: selling_price(paid[i], pool[i]['now_cost']) for i in squad_ids},
                chips=chip_status(history, next_event=latest['event']+1))

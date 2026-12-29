"""Justér: write in a transfer already made on FPL, and ask for new advice with one's own wishes.

The advice is calculated exactly like the autopilot's and is shown on Mit hold. The full
planner with every setting is still there as `?vis=planlaeg`.
"""
from datetime import datetime, timezone
from html import escape

import streamlit as st

from fpl_model.autopilot import (DRAWS, HORIZON, MAX_PER_GW, MAX_TOTAL, SEARCH_SECONDS, SEASON, SEED, count_played, current_team,
                                 saved_entry_id)
from fpl_model.chips import CHIPS, LABELS, normalize_chip_inventory
from fpl_model.data_sources.fpl_api import FPLSourceError
from fpl_model.io import SnapshotError
from fpl_model.label_contracts import utc
from fpl_model.my_team import load_profile, money, save_profile, validate_profile
from fpl_model.team_changes import at_current_prices, bank_after, made_since, register_transfer, undo_transfers
from fpl_model.team_import import capture_team, make_draft
from fpl_model.ui.home import _join, official_data
from fpl_model.ui.navigation import close_tool, open_tool
from fpl_model.ui.presentation import da, friendly_time, readiness_message

HITS_TOTAL = 8  # transfers in the plan when extra ones may cost points, as in the test (notes/points_hits.md)
LINES = {1: 'Målmænd', 2: 'Forsvar', 3: 'Midtbane', 4: 'Angreb'}
PROBLEMS = (FPLSourceError, SnapshotError, OSError, ValueError, KeyError, RuntimeError)


def team_html(profile, players, event):
    """The saved team in one box: money, transfers, chips and the fifteen names."""
    pool = {p['id']: p for p in players}
    rows = normalize_chip_inventory(profile)['halves']['first' if event <= 19 else 'second']
    chips = [LABELS[c] for c in CHIPS if rows[c]['status'] == 'available']
    facts = [('I banken', f"£{da(profile['bank']/10)}m"), ('Gratis transfers', profile['free_transfers']), ('Chips tilbage', _join(chips) if chips else 'Ingen')]
    names = {p: ', '.join(pool[r['player_id']]['web_name'] for r in profile['players'] if pool[r['player_id']]['element_type'] == p) for p in LINES}
    return ('<section class="adjust-team"><dl>'+''.join(f'<div><dt>{k}</dt><dd>{escape(str(v))}</dd></div>' for k, v in facts)
            + '</dl><ul>'+''.join(f'<li><span>{LINES[p]}</span>{escape(names[p])}</li>' for p in LINES)+'</ul></section>')


def fetch_team(root, data, value):
    """The team as FPL published it at the last deadline, with bank, transfers and chips worked out."""
    imported = capture_team(value, root/'data/raw', with_economy=True)
    if not imported.get('economy'):
        raise ValueError('Bank og transfers kunne ikke regnes ud. Udfyld dem selv under Alle indstillinger.')
    profile = make_draft(imported, data)
    validate_profile(profile, data['players'], season=data['season'])
    save_profile(profile, root/'data/processed/my_team.json')


def team_from_fpl(root, data, entry_id, *, first):
    value = st.text_input('Hold-ID eller link fra FPL', value=str(entry_id or ''), placeholder='Fx 1234567', key='adjust_entry',
                          help='Tallet står i adressen på din pointside på FPL. Du skal ikke logge ind.')
    if not first:
        st.caption('Du får holdet, som det var ved sidste deadline. Transfers, du selv har skrevet ind, forsvinder.')
    if st.button('Hent holdet', type='primary' if first else 'secondary'):
        try:
            with st.spinner('Henter dit hold …'):
                fetch_team(root, data, value)
        except PROBLEMS as exc:
            return st.error(str(exc))
        st.session_state['adjust_done'] = 'Holdet er hentet.'
        st.rerun()


def transfer(root, data, profile, event):
    """One transfer the user has already made: who left, who came, and what is in the bank."""
    pool = {p['id']: p for p in data['players']}
    clubs = {t['id']: t.get('short_name', '?') for t in data['teams']}
    owned = [r['player_id'] for r in profile['players']]
    price = {r['player_id']: r['selling_price'] for r in profile['players']}
    path, now = root/'data/processed/my_team.json', datetime.now(timezone.utc)
    made = made_since(profile, event)
    if made:
        names = lambda ids: _join(pool[i]['web_name'] for i in ids)
        st.markdown(f'Skrevet ind før GW{event}: solgt **{names(made[0])}**, købt **{names(made[1])}**.' if made[0] else
                    f'Skrevet ind før GW{event}: transfers, der ophæver hinanden.')
        if st.button('Fortryd det, jeg har skrevet ind', icon=':material/undo:'):
            save_profile(undo_transfers(profile), path)
            st.rerun()
    left, middle, right = st.columns([2, 2, 1])
    sold = left.selectbox('Solgt', sorted(owned, key=lambda i: (pool[i]['element_type'], pool[i]['web_name'])), index=None, placeholder='Vælg spiller',
                          format_func=lambda i: f"{pool[i]['web_name']} · {clubs.get(pool[i]['team'], '?')} · £{da(price[i]/10)}m")
    options = sorted((i for i, p in pool.items() if sold and p['element_type'] == pool[sold]['element_type'] and i not in owned),
                     key=lambda i: (-pool[i]['now_cost'], pool[i]['web_name']))
    bought = middle.selectbox('Købt', options, index=None, placeholder='Vælg spiller' if sold else 'Vælg først, hvem du solgte', disabled=not sold,
                              format_func=lambda i: f"{pool[i]['web_name']} · {clubs.get(pool[i]['team'], '?')} · £{da(pool[i]['now_cost']/10)}m")
    bank = right.number_input('Bank nu (£m)', min_value=0., step=.1, format='%.1f', disabled=not bought,
                              value=max(0, bank_after(profile, data['players'], sold, bought))/10 if sold and bought else None,
                              key=f'adjust_bank_{sold}_{bought}', help='Regnet ud fra dagens priser. Ret tallet, hvis FPL viser noget andet.')
    if st.button('Gem transfer', disabled=not (sold and bought)):
        try:
            save_profile(register_transfer(profile, data['players'], sold, bought, event=event, now=now, bank=money(round(bank, 1))), path)
        except ValueError as exc:
            return st.error(str(exc))
        st.session_state['adjust_done'] = f"{pool[bought]['web_name']} er købt for {pool[sold]['web_name']}. Beregn et nyt råd, så det passer til holdet."
        st.rerun()


def newest_data(root, line):
    """Fetch prices, injuries and results first. Data already here is used if FPL does not answer."""
    from fpl_model.prototype_data import snapshot_paths
    from fpl_model.quick_refresh import refresh_official_data

    def progress(row):
        if row['stage'] == 'player':
            line.write(f"Henter spillernes kampe: {row['completed']} af {row['total']} …")

    line.write('Henter priser, skader og resultater …')
    raw = root/'data/raw'
    try:
        refresh_official_data(raw, season=SEASON, known_paths=snapshot_paths(raw), progress=progress)
    except (FPLSourceError, SnapshotError, OSError, ValueError):
        st.session_state['home_note'] = 'FPL svarede ikke, så rådet er regnet på de data, der allerede var hentet.'
    return official_data(root)


def advise(root, *, locked=(), excluded=(), hits=False, progress=lambda text: None, data=None):
    """The autopilot's calculation for the advice model, and with odds when the user has chosen them."""
    from fpl_model.chip_planner import plan_chips
    from fpl_model.market_blend import latest_market
    from fpl_model.model_evolution import model_v4
    from fpl_model.models.baseline import BaselineConfig
    from fpl_model.preferences import use_odds
    from fpl_model.readiness import assess_deadline_readiness
    from fpl_model.sequence_planner import compare_sequences
    from fpl_model.transfer_planner import forecast_bundle, save_report
    now, data = datetime.now(timezone.utc), dict(data or official_data(root))
    count_played(data)
    readiness = assess_deadline_readiness(data, now)
    if readiness['new_forecast_status'] != 'ready':
        raise ValueError(f"Data er ikke komplette: {readiness_message(readiness['reasons'] or readiness['limited_reasons'])}. Prøv igen om lidt.")
    entry_id = saved_entry_id(root)
    profile = current_team(root, data, entry_id, now)[0] if entry_id else load_profile(root/'data/processed/my_team.json')
    validate_profile(profile, data['players'], season=data['season'])
    events = sorted(e['id'] for e in data['events'] if utc(e['deadline_time']) > now)[:HORIZON]
    market = latest_market(root/'data/raw', data, events[0], now) if use_odds(root) else None
    owned = {r['player_id'] for r in profile['players']}
    reports = []
    for odds in ((None, market) if market else (None,)):
        with_odds = ' med odds' if odds else ''
        progress(f'Regner på kampene i GW{events[0]}–{events[-1]}{with_odds} …')
        bundle = forecast_bundle(data, events, BaselineConfig(), origin_at=now.isoformat(), cache_root=root/'artifacts/transfer_forecasts',
                                 draws=DRAWS, seed=SEED, availability_policy='short_doubt_next_gw', evolution=model_v4(), market=odds)
        progress(f'Sammenligner transfers og chips{with_odds} …')
        limits = dict(max_per_gw=MAX_PER_GW, max_total=MAX_TOTAL, time_limit=SEARCH_SECONDS)
        chips = plan_chips(bundle, profile, **limits)
        report = compare_sequences(bundle, profile, allow_hits=hits, locked=[i for i in locked if i in owned], excluded=[i for i in excluded if i not in owned],
                                   chip_plan={int(e): c for e, c in chips['chosen']['chips'].items()} if chips else {},
                                   **dict(limits, max_total=HITS_TOTAL if hits else MAX_TOTAL))
        if chips:
            report['chip_advice'] = chips
        report['input_readiness'] = dict(readiness, explicitly_accepted=False)
        save_report(report, root/'artifacts/transfers')
        reports.append(report)
    return reports


def wishes(root, data, profile):
    pool = {p['id']: p for p in data['players']}
    clubs = {t['id']: t.get('short_name', '?') for t in data['teams']}
    owned = [r['player_id'] for r in profile['players']]
    pick = dict(format_func=lambda i: f"{pool[i]['web_name']} · {clubs.get(pool[i]['team'], '?')}", placeholder='Vælg spillere',
                filter_mode='contains', select_all=False)
    left, right = st.columns(2)
    locked = left.multiselect('Må ikke sælges', sorted(owned, key=lambda i: pool[i]['web_name']), **pick)
    excluded = right.multiselect('Må ikke købes', sorted((i for i in pool if i not in owned), key=lambda i: (-pool[i]['now_cost'], pool[i]['web_name'])), **pick)
    hits = st.toggle('Ekstra transfers må koste 4 point', value=False)
    if hits:
        st.caption('I testen gav det 27–51 point mere i tre hele sæsoner, men 15 mindre i den halve sæson, der ikke var brugt før. '
                   'Gevinsten kom mest fra få runder. Derfor er det slået fra i rådet.')
    if not st.button('Beregn nyt råd', type='primary'):
        return
    with st.status('Regner på et nyt råd. Det tager et par minutter …', expanded=True) as status:
        line = st.empty()
        try:
            advise(root, locked=locked, excluded=excluded, hits=hits, progress=line.write, data=newest_data(root, line))
        except PROBLEMS as exc:
            status.update(label='Rådet kunne ikke beregnes', state='error')
            return line.write(str(exc))
        status.update(label='Rådet er klar', state='complete')
    close_tool()
    st.rerun()


def fetch_data(root, reason):
    st.warning(reason)
    if st.button('Hent data', type='primary'):
        try:
            newest_data(root, st.empty())
        except PROBLEMS as exc:
            return st.error(str(exc))
        st.rerun()


def render():
    from fpl_model.ui import my_team as base
    root, now = base.LOCAL_ROOT, datetime.now(timezone.utc)
    st.title('Justér', anchor=False)
    st.markdown('Autopiloten regner selv ud, hvad du skal gøre. Brug siden, hvis du allerede har lavet en transfer i FPL, eller vil have et nyt råd.')
    if done := st.session_state.pop('adjust_done', None):
        st.success(done)
    try:
        data = official_data(root)
    except PROBLEMS as exc:
        return fetch_data(root, str(exc))
    coming = sorted(e['id'] for e in data['events'] if utc(e['deadline_time']) > now)
    try:
        profile = at_current_prices(load_profile(root/'data/processed/my_team.json'), data['players'])
        validate_profile(profile, data['players'], season=data['season'])
    except (OSError, ValueError, KeyError):
        profile = None
    if not coming:
        return fetch_data(root, 'De hentede data har ingen kommende runde.')
    entry_id = saved_entry_id(root)
    st.subheader('Dit hold', anchor=False)
    if profile is None:
        st.markdown('Hent dit hold først. Bank, gratis transfers og chips regnes ud for dig.')
        team_from_fpl(root, data, entry_id, first=True)
    else:
        st.html(team_html(profile, data['players'], coming[0]))
        known, latest = (profile.get('import_provenance') or {}).get('event'), coming[0]-1
        old = known is not None and known < latest
        with st.expander('Hent holdet fra FPL igen', expanded=old):
            team_from_fpl(root, data, entry_id, first=False)
        st.subheader('Har du lavet en transfer i FPL?', anchor=False)
        if old:  # a transfer written into last round's team would be thrown away with it
            st.markdown(f'Holdet er fra GW{known}. Hent det igen, før du skriver en transfer ind.')
        else:
            st.markdown('FPL viser først dine transfers efter deadline. Skriv dem ind her, så rådet passer til dit rigtige hold.')
            transfer(root, data, profile, coming[0])
        st.subheader('Få et nyt råd', anchor=False)
        st.markdown(f"Nye tal bliver hentet først. De seneste er fra {friendly_time(data['as_of_at'])}. Det nye råd erstatter det på Mit hold, "
                    'og autopiloten regner videre uden dine ønsker ved næste kørsel.')
        wishes(root, data, profile)
    st.button('Alle indstillinger', on_click=open_tool, args=('planlaeg',), icon=':material/tune:', type='tertiary')

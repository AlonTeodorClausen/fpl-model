"""Lang plan: up to ten rounds, with and without a wildcard. Calculated only when the user asks.

The plan continues the one on Mit hold. The rounds after it are shown as a direction,
because their exact transfers change with almost every calculation.
"""
from datetime import datetime, timezone
from html import escape
import json
from math import ceil

import streamlit as st

from fpl_model import chip_options, long_plan
from fpl_model.chips import LABELS, REBUILDS
from fpl_model.io import SnapshotError
from fpl_model.label_contracts import utc
from fpl_model.my_team import load_profile
from fpl_model.preferences import use_odds
from fpl_model.saved_reports import advice_row, same_team
from fpl_model.ui.chip_art import EFFECT, art_html, banner_html, cards_html, halves, ideas_html, round_label, season_html
from fpl_model.ui.decision_summary import sequence_decision
from fpl_model.ui.documentation import pairs_html
from fpl_model.ui.home import POSITION, _empty, _join, advice_text, by_event, official_data, show_squad
from fpl_model.ui.presentation import da, friendly_time


def weekly_advice(root, event, profile):
    """The plan on Mit hold: its team for every round and its chips. None before it is made."""
    from fpl_model.ui import my_team as base
    files = [p for sub in ('transfers', 'forecast_reviews') for p in (root/'artifacts'/sub).glob('*/report.json')]
    reports, _ = base._checklist_inputs(str(root), tuple(sorted((str(p), p.stat().st_mtime_ns) for p in files)))
    row = advice_row(reports, event['id'], event['deadline_time'], use_odds(root))
    try:
        report = json.loads(row['path'].read_text()) if row else None
        if not report or not same_team(report, profile):
            return None
        steps = next(p for p in report['packages'] if p['plan_id'] == sequence_decision(report)['plan_id'])['steps']
        return dict(created_at=report['created_at'], event=steps[0]['event'], last_event=steps[-1]['event'], text=advice_text(report),
                    squads={str(s['event']): sorted(s['squad']) for s in steps}, chips={str(s['event']): s['chip'] for s in steps if s.get('chip')})
    except (OSError, ValueError, KeyError, StopIteration):
        return None


def card_html(report, later=None):
    """later: a suggested wildcard round after the ones the plan has tried."""
    heading, text = long_plan.verdict(report)
    if later and not report['use_wildcard']:
        text += f' Et godt bud er GW{later}, lige før en mulig dobbeltrunde.'
    best = long_plan.plan_for(report, report['best_wildcard']) if report['best_wildcard'] else None
    stats = [('Bedste runde', f"GW{best['wildcard']}"), ('Ventet gevinst', f"{da(best['gain'], 0, sign=True)} point"),
             ('Chance for gevinst', f"{best['p_beat']*100:.0f} %")] if best else []
    # Purple when the plan is to use it; otherwise the usual green, with the drawing beside the answer.
    css = '' if best is None else ' chip-play chip-wildcard' if report['use_wildcard'] else ' has-art chip-wildcard'
    return (f'<section class="home-card{css}" aria-label="Lang plan"><div class="home-when"><span>GW{report["events"][0]}–{report["events"][-1]}</span>'
            f'<span>Regnet {escape(friendly_time(report["created_at"]))}</span></div>{art_html() if best else ""}<h1>{escape(heading)}</h1><dl>'
            + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in stats)+f'</dl><p class="home-note">{escape(text)}</p></section>')


def order_ahead(report, advice):
    """(what to do now, the chips that are planned, who to build towards)."""
    first, near = report['events'][0], report['events'][:long_plan.NEAR]
    names = {r['player_id']: r['name'] for r in by_event(report['players_by_event'], first)}
    if advice:
        first = advice['event']
        now = f"{advice['text'][0].upper()+advice['text'][1:]}. Det er rådet fra Mit hold."
    else:
        now = 'Rådet kommer på Mit hold, når deadline nærmer sig. Vent med at handle til da.'
    chips = [(chip, f'GW{event} · Brug {LABELS[chip]}', EFFECT[chip]+(f' Chippen udløber efter GW{event}.' if int(event) in (19, 38) else ''))
             for event, chip in report['chips'].items() if int(event) > first]
    when = lambda r: f"GW{r['first']}" if r['first'] == r['last'] else f"GW{r['first']}–{r['last']}"
    line = lambda found: ', '.join(f"{names[r['player_id']]} ({when(r)}{', men købes tilbage senere' if r['back'] else ''})" for r in found) or 'Ingen går igen i de fleste planer. Vent med at lægge dig fast.'
    bought, sold = long_plan.direction(report)
    until = f'til og med GW{near[-1]}'
    return (f'Nu · GW{first}', now), chips, [(f'Byg hen imod, {until}', line(bought)), (f'På vej ud, {until}', line(sold))]


def now_html(now, chips):
    """What to do now, and beside it each chip that is planned."""
    return (f'<div class="plan-now"><div class="plan-tile"><strong>{escape(now[0])}</strong><p>{escape(now[1])}</p></div>'
            + ''.join(banner_html(*c) for c in chips)+'</div>')


def show_chips(data, profile, event, report, found, picks):
    """The old chips as cards, and good rounds for the ones from GW20 on."""
    st.subheader('Dine chips', anchor=False)
    for title, cards in halves(profile, event, (report or {}).get('chips', {})):
        if not title.startswith('Fra') or not found:
            states = {state for _, state, _ in cards}
            note = 'Bruger du dem ikke i tide, mister du dem.' if states & {'ready', 'planned'} else 'Alle er brugt.'
            st.html(f'<div class="chip-half"><h3>{escape(title)}</h3><p>{escape(note)}</p>{cards_html(cards, title)}</div>')
            continue
        first = max(event, chip_options.FIRST)
        spent = [c for c in cards if c[0] not in found]
        st.html(f'<div class="chip-half"><h3>{escape(title)}: gode muligheder</h3><p>Et udgangspunkt, ikke en fast plan. '
                'Runderne bliver først sikre, når cupkampene er spillet, og FPL flytter ligakampene.</p>'
                + season_html(picks, chip_options.special_rounds(data, first), first)+ideas_html(found, picks)
                + (cards_html(spent, title) if spent else '')+'</div>')


def moves(plan, names):
    """One line per round with a change."""
    lines = []
    for s in plan['steps']:
        if s.get('chip') == 'free_hit':
            lines.append(f"- **GW{s['event']} · Free Hit:** et nyt hold i én runde")
        elif s['in']:
            text = f"sælg {_join(names[i] for i in s['out'])}, køb {_join(names[i] for i in s['in'])}"
            lines.append(f"- **GW{s['event']}{' · Wildcard' if s.get('chip') else ''}:** {text}")
    return lines or ['- Ingen transfers.']


def show(report, data, profile, advice, event):
    now, chips, ahead = order_ahead(report, advice)
    st.html(now_html(now, chips))
    found = chip_options.options(data, profile, event, report)
    picks = chip_options.starting_point(found)
    later = picks.get('wildcard', (0,))[0]
    st.html(card_html(report, later if later > report['events'][-1] else None))
    st.html(pairs_html(ahead))
    count = len(report['plans'])
    if count > 1:
        st.caption(f'Navnene går igen i mindst {ceil(long_plan.OFTEN*count)} af {count} planer, uanset hvornår du bruger dit Wildcard. Parentesen viser hvornår.')
    show_chips(data, profile, event, report, found, picks)
    st.subheader('Holdet runde for runde', anchor=False)
    until = max(map(int, report['squads']), default=None)
    st.caption((f'Til og med GW{until} er det planen fra Mit hold, medmindre du bruger dit Wildcard før. Runderne efter' if until else 'Runderne')
               + ' er et eksempel. Andre planer er næsten lige så gode, så de præcise skift ændrer sig, næsten hver gang der regnes.')
    names = {r['player_id']: r['name'] for r in by_event(report['players_by_event'], report['events'][0])}
    choices = [f'{_join(names[i] for i in report["choices"][key])} {text}' for key, text in
               (('wanted', 'skal være med i Wildcard-holdet'), ('excluded', 'må ikke købes')) if report['choices'][key]]
    if choices:
        st.caption(f"Dine valg: {'; '.join(choices)}.")
    options = [p['wildcard'] for p in report['plans']]
    label = lambda e: 'Uden Wildcard' if e is None else f"Wildcard GW{e} · {da(round(long_plan.plan_for(report, e)['gain'])+0., 0, sign=True)}"
    # Streamlit reads None as "nothing chosen", so the plan without a wildcard is number 0.
    position = st.segmented_control('Vis planen', range(len(options)), format_func=lambda k: label(options[k]), required=True,
                                    default=options.index(report['best_wildcard']) if report['use_wildcard'] else options.index(None),
                                    key=f"long_option_{report['created_at']}") if len(options) > 1 else 0
    plan = report['plans'][position]
    weeks = report['events']
    start = plan['wildcard'] or (20 if 20 in weeks else weeks[0])
    used = {s['event']: s['chip'] for s in plan['steps'] if s.get('chip')}
    shown = st.segmented_control('Runde', weeks, default=start, format_func=lambda e: round_label(e, used.get(e)), required=True,
                                 key=f"long_week_{report['created_at']}_{position}", label_visibility='collapsed')
    step = next(s for s in plan['steps'] if s['event'] == shown)
    text = (f"{step['count']} nye spillere uden pointfradrag. £{da(step['bank_after']/10)}m i banken bagefter."
            if step.get('chip') == 'wildcard' else None)
    if step.get('chip') in REBUILDS:
        pass  # the banner on the pitch says it
    elif step['in']:
        st.caption(f"I denne plan: sælg {_join(names[i] for i in step['out'])}, køb {_join(names[i] for i in step['in'])}.")
    else:
        st.caption('Ingen transfer planlagt i denne runde.')
    show_squad(data, report['players_by_event'], weeks, shown, by_event(plan['lineups'], shown), chip=step.get('chip'), chip_text=text,
               new=() if step.get('chip') == 'free_hit' else step['in'])
    with st.expander('Alle skift i planen'):
        st.markdown('\n'.join(moves(plan, names)))


def facts():
    return (('Hvornår bliver chiprunderne sikre?', 'Ligacuppens finalister er fundet i begyndelsen af februar og FA Cuppens semifinalister i begyndelsen af april. '
             'Siden følger FPL’s kampprogram, så en runde bliver bekræftet her, når kampene er flyttet.'),
            ('Kun næste runde er et råd', 'Følg Mit hold uge for uge. Resten er en retning, som skal regnes om, når der kommer nyt.'),
            ('Kun chippene er nye i GW20', 'Hold, bank og gratis transfers fortsætter uændret. Du får fire nye chips, som skal bruges senest i GW38.'),
            ('Skadede kommer med igen', 'Planen bruger FPL’s egne datoer. De flytter sig ofte, og modellen er stadig for forsigtig med spillere, der lige er vendt tilbage. '
             'Tror du mere på en af dem, så vælg spilleren under Skal være med.'))


def calculate(root, data, profile, advice, rounds, wildcard, wanted, excluded):
    now = datetime.now(timezone.utc)
    with st.status('Regner på planen. Det tager cirka to minutter …', expanded=True) as status:
        line = st.empty()
        try:
            ready = long_plan.ready(data, now)
            bundle = long_plan.forecast(root, ready, long_plan.coming(ready, rounds, now), now,
                                        progress=lambda text: line.write(text.replace('Prognoser og fælles evalueringsscenarier for', 'Prognose for')))
            line.write('Prøver holdet uden Wildcard og med Wildcard i hver runde …')
            report = long_plan.make_plan(bundle, profile, advice=advice, rounds=wildcard and [wildcard], wanted=wanted, excluded=excluded)
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            status.update(label='Planen kunne ikke beregnes', state='error')
            line.write(str(exc))
            return
        long_plan.save_plan(root, report)
        status.update(label='Planen er klar', state='complete')
    if wildcard and str(wildcard) in report['failed']:
        st.session_state['long_failed'] = f"Der findes ikke et lovligt Wildcard-hold i GW{wildcard} med de valgte spillere."
    st.rerun()


def settings(root, data, profile, advice, events, first):
    """The choices behind a new plan."""
    prices = {p['id']: p for p in data['players']}
    clubs = {t['id']: t.get('short_name', '?') for t in data['teams']}
    name = lambda i: f"{prices[i]['web_name']} · {clubs.get(prices[i]['team'], '?')} · {POSITION[prices[i]['element_type']]} · £{da(prices[i]['now_cost']/10)}m"
    order = sorted(prices, key=lambda i: (-(prices[i].get('now_cost') or 0), prices[i]['web_name']))
    possible = long_plan.wildcard_options(profile, events, advice)
    left, right = st.columns(2)
    choices = [n for n in long_plan.ROUNDS if n <= len(events)] or [len(events)]
    rounds = left.selectbox('Hvor mange runder frem?', choices, index=len(choices)-1, format_func=lambda n: f'{n} runder (GW{events[0]}–{events[n-1]})')
    # A shorter plan has fewer rounds where a wildcard can pay off.
    possible = [e for e in possible if e in long_plan.wildcard_options(profile, events[:rounds], advice)]
    wildcard = right.selectbox('Wildcard', [None, *possible], format_func=lambda e: 'Prøv alle runder' if e is None else f'Kun GW{e}') if possible else None
    left, right = st.columns(2)  # a new row, so the order is the same on a phone
    # Enter takes one player; Streamlit's own default is to take every name that looks alike.
    pick = dict(format_func=name, placeholder='Vælg spillere', filter_mode='contains', select_all=False)
    wanted = left.multiselect('Skal være med i Wildcard-holdet', order, max_selections=8, **pick) if possible else []
    excluded = right.multiselect('Må ikke købes', [i for i in order if i not in {p['player_id'] for p in profile['players']}], **pick)
    if st.button('Lav planen' if first else 'Lav en ny plan', type='primary' if first else 'secondary'):
        if set(wanted) & set(excluded):
            return st.error('En spiller kan ikke både skulle være med og ikke måtte købes.')
        calculate(root, data, profile, advice, rounds, wildcard, wanted, excluded)


def render():
    from fpl_model.ui import my_team as base
    root, now = base.LOCAL_ROOT, datetime.now(timezone.utc)
    st.title('Lang plan', anchor=False)
    st.markdown('Hvem skal du bygge hen imod, og er det tid til dit Wildcard? Planen fortsætter der, hvor Mit hold slutter. '
                'Kun næste runde er et råd. Resten er en retning.')
    try:
        data = official_data(root)
        profile = load_profile(root/'data/processed/my_team.json')
    except (SnapshotError, OSError, ValueError, KeyError):
        return _empty('Hent data og dit hold først', 'Det gør du på Justér.')
    events = long_plan.coming(data, long_plan.MAX_ROUNDS, now)
    if not events:
        return _empty('Sæsonen er slut', 'Der er ingen kommende runder i kampprogrammet.')
    advice = weekly_advice(root, next(e for e in data['events'] if e['id'] == events[0]), profile)
    report = long_plan.latest_plan(root)
    if message := st.session_state.pop('long_failed', None):
        st.error(message)
    if report:
        news = advice and long_plan.changed(report, advice)
        old = (f"Planen er lavet før GW{report['events'][0]}." if utc(report['deadlines'][str(report['events'][0])]) <= now else
               'Dit hold er ændret, siden planen blev lavet.' if not same_team(report, profile) else
               'Rådet på Mit hold er ændret, siden planen blev lavet. Følg Mit hold.' if news == 'now' else
               'Mit hold har en nyere plan for de næste runder.' if news else None)
        if old:
            st.warning(f'{old} Planen herunder passer derfor ikke længere.')
            if st.button('Opdatér planen', type='primary'):
                mine = report['choices']
                calculate(root, data, profile, advice, len(report['events']), mine['rounds'] and mine['rounds'][0], mine['wanted'], mine['excluded'])
        elif advice and not report['squads']:
            st.info('Planen starter ikke med rådet fra Mit hold, fordi du har fravalgt en af spillerne, eller fordi priserne er ændret. Følg Mit hold til næste runde.')
        show(report, data, profile, advice, events[0])
        st.subheader('Lav en ny plan', anchor=False)
    else:
        found = chip_options.options(data, profile, events[0])
        show_chips(data, profile, events[0], None, found, chip_options.starting_point(found))
    settings(root, data, profile, advice, events, first=not report)
    st.subheader('Godt at vide', anchor=False)
    st.html(pairs_html(facts()))

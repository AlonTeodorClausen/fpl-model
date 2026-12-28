"""Lang plan: up to ten rounds, with and without a wildcard. Calculated only when the user asks."""
from datetime import datetime, timezone
from html import escape

import streamlit as st

from fpl_model import long_plan
from fpl_model.chips import LABELS, normalize_chip_inventory
from fpl_model.io import SnapshotError
from fpl_model.label_contracts import utc
from fpl_model.my_team import load_profile
from fpl_model.saved_reports import same_team
from fpl_model.ui.documentation import pairs_html
from fpl_model.ui.home import POSITION, _empty, _join, by_event, official_data, show_squad
from fpl_model.ui.presentation import da, friendly_time


def card_html(report):
    heading, text = long_plan.verdict(report)
    best = long_plan.plan_for(report, report['best_wildcard']) if report['best_wildcard'] else None
    stats = [('Bedste runde', f"GW{best['wildcard']}"), ('Ventet gevinst', f"{da(best['gain'], 0, sign=True)} point"),
             ('Chance for gevinst', f"{best['p_beat']*100:.0f} %")] if best else []
    return (f'<section class="home-card" aria-label="Lang plan"><div class="home-when"><span>GW{report["events"][0]}–{report["events"][-1]}</span>'
            f'<span>Regnet {escape(friendly_time(report["created_at"]))}</span></div><h1>{escape(heading)}</h1><dl>'
            + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in stats)+f'</dl><p class="home-note">{escape(text)}</p></section>')


def moves(plan, names):
    """One line per round with a change."""
    lines = []
    for s in plan['steps']:
        if s['in']:
            text = f"sælg {_join(names[i] for i in s['out'])}, køb {_join(names[i] for i in s['in'])}"
            lines.append(f"- **GW{s['event']}{' · Wildcard' if s.get('chip') else ''}:** {text}")
    return lines or ['- Ingen transfers.']


def show(report, data):
    st.html(card_html(report))
    names = {r['player_id']: r['name'] for r in by_event(report['players_by_event'], report['events'][0])}
    choices = [f'{_join(names[i] for i in report["choices"][key])} {text}' for key, text in
               (('wanted', 'skal være med i Wildcard-holdet'), ('excluded', 'må ikke købes')) if report['choices'][key]]
    if choices:
        st.caption(f"Dine valg: {'; '.join(choices)}.")
    options = [p['wildcard'] for p in report['plans']]
    label = lambda e: 'Uden Wildcard' if e is None else f"Wildcard GW{e} · {da(long_plan.plan_for(report, e)['gain'], 0, sign=True)}"
    # Streamlit reads None as "nothing chosen", so the plan without a wildcard is number 0.
    position = st.segmented_control('Vis planen', range(len(options)), format_func=lambda k: label(options[k]), required=True,
                                    default=options.index(report['best_wildcard']) if report['use_wildcard'] else options.index(None),
                                    key=f"long_option_{report['created_at']}") if len(options) > 1 else 0
    plan = report['plans'][position]
    weeks = report['events']
    start = plan['wildcard'] or (20 if 20 in weeks else weeks[0])
    shown = st.segmented_control('Runde', weeks, default=start, format_func=lambda e: f'GW{e}', required=True,
                                 key=f"long_week_{report['created_at']}_{position}", label_visibility='collapsed')
    step = next(s for s in plan['steps'] if s['event'] == shown)
    if step.get('chip'):
        st.caption(f"Wildcard: {step['count']} nye spillere uden pointfradrag. £{da(step['bank_after']/10)}m i banken bagefter.")
    elif step['in']:
        st.caption(f"Planlagt: sælg {_join(names[i] for i in step['out'])}, køb {_join(names[i] for i in step['in'])}.")
    else:
        st.caption('Ingen transfer planlagt i denne runde.')
    show_squad(data, report['players_by_event'], weeks, shown, by_event(plan['lineups'], shown), new=step['in'])
    with st.expander('Alle skift i planen'):
        st.markdown('\n'.join(moves(plan, names)))


def facts(data, events, profile):
    after = [e['id'] for e in data['events'] if e['id'] >= events[0]]
    odd = long_plan.odd_rounds(data['fixtures'], after, clubs=len(data['teams']))
    chips = ('Fra GW20 har du fire nye: Wildcard, Free Hit, Bench Boost og Triple Captain. De skal bruges senest i GW38. '
             'Hold, bank og gratis transfers fortsætter uændret.')
    double = (f"Kampprogrammet har nu runder, hvor nogle klubber spiller to gange eller slet ikke: {', '.join(f'GW{e}' for e in odd)}. Overvej dine chips der."
              if odd else 'Free Hit og Triple Captain er oftest bedst, når nogle klubber spiller to gange eller slet ikke. Der er ingen af de runder i kampprogrammet endnu.')
    old = [LABELS[n] for n, r in normalize_chip_inventory(profile)['halves']['first'].items() if r['status'] == 'available']
    if events[0] <= 19 and old:
        double += f" Dit gamle {_join(old)} udløber efter GW19 og er ikke med i den lange plan. Det holder Mit hold øje med."
    return (('Det nulstilles i GW20', chips), ('Gem de andre chips', double),
            ('Kun næste runde er et råd', 'Følg Mit hold uge for uge. Resten er en retning, som skal regnes om, når der kommer nyt.'),
            ('Skadede kommer med igen', 'Planen bruger FPL’s egne datoer. De flytter sig ofte, og modellen er stadig for forsigtig med spillere, der lige er vendt tilbage. '
             'Tror du mere på en af dem, så vælg spilleren under Skal være med.'))


def calculate(root, data, profile, rounds, wildcard, wanted, excluded):
    now = datetime.now(timezone.utc)
    with st.status('Regner på planen. Det tager cirka to minutter …', expanded=True) as status:
        line = st.empty()
        try:
            ready = long_plan.ready(data, now)
            bundle = long_plan.forecast(root, ready, long_plan.coming(ready, rounds, now), now,
                                        progress=lambda text: line.write(text.replace('Prognoser og fælles evalueringsscenarier for', 'Prognose for')))
            line.write('Prøver holdet uden Wildcard og med Wildcard i hver runde …')
            report = long_plan.make_plan(bundle, profile, rounds=wildcard and [wildcard], wanted=wanted, excluded=excluded)
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            status.update(label='Planen kunne ikke beregnes', state='error')
            line.write(str(exc))
            return
        long_plan.save_plan(root, report)
        status.update(label='Planen er klar', state='complete')
    if wildcard and str(wildcard) in report['failed']:
        st.session_state['long_failed'] = f"Der findes ikke et lovligt Wildcard-hold i GW{wildcard} med de valgte spillere."
    st.rerun()


def settings(root, data, profile, events, first):
    """The choices behind a new plan."""
    prices = {p['id']: p for p in data['players']}
    clubs = {t['id']: t.get('short_name', '?') for t in data['teams']}
    name = lambda i: f"{prices[i]['web_name']} · {clubs.get(prices[i]['team'], '?')} · {POSITION[prices[i]['element_type']]} · £{da(prices[i]['now_cost']/10)}m"
    order = sorted(prices, key=lambda i: (-(prices[i].get('now_cost') or 0), prices[i]['web_name']))
    possible = long_plan.wildcard_rounds(profile, events)
    left, right = st.columns(2)
    choices = [n for n in long_plan.ROUNDS if n <= len(events)] or [len(events)]
    rounds = left.selectbox('Hvor mange runder frem?', choices, index=len(choices)-1, format_func=lambda n: f'{n} runder (GW{events[0]}–{events[n-1]})')
    # A shorter plan has fewer rounds where a wildcard can pay off.
    possible = [e for e in possible if e in long_plan.wildcard_rounds(profile, events[:rounds])]
    wildcard = right.selectbox('Wildcard', [None, *possible], format_func=lambda e: 'Prøv alle runder' if e is None else f'Kun GW{e}') if possible else None
    left, right = st.columns(2)  # a new row, so the order is the same on a phone
    # Enter takes one player; Streamlit's own default is to take every name that looks alike.
    pick = dict(format_func=name, placeholder='Vælg spillere', filter_mode='contains', select_all=False)
    wanted = left.multiselect('Skal være med i Wildcard-holdet', order, max_selections=8, **pick) if possible else []
    excluded = right.multiselect('Må ikke købes', [i for i in order if i not in {p['player_id'] for p in profile['players']}], **pick)
    if st.button('Lav planen' if first else 'Lav en ny plan', type='primary' if first else 'secondary'):
        if set(wanted) & set(excluded):
            return st.error('En spiller kan ikke både skulle være med og ikke måtte købes.')
        calculate(root, data, profile, rounds, wildcard, wanted, excluded)


def render():
    from fpl_model.ui import my_team as base
    root, now = base.LOCAL_ROOT, datetime.now(timezone.utc)
    st.title('Lang plan', anchor=False)
    st.markdown('Hvilket hold skal du bygge hen imod, og er det tid til dit Wildcard? Planen ser op til 10 runder frem. '
                'Rådet på Mit hold ser stadig fire runder frem, for det gav lige så mange point i vores test.')
    try:
        data = official_data(root)
        profile = load_profile(root/'data/processed/my_team.json')
    except (SnapshotError, OSError, ValueError, KeyError):
        return _empty('Hent data og dit hold først', 'Det gør du på Justér.')
    events = long_plan.coming(data, long_plan.MAX_ROUNDS, now)
    if not events:
        return _empty('Sæsonen er slut', 'Der er ingen kommende runder i kampprogrammet.')
    report = long_plan.latest_plan(root)
    if message := st.session_state.pop('long_failed', None):
        st.error(message)
    if report:
        if utc(report['deadlines'][str(report['events'][0])]) <= now:
            st.warning(f"Planen er lavet før GW{report['events'][0]}. Lav en ny nederst på siden.")
        elif not same_team(report, profile):
            st.warning('Dit hold er ændret, siden planen blev lavet. Lav en ny nederst på siden.')
        show(report, data)
        st.subheader('Lav en ny plan', anchor=False)
    settings(root, data, profile, events, first=not report)
    st.subheader('Godt at vide', anchor=False)
    st.html(pairs_html(facts(data, events, profile)))

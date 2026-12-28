"""Lang plan: up to ten rounds, with and without a wildcard. Calculated only when the user asks.

The plan continues the one on Mit hold. The rounds after it are shown as a direction,
because their exact transfers change with almost every calculation.
"""
from datetime import datetime, timezone
from html import escape
import json
from math import ceil

import streamlit as st

from fpl_model import long_plan
from fpl_model.chips import CHIPS, LABELS, normalize_chip_inventory
from fpl_model.io import SnapshotError
from fpl_model.label_contracts import utc
from fpl_model.my_team import load_profile
from fpl_model.preferences import use_odds
from fpl_model.saved_reports import advice_row, same_team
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


def card_html(report):
    heading, text = long_plan.verdict(report)
    best = long_plan.plan_for(report, report['best_wildcard']) if report['best_wildcard'] else None
    stats = [('Bedste runde', f"GW{best['wildcard']}"), ('Ventet gevinst', f"{da(best['gain'], 0, sign=True)} point"),
             ('Chance for gevinst', f"{best['p_beat']*100:.0f} %")] if best else []
    return (f'<section class="home-card" aria-label="Lang plan"><div class="home-when"><span>GW{report["events"][0]}–{report["events"][-1]}</span>'
            f'<span>Regnet {escape(friendly_time(report["created_at"]))}</span></div><h1>{escape(heading)}</h1><dl>'
            + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in stats)+f'</dl><p class="home-note">{escape(text)}</p></section>')


def order_ahead(report, advice):
    """What to do now and the chips that are planned; then who to build towards."""
    first, near = report['events'][0], report['events'][:long_plan.NEAR]
    names = {r['player_id']: r['name'] for r in by_event(report['players_by_event'], first)}
    if advice:
        first = advice['event']
        now = f"{advice['text'][0].upper()+advice['text'][1:]}. Det er rådet fra Mit hold."
    else:
        now = 'Rådet kommer på Mit hold, når deadline nærmer sig. Vent med at handle til da.'
    rows = [(f'Nu · GW{first}', now)]
    for event, chip in report['chips'].items():
        if chip == 'free_hit' and int(event) > first:
            rows.append((f'GW{event} · Brug Free Hit', ('Bagefter udløber det. ' if int(event) in (19, 38) else '')
                         + 'Du får et nyt hold i én runde, og så får du dit eget tilbage.'))
        elif int(event) > first:
            rows.append((f'GW{event} · Brug {LABELS[chip]}', 'Det er planlagt på Mit hold.'))
    when = lambda r: f"GW{r['first']}" if r['first'] == r['last'] else f"GW{r['first']}–{r['last']}"
    line = lambda found: ', '.join(f"{names[r['player_id']]} ({when(r)}{', men købes tilbage senere' if r['back'] else ''})" for r in found) or 'Ingen går igen i de fleste planer. Vent med at lægge dig fast.'
    bought, sold = long_plan.direction(report)
    until = f'til og med GW{near[-1]}'
    return rows, [(f'Byg hen imod, {until}', line(bought)), (f'På vej ud, {until}', line(sold))]


def chip_rows(profile, event):
    """Which chips are used and left, half by half."""
    halves = normalize_chip_inventory(profile)['halves']
    rows = []
    for key, last, title in (('first', 19, 'Til og med GW19'), ('second', 38, 'Fra GW20 til GW38')):
        if last < event:
            continue
        left = [LABELS[c] for c in CHIPS if halves[key][c]['status'] == 'available']
        used = [f"{LABELS[c]}"+(f" i GW{halves[key][c]['used_event']}" if halves[key][c].get('used_event') else '') for c in CHIPS if halves[key][c]['status'] == 'used']
        text = f"Du har {_join(left)} tilbage. Skal bruges senest i GW{last}, ellers mister du {'det' if len(left) == 1 else 'dem'}." if left else 'Alle chips er brugt.'
        if len(left) == len(CHIPS) and event <= 19 < last:
            text = f'Du får fire nye: {_join(left)}. De skal bruges senest i GW{last}. Hold, bank og gratis transfers fortsætter uændret.'
        rows.append((title, text+(f' Du har brugt {_join(used)}.' if used and left else '')))
    return rows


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
    now, ahead = order_ahead(report, advice)
    st.html(pairs_html(now))
    st.html(card_html(report))
    st.html(pairs_html(ahead))
    count = len(report['plans'])
    if count > 1:
        st.caption(f'Navnene går igen i mindst {ceil(long_plan.OFTEN*count)} af {count} planer, uanset hvornår du bruger dit Wildcard. Parentesen viser hvornår.')
    st.subheader('Dine chips', anchor=False)
    st.html(pairs_html(chip_rows(profile, event)))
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
    chips = {s['event']: LABELS[s['chip']] for s in plan['steps'] if s.get('chip')}
    shown = st.segmented_control('Runde', weeks, default=start, format_func=lambda e: f'GW{e}'+(f' · {chips[e]}' if e in chips else ''), required=True,
                                 key=f"long_week_{report['created_at']}_{position}", label_visibility='collapsed')
    step = next(s for s in plan['steps'] if s['event'] == shown)
    if step.get('chip') == 'free_hit':
        st.caption('Free Hit: holdet her gælder kun denne runde. Bagefter får du dit eget tilbage.')
    elif step.get('chip') == 'wildcard':
        st.caption(f"Wildcard: {step['count']} nye spillere uden pointfradrag. £{da(step['bank_after']/10)}m i banken bagefter.")
    elif step['in']:
        st.caption(f"I denne plan: sælg {_join(names[i] for i in step['out'])}, køb {_join(names[i] for i in step['in'])}.")
    else:
        st.caption('Ingen transfer planlagt i denne runde.')
    show_squad(data, report['players_by_event'], weeks, shown, by_event(plan['lineups'], shown), chip=step.get('chip'),
               new=() if step.get('chip') == 'free_hit' else step['in'])
    with st.expander('Alle skift i planen'):
        st.markdown('\n'.join(moves(plan, names)))


def facts(data, events):
    after = [e['id'] for e in data['events'] if e['id'] >= events[0]]
    odd = long_plan.odd_rounds(data['fixtures'], after, clubs=len(data['teams']))
    double = (f"Kampprogrammet har nu runder, hvor nogle klubber spiller to gange eller slet ikke: {', '.join(f'GW{e}' for e in odd)}. Overvej dine chips der."
              if odd else 'Free Hit og Triple Captain er oftest bedst, når nogle klubber spiller to gange eller slet ikke. Der er ingen af de runder i kampprogrammet endnu.')
    return (('Free Hit, Bench Boost og Triple Captain', double),
            ('Kun næste runde er et råd', 'Følg Mit hold uge for uge. Resten er en retning, som skal regnes om, når der kommer nyt.'),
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
    settings(root, data, profile, advice, events, first=not report)
    st.subheader('Godt at vide', anchor=False)
    st.html(pairs_html(facts(data, events)))

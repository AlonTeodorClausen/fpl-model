"""Sammenlign spillere: up to three players, the season so far and the rounds ahead."""
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from fpl_model import long_plan
from fpl_model.io import SnapshotError
from fpl_model.label_contracts import utc
from fpl_model.my_team import load_profile
from fpl_model.player_compare import (alternative, expected_before, histories, planned_swap, played_events, read_forecast,
                                      saved_forecast, summary)
from fpl_model.preferences import use_odds
from fpl_model.saved_reports import advice_row
from fpl_model.ui.charts import COMMA, INK, MUTED, rounds_axis, show, tips
from fpl_model.ui.decision_summary import sequence_decision
from fpl_model.ui.home import POSITION, _empty, official_data, opponents
from fpl_model.ui.presentation import _image_url, da, official_media
from fpl_model.ui.progress import card, points

# Told apart by everyone, also with colour blindness (checked pair by pair on white). A fourth colour is not.
COLORS, MOST = ('#257de0', '#f47230', '#00b894'), 3
SPANS = {'Hele sæsonen': None, 'Seneste 10': 10, 'Seneste 5': 5}
CLOSE = 1.       # points over the rounds ahead: less than this is called even


@st.cache_data(show_spinner=False, max_entries=20)
def _forecast(path, stamp):
    return read_forecast(Path(path))


def _read(path):
    return _forecast(str(path), path.stat().st_mtime_ns)


def _join(names):
    return names[0] if len(names) == 1 else ', '.join(names[:-1])+' og '+names[-1]


def verdict_html(names, stats, rounds):
    """Who is expected to give most in the coming rounds, and by how much."""
    known = sorted((i for i in names if stats[i]['expected'] is not None), key=lambda i: -stats[i]['expected'])
    span = f'GW{rounds[0]}–{rounds[-1]}' if len(rounds) > 1 else f'GW{rounds[0]}' if rounds else ''
    if len(known) < 2:
        heading, text = 'Ingen prognose at sammenligne', 'Der mangler en gemt prognose for spillerne. Historikken står herunder.'
    else:
        best, lead = known[0], stats[known[0]]['expected']-stats[known[1]]['expected']
        if lead < CLOSE:
            even = [names[i] for i in known if stats[best]['expected']-stats[i]['expected'] < CLOSE]
            heading, text = f'{_join(even)} er omtrent lige gode', f'Der er under ét ventet point mellem dem i {span}. Lad pris og transfers afgøre det.'
        else:
            heading = f'{names[best]} ventes at give mest'
            text = f'{da(lead)} point mere end {names[known[1]]} i {span}. Det er et gennemsnit, og en enkelt runde svinger mere end det.'
    return (f'<section class="home-card" aria-label="Sammenligningen kort"><div class="home-when"><span>{span}</span></div>'
            f'<h1>{escape(heading)}</h1><p class="home-note">{escape(text)}</p></section>')


def table_html(players, stats, ahead, games):
    """players: [(id, name, line, photo)]. The best number in a row is marked, except for the price."""
    rounds = sorted(ahead)
    number = lambda key, places, unit='': lambda s: None if s[key] is None else (s[key], da(s[key], places)+unit)
    rows = [('Pris', lambda s: (None, f"£{da(s['price']/10)}m") if s['price'] else None)]
    rows += [('Indtil nu', None), ('Point i alt', number('points', 0)), ('Point pr. kamp', number('per_match', 1)), ('Seneste 5 runder', number('recent', 0)),
             ('Minutter pr. runde, seneste 5', number('minutes', 0))]
    if rounds:
        rows += [('Fremad', None), (f'Starter GW{rounds[0]}', lambda s: None if s['start'] is None else (s['start'], f"{s['start']*100:.0f} %")),
                 (f'Ventet i {len(rounds)} runder' if len(rounds) > 1 else f'Ventet i GW{rounds[0]}', number('expected', 1)),
                 ('Ventet pr. £1m', number('value', 2))]
    head = ''.join(f'<th scope="col"><span class="home-face"{f""" style="background-image:url('{photo}')" """ if photo else ""}><span aria-hidden="true">{escape(name[:1])}</span></span>'
                   f'<b><i style="background:{color}"></i>{escape(name)}</b><small>{escape(line)}</small></th>' for (_, name, line, photo), color in zip(players, COLORS))

    def line(label, cells):
        known = [c for c in cells if c and c[0] is not None]
        # Numbers that read the same are the same: only a difference the reader can see is marked.
        best = max(known)[1].split('<')[0] if len({c[1].split('<')[0] for c in known}) > 1 else None
        return f'<tr><th scope="row">{label}</th>'+''.join(
            '<td>–</td>' if c is None else f'<td{" class=is-best" if best is not None and c[1].split('<')[0] == best else ""}>{c[1]}</td>' for c in cells)+'</tr>'

    body = ''.join(f'<tr class="versus-part"><th colspan="{len(players)+1}" scope="colgroup">{label}</th></tr>' if value is None
                   else line(label, [value(stats[i]) for i, *_ in players]) for label, value in rows)
    for e in rounds:
        cells = [(ahead[e][i]['xp'], f"{da(ahead[e][i]['xp'])}<small>{escape(' + '.join(games(i, e)) or 'ingen kamp')}</small>") if i in ahead[e] else None for i, *_ in players]
        body += line(f'GW{e}', cells)
    return f'<div class="versus-wrap"><table class="versus versus-{len(players)}"><thead><tr><td></td>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def running_chart(names, past, later, first):
    """Points added up from the first round shown: solid for real points, dashed for expected ones."""
    rows, order = [], list(names.values())
    for i, name in names.items():
        total, events = 0., [e for e in sorted(past['events']) if e >= first]
        for e in events:
            got = past[i].get(e, {}).get('points', 0)
            total += got
            rows.append(dict(event=e, name=name, total=total, part='Point', said=points(got), all=points(total)))
        if later:
            if events:
                rows.append(dict(event=events[-1], name=name, total=total, part='Ventet', said='', all=points(total)))
            for e in sorted(later):
                xp = later[e].get(i)
                if xp is None:
                    break
                total += xp
                rows.append(dict(event=e, name=name, total=total, part='Ventet', said=f'{da(xp)} point ventet', all=f'{da(total, 0)} point ventet'))
    frame = pd.DataFrame(rows)
    x, y = rounds_axis(set(frame.event)), alt.Y('total:Q', title=None, axis=alt.Axis(tickCount=5, labelExpr=COMMA))
    color = alt.Color('name:N', sort=order, scale=alt.Scale(domain=order, range=list(COLORS[:len(order)])), legend=alt.Legend(symbolType='stroke'))
    base = alt.Chart(frame).encode(x=x, y=y, color=color)
    line = lambda part, **look: base.transform_filter(alt.datum.part == part).mark_line(strokeWidth=2, strokeJoin='round', strokeCap='round', **look)
    dots = base.transform_filter(alt.datum.said != '').encode(tooltip=tips(('name', 'Spiller'), ('event', 'GW'), ('said', 'Runden'), ('all', 'I alt')))
    chart = (line('Point')+line('Ventet', strokeDash=[4, 4])
             + dots.transform_filter(alt.datum.part == 'Point').mark_point(filled=True, size=55, opacity=1)
             + dots.transform_filter(alt.datum.part == 'Ventet').mark_point(filled=False, fill='white', size=55, opacity=1, strokeWidth=2))
    if later and past['events']:
        now = alt.Chart(pd.DataFrame([dict(event=max(past['events']), text='Nu')]))
        chart += now.mark_rule(color=MUTED, strokeWidth=1).encode(x=x)+now.mark_text(color=MUTED, dx=6, align='left', baseline='top', fontSize=12, fontWeight=600).encode(x=x, y=alt.value(6), text='text:N')
    return chart


def rounds_chart(name, color, past, before, later, top):
    """One player: a filled bar for points, a pale bar for expected points, and a line for what was expected then."""
    rows = [dict(event=e, value=r['points'], part='Point', said=points(r['points']), then=f"{da(before[e])} point" if e in before else 'Ingen gemt prognose')
            for e, r in sorted(past.items())]
    rows += [dict(event=e, value=xp, part='Ventet', said=f'{da(xp)} point ventet', then='') for e, xp in sorted(later.items())]
    frame = pd.DataFrame(rows)
    events = sorted({*frame.event, *before})
    x = rounds_axis(events).scale(domain=events)
    y = alt.Y('value:Q', title=None, scale=alt.Scale(domain=list(top)), axis=alt.Axis(tickCount=4, labelExpr="replace(datum.label, '-', '−')"))
    base = alt.Chart(frame).encode(x=x, y=y, tooltip=tips(('event', 'GW'), ('said', 'Point'), ('then', 'Ventet før runden')))
    bar = dict(width=alt.RelativeBandSize(.62), cornerRadiusEnd=3)
    chart = (base.transform_filter(alt.datum.part == 'Point').mark_bar(color=color, **bar)
             + base.transform_filter(alt.datum.part == 'Ventet').mark_bar(color=color, fillOpacity=.22, stroke=color, strokeWidth=1.5, **bar))
    then = pd.DataFrame([dict(event=e, value=v) for e, v in before.items()])
    if len(then):
        chart += alt.Chart(then).mark_tick(color=INK, thickness=2.5, width=alt.RelativeBandSize(.9), orient='horizontal').encode(x=x, y='value:Q')
    return chart


def _long_rounds(root, first):
    """Points for later rounds from the saved long plan, when it was made for the same next round."""
    report = long_plan.latest_plan(root)
    if not report or report['first_event'] != first:
        return {}
    return {int(e): {int(i): xp for i, xp in rows.items()} for e, rows in (report.get('points_ahead') or {}).items()}


def _asked(data):
    """The player whose card the page was opened from."""
    value = st.query_params.get('spiller', '')
    return int(value) if value.isdigit() and int(value) in {p['id'] for p in data['players']} else None


def _plan(reports, data, coming, odds):
    """The steps of the plan Mit hold shows, or none."""
    event = next((e for e in data['events'] if coming and e['id'] == coming[0]), None)
    row = event and advice_row(reports, event['id'], event['deadline_time'], odds)
    try:
        report = json.loads(row['path'].read_text()) if row else None
        return next(p for p in report['packages'] if p['plan_id'] == sequence_decision(report)['plan_id'])['steps'] if report else []
    except (OSError, ValueError, KeyError, StopIteration):
        return []


def _start(data, ahead, steps, profile):
    """Two players to begin with: the asked one and the best alternative, or the first swap in the plan."""
    asked, swap = _asked(data), planned_swap(steps, data)
    owned = {p['player_id'] for p in (profile or {}).get('players', [])}
    if asked:
        other = swap[1-swap.index(asked)] if swap and asked in swap else alternative(data, ahead, asked, owned)
        return [asked]+([other] if other else [])
    if swap:
        return swap
    best = max(data['players'], key=lambda p: (sum(rows[p['id']]['xp'] for rows in ahead.values() if p['id'] in rows), p.get('now_cost') or 0))['id']
    other = alternative(data, ahead, best)
    return [best]+([other] if other else [])


def render():
    from fpl_model.ui import my_team as base
    root, now = base.LOCAL_ROOT, datetime.now(timezone.utc)
    st.title('Sammenlign spillere', anchor=False)
    try:
        data = official_data(root)
    except (SnapshotError, OSError, ValueError, KeyError):
        return _empty('Hent data først', 'Det gør du på Justér.')
    try:
        profile = load_profile(root/'data/processed/my_team.json')
    except (OSError, ValueError, KeyError):
        profile = None
    files = [p for sub in ('transfers', 'forecast_reviews') for p in (root/'artifacts'/sub).glob('*/report.json')]
    reports, _ = base._checklist_inputs(str(root), tuple(sorted((str(p), p.stat().st_mtime_ns) for p in files)))
    odds, played = use_odds(root), played_events(data)
    coming = sorted(e['id'] for e in data['events'] if utc(e['deadline_time']) > now)
    forecast = saved_forecast(reports, data, coming[0], odds, _read) if coming else None
    ahead = {e: rows for e, rows in (forecast or {}).items() if e in coming}

    prices, clubs = {p['id']: p for p in data['players']}, {t['id']: t.get('short_name', '?') for t in data['teams']}
    order = sorted(prices, key=lambda i: (-(prices[i].get('now_cost') or 0), prices[i]['web_name']))
    label = lambda i: f"{prices[i]['web_name']} · {clubs.get(prices[i]['team'], '?')} · {POSITION[prices[i]['element_type']]} · £{da(prices[i]['now_cost']/10)}m"
    chosen = st.multiselect(f'Vælg op til {MOST} spillere', order, default=_start(data, ahead, _plan(reports, data, coming, odds), profile), max_selections=MOST, format_func=label,
                            placeholder='Skriv et navn', filter_mode='contains', select_all=False, key=f"compare_{st.query_params.get('spiller', '')}")
    if not chosen:
        return st.info('Vælg mindst én spiller.')
    history, media = histories(data, chosen, played), official_media(data['players'], data['teams'])
    stats = {i: summary(history[i], {e: rows[i] for e, rows in ahead.items() if i in rows}, played, prices[i].get('now_cost')) for i in chosen}
    names = {i: prices[i]['web_name'] for i in chosen}
    if len(set(names.values())) < len(names):  # two players can share a name
        names = {i: f"{n} ({clubs.get(prices[i]['team'], '?')})" for i, n in names.items()}
    if len(chosen) > 1:
        st.html(verdict_html(names, stats, sorted(ahead)))
    games = lambda i, e: opponents(data['fixtures'], clubs, prices[i]['team'], e)
    st.html(table_html([(i, names[i], f"{clubs.get(prices[i]['team'], '?')} · {POSITION[prices[i]['element_type']]}", _image_url('player', (media.get(i) or {}).get('photo_code'))) for i in chosen],
                       stats, ahead, games))

    later = {e: {i: r['xp'] for i, r in rows.items() if i in chosen} for e, rows in ahead.items()}
    for e, rows in (_long_rounds(root, coming[0]) if coming else {}).items():
        if later and e > max(ahead) and all(i in rows for i in chosen):
            later[e] = {i: rows[i] for i in chosen}
    if not played and not later:
        return None
    st.subheader('Over tid', anchor=False)
    span = SPANS[st.segmented_control('Periode', list(SPANS), default='Hele sæsonen', key='compare_span', label_visibility='collapsed') or 'Hele sæsonen']
    shown = played[-span:] if span else played
    past = {i: {e: r for e, r in history[i].items() if e in shown} for i in chosen}
    with card('Point lagt sammen', 'Fyldte prikker: point indtil nu. Hule prikker: det, modellen venter.', 'running'):
        show(running_chart(names, dict(past, events=shown), later, shown[0] if shown else 0), height=300)
    before = expected_before(reports, data, shown, odds, _read)
    values = [r['points'] for i in chosen for r in past[i].values()]+[v for rows in later.values() for v in rows.values()]
    top = min(0, *values), max(5, *values)+1
    st.subheader('Runde for runde', anchor=False)
    st.caption('Fyldt søjle: point. Lys søjle: ventet. Den mørke streg er det, modellen ventede før runden. Den findes kun, hvor vi har gemt en prognose. Før GW17 var det en ældre model.')
    for column, i, color in zip(st.columns(len(chosen)), chosen, COLORS):
        then = {e: rows[i] for e, rows in before.items() if i in rows}
        mine = {e: rows[i] for e, rows in later.items() if i in rows}
        hit = [(past[i][e]['points'], then[e]) for e in then if e in past[i]]
        text = f'Fik {da(sum(a for a, _ in hit), 0)} point i de {len(hit)} runder med en prognose. Ventet: {da(sum(b for _, b in hit), 0)}.' if len(hit) > 1 else 'For få gemte prognoser til at sammenligne.'
        with column, card(names[i], text, f'rounds_{i}'):
            if past[i] or mine:
                show(rounds_chart(names[i], color, past[i], then, mine, top), height=220)
            else:
                st.caption('Ingen runder endnu.')

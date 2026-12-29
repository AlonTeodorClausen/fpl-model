"""Mit hold: this round's answer, the team on a pitch and why. Nothing else.

The page only reads what the autopilot (or Justér) has saved. It never fetches,
calculates or changes anything, so opening it is always safe. A player's card is
already in the page and opens in the browser, without a new run.
"""
from datetime import datetime, timedelta, timezone
from html import escape
import json
from pathlib import Path

import streamlit as st

from fpl_model.autopilot import MARKS
from fpl_model.chip_planner import chip_lines
from fpl_model.chips import LABELS, REBUILDS
from fpl_model.forecast_review import model_family
from fpl_model.label_contracts import utc
from fpl_model.my_team import load_profile
from fpl_model.preferences import set_use_odds, use_odds
from fpl_model.saved_reports import (ADVICE_MODEL, GAIN_KEPT, ODDS_MODEL, advice_row, latest_for_deadline,
                                     same_team, week_checklist)
from fpl_model.ui.chip_art import EFFECT, art_html, banner_html, round_label
from fpl_model.ui.decision_summary import runner_up, sequence_decision
from fpl_model.ui.navigation import open_tool
from fpl_model.ui.presentation import (_image_url, da, friendly_time, official_media,
                                       week_checklist_html)

STALE_DATA = timedelta(hours=30)
LATE = timedelta(hours=1)  # GitHub may start this late before the page says that the last run is missing
POSITION = {1: 'Målmand', 2: 'Forsvar', 3: 'Midtbane', 4: 'Angreb'}


def _e(value):
    return escape(str(value), quote=True)


def _join(names):
    names = list(names)
    return names[0] if len(names) == 1 else ', '.join(names[:-1])+' og '+names[-1]


def by_event(table, event):
    return table.get(event, table.get(str(event)))


def opponents(fixtures, clubs, team, event):
    """'LIV (H)' for each match in the round; empty means a blank round."""
    games = [f for f in fixtures if f.get('event') == event and team in (f['team_h'], f['team_a'])]
    return [f"{clubs.get(f['team_a'] if f['team_h'] == team else f['team_h'], '?')} "
            f"({'H' if f['team_h'] == team else 'U'})" for f in sorted(games, key=lambda f: f['kickoff_time'] or '')]


def close_note(other, *, names, chip, event, last_event):
    """What else could be done this round, when it is nearly as good. `chip` is the one in the advice."""
    does = []
    if other['chip'] not in REBUILDS:
        if other['out']:
            does.append(f"sælge {_join(names(other['out']))} og købe {_join(names(other['in']))}")
        elif other['chip'] == chip:
            does.append('beholde holdet')
    if other['chip'] != chip:
        does.append(f"bruge {LABELS[other['chip']]}" if other['chip'] else f'gemme {LABELS[chip]}')
    rounds = f'GW{event}–{last_event}' if last_event > event else f'GW{event}'
    points = da(other['behind'])
    result = 'lige så mange point' if points == da(0) else f'{points} point mindre'
    return f"Det er tæt på lige. At {' og '.join(does)} ventes at give {result} over {rounds}. Rådet kan nå at skifte før deadline."


def card_html(decision, *, names, captain, last_event, days_left, deadline, chip=None, other=None):
    """The decision and four numbers. `other` is a nearly as good choice from `runner_up`."""
    event = decision['event']
    rebuild = chip in REBUILDS  # a new squad, not a list of transfers
    if rebuild:
        heading = f'Brug {LABELS[chip]}'
    elif decision['count'] == 0:
        heading = 'Behold holdet'
    else:
        heading = f"Sælg {_e(_join(names(decision['out'])))}, køb {_e(_join(names(decision['in'])))}"
    stats = [(f'Gevinst i GW{event}', f"{da(decision['next_gw_gain'], 1, sign=True)} point")] if decision['count'] or chip else []
    if last_event > event:
        stats.append((f'Hele planen, GW{event}–{last_event}', f"{da(decision['horizon_gain'], 1, sign=True)} point"))
    stats += [('Anfører', _e(captain)), ('Bank bagefter', f"£{da(decision['bank_after']/10)}m")]
    note = ''
    if chip:
        note = '<p class="home-note">Aktivér først chippen tæt på deadline. En skade kan ændre valget, og den kan kun bruges én gang.</p>'
    if decision.get('first_hits'):
        note += f'<p class="home-note">Det koster {decision["first_hits"]} point. De er trukket fra i tallene.</p>'
    if other:
        note += f'<p class="home-note">{_e(close_note(other, names=names, chip=chip, event=event, last_event=last_event))}</p>'
    elif not chip and decision['count'] and decision['next_gw_gain'] < 1:
        note += '<p class="home-note">Det er tæt på lige. Vent gerne med at handle til tættere på deadline.</p>'
    return (f'<section class="home-card{f" chip-play chip-{chip}" if chip else ""}" aria-label="Forslag til GW{event}">'
            f'<div class="home-when"><span>GW{event}</span><span>Deadline {_e(deadline)} · {_e(days_left)}</span></div>'
            + (art_html() if chip else '')+f'<h1>{heading}</h1>'+(f'<p class="home-chip">Brug {LABELS[chip]}</p>' if chip and not rebuild else '')+'<dl>'
            + ''.join(f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label, value in stats)
            + f'</dl>{note}</section>')


def wish_line(report, names):
    """The user's own wishes from Justér that this advice was calculated with."""
    chosen = report.get('config') or {}
    parts = [f'{_join(names(chosen[key]))} {text}' for key, text in (('locked', 'må ikke sælges'), ('excluded', 'må ikke købes')) if chosen.get(key)]
    if chosen.get('allow_hits'):
        parts.append('ekstra transfers må koste point')
    return f"Regnet med dine ønsker: {'; '.join(parts)}." if parts else None


def last_run_missing(created_at, deadline, now):
    """The planned run closest to the deadline should have come, but the advice is older."""
    planned = utc(deadline)-MARKS[-1]
    return planned+LATE <= now and utc(created_at) < planned


def pitch_html(rows, lineup, *, new=(), media, games, flags, event, chip=None, chip_text=None):
    """Starting eleven and bench. Fits a phone without sideways scrolling. A chip gives the round its own look."""
    boosted = chip == 'bench_boost'
    pool = {r['player_id']: r for r in rows}

    def token(pid, label=''):
        r, m = pool[pid], media.get(pid) or {}
        photo = _image_url('player', m.get('photo_code'))
        mark = ('<b class="home-c home-c3" title="Anfører, tæller tre gange">3×</b>' if pid == lineup['captain'] and chip == 'triple_captain' else
                '<b class="home-c" title="Anfører">C</b>' if pid == lineup['captain'] else
                '<b class="home-c home-v" title="Viceanfører">V</b>' if pid == lineup['vice_captain'] else '')
        tag = '<i class="home-new">Ny</i>' if pid in new else ''
        if pid in flags:
            tag += f'<i class="home-flag">{_e(flags[pid])}</i>'
        style = f' style="background-image:url(\'{photo}\')"' if photo else ''
        match = ' + '.join(games(pid)) or 'ingen kamp'
        body = (f'<span class="home-face"{style}><span aria-hidden="true">{_e(r["name"][:1])}</span>{mark}</span>'
                f'<strong>{_e(r["name"])}</strong><span class="home-xp">{da(r["xp"])}</span>'
                f'<small>{_e(match)}</small>{tag}' + (f'<small class="home-order">{label}</small>' if label else ''))
        css = 'home-player'+(' is-new' if pid in new else '')
        return (f'<button type="button" class="{css}" popovertarget="spiller-{int(event)}-{int(pid)}" '
                f'aria-label="Se prognose for {_e(r["name"])}">{body}</button>')

    lines = ''.join('<div class="home-line">'+''.join(token(i) for i in lineup['starters'] if pool[i]['position'] == pos)+'</div>'
                    for pos in (1, 2, 3, 4))
    order = {pid: 'Tæller med' if boosted else 'Målmand' if pool[pid]['position'] == 1 else f'{n}. reserve' for n, pid in enumerate(lineup['bench'])}
    bench = ''.join(token(i, order[i]) for i in lineup['bench'])
    themed = f' chip-pitch chip-{chip}' if chip else ''
    return ((banner_html(chip, f'{LABELS[chip]} i GW{int(event)}', chip_text or EFFECT[chip], 'is-top') if chip else '')
            + f'<div class="home-pitch{themed}" role="group" aria-label="Startopstilling">{lines}</div>'
            f'<div class="home-bench{" is-boosted" if boosted else ""}" role="group" aria-label="{"Bænken tæller med" if boosted else "Bænk i rækkefølge"}">{bench}</div>')


def player_html(pid, event, weeks, *, media, club, games, price=None, news=''):
    """One player's saved forecast: this round, then every round in the plan.

    weeks: {event: saved row}; a round is left out where the row is missing.
    """
    r = weeks[event]
    photo = _image_url('player', media.get('photo_code'))
    style = f' style="background-image:url(\'{photo}\')"' if photo else ''
    ident = f'spiller-{int(event)}-{int(pid)}'
    facts = [('Forventet', f"{da(r['xp'])} point"), ('Typisk', f"{da(r['p10'], 0)} til {da(r['p90'], 0)}"),
             ('Minutter', f"{r['expected_minutes']:.0f}")]
    if r.get('p_start') is not None:
        facts.append(('Starter', f"{r['p_start']*100:.0f} %"))
    top = max([w['xp'] for w in weeks.values()]+[.1])
    bars = ''.join(f'<li{" class=is-shown" if e == event else ""}><span>GW{int(e)}</span><small>{_e(" + ".join(games(pid, e)) or "ingen kamp")}</small>'
                   f'<i><b style="width:{max(0, 100*w["xp"]/top):.0f}%"></b></i><strong>{da(w["xp"])}</strong></li>' for e, w in weeks.items())
    line = ' · '.join(t for t in (_e(club), POSITION[r['position']], f'£{da(price/10)}m' if price else '') if t)
    return (f'<div popover id="{ident}" class="player-card" role="dialog" aria-label="{_e(r["name"])}">'
            f'<header><span class="home-face"{style}><span aria-hidden="true">{_e(r["name"][:1])}</span></span>'
            f'<div><h2>{_e(r["name"])}</h2><p>{line}</p></div>'
            f'<button type="button" popovertarget="{ident}" popovertargetaction="hide" aria-label="Luk">×</button></header>'
            + (f'<p class="player-news">{_e(news)}</p>' if news else '')
            + '<dl>'+''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in facts)+'</dl>'
            f'<h3>Runderne i planen</h3><ul>{bars}</ul>'
            f'<a class="player-compare" href="?vis=sammenlign&amp;spiller={int(pid)}" target="_self">Sammenlign med en anden</a></div>')


def why(report, plan, decision, *, chips=()):
    """At most three plain sentences, all from the saved report."""
    event = decision['event']
    rows = {r['player_id']: r for r in by_event(report['players_by_event'], event)}
    lines = []
    first_chip = plan['steps'][0].get('chip')
    if first_chip in REBUILDS:
        pass  # the chip line says it
    elif decision['count'] == 1:
        sold, bought = rows[decision['out'][0]], rows[decision['in'][0]]
        lines.append(f"**{bought['name']}** ventes at give {da(bought['xp'])} point på {bought['expected_minutes']:.0f} minutter i GW{event}. "
                     f"**{sold['name']}** står til {da(sold['xp'])} point på {sold['expected_minutes']:.0f} minutter.")
    elif decision['count']:
        total = lambda ids: da(sum(rows[i]['xp'] for i in ids))
        lines.append(f"De nye spillere ventes at give {total(decision['in'])} point i GW{event}, dem du sælger {total(decision['out'])}.")
    else:
        later = next((s for s in plan['steps'][1:] if s['in'] and s.get('chip') not in REBUILDS), None)
        text = f'Ingen transfer er bedre end at gemme den i GW{event}.'
        if later:
            names = lambda ids: _join(rows[i]['name'] for i in ids)
            text += f" Planen er at købe {names(later['in'])} for {names(later['out'])} i GW{later['event']}."
        lines.append(text)
    lines += chips
    paired = plan.get('paired_horizon')
    if paired and decision['plan_id'] != 'hold':
        # The tested share is for transfers alone, so it is not claimed for a plan with chips.
        kept = None if any(s.get('chip') for s in plan['steps']) else GAIN_KEPT.get(model_family(report['forecast'].get('model_version')))
        lines.append(f"Planen slår at beholde holdet i {paired['p_beat_hold']*100:.0f} % af simuleringerne. "
                     f"Typisk ender den mellem {da(paired['gain_p10'], 0, sign=True)} og {da(paired['gain_p90'], 0, sign=True)} point."
                     + (f' I vores test holdt cirka {kept*100:.0f} % af den lovede gevinst.' if kept else ''))
    return lines[:3]


def chip_line(profile, event):
    """Only when a chip is about to expire."""
    half, last = ('first', 19) if event <= 19 else ('second', 38)
    rows = ((profile or {}).get('chip_inventory') or {}).get('halves', {}).get(half, {})
    left = [LABELS[n] for n, r in rows.items() if r['status'] == 'available']
    if not left or last-event > 4:
        return []
    rounds = last-event+1
    return [f"**{_join(left)}** skal bruges senest i GW{last}, altså inden for {rounds} runde{'r' if rounds != 1 else ''}."]


def advice_text(report):
    """The advice for the next round in a few words, to compare two saved forecasts."""
    decision = sequence_decision(report)
    plan = next(p for p in report['packages'] if p['plan_id'] == decision['plan_id'])
    names = {r['player_id']: r['name'] for r in by_event(report['players_by_event'], decision['event'])}
    chip = plan['steps'][0].get('chip')
    parts = []
    if chip not in REBUILDS:
        parts.append(f"sælg {_join(names[i] for i in decision['out'])}, køb {_join(names[i] for i in decision['in'])}" if decision['count'] else 'behold holdet')
    if chip:
        parts.append(f'brug {LABELS[chip]}')
    return ', '.join([*parts, f"anfører {names[by_event(plan['lineups'], decision['event'])['captain']]}"])


def odds_choice(root, reports, event, report, chosen):
    """The switch, and what the other forecast would have said. Both are already saved."""
    key = 'home_odds'
    st.toggle('Regn med bookmakernes odds', value=chosen, key=key,
              on_change=lambda: set_use_odds(root, st.session_state[key]))
    with_odds = model_family(report['forecast'].get('model_version')) == ODDS_MODEL
    other = latest_for_deadline(reports, event['id'], event['deadline_time'], ADVICE_MODEL if with_odds else ODDS_MODEL)
    if chosen and not with_odds:
        return st.caption('Der er ingen friske odds endnu, så rådet er regnet uden. Autopiloten henter dem de sidste 36 timer før deadline.')
    try:
        theirs = advice_text(json.loads(other['path'].read_text())) if other else None
    except (OSError, ValueError, KeyError, StopIteration):
        theirs = None
    if theirs is None:
        return st.caption('Odds er halvdelen af holdenes forventede mål.' if with_odds else
                          'Autopiloten henter odds de sidste 36 timer før deadline.')
    label = 'Uden odds' if with_odds else 'Med odds'
    st.caption(f'{label} er rådet det samme.' if theirs == advice_text(report) else f'{label} er rådet: {theirs}.')


def _empty(title, text, button='Gå til Justér'):
    st.html(f'<section class="home-card home-empty"><h1>{_e(title)}</h1><p>{_e(text)}</p></section>')
    st.button(button, type='primary', on_click=open_tool, args=('juster',))


@st.cache_data(show_spinner=False, max_entries=2)
def _checked_snapshots(raw_root, stamp):
    """Every file in every saved download is checked here, which takes seconds, so once per download and not per click."""
    from fpl_model import prototype_data
    return prototype_data.snapshot_paths(Path(raw_root))


def official_data(root):
    """The newest official data that can be read."""
    from fpl_model.io import SnapshotError
    from fpl_model.ui import my_team as base
    raw = root/'data/raw'
    paths = _checked_snapshots(str(raw), tuple(sorted((p.parent.name, p.stat().st_mtime_ns, base._manifest_stamp(p.parent))
                                                         for p in raw.glob('*/COMPLETE'))))
    if not paths:
        raise ValueError('Der er ikke hentet data endnu.')
    for path in paths:
        try:
            return base._load_local_choice(paths, path, '2026-2027', allow_history_fallback=True)[1]
        except (SnapshotError, OSError, ValueError, KeyError, TypeError):
            continue
    raise ValueError('De hentede data kan ikke bruges.')


def show_squad(data, players_by_event, weeks, shown, lineup, *, new=(), chip=None, chip_text=None, flagged=False):
    """The pitch for one round, and a card per player with every round in the plan."""
    clubs = {t['id']: t.get('short_name', '?') for t in data['teams']}
    teams = {p['id']: p['team'] for p in data['players']}
    flags = {p['id']: f"{p['chance_of_playing_next_round']} %" if p.get('chance_of_playing_next_round') is not None else 'Tvivl'
             for p in data['players'] if p.get('status') not in ('a', None)} if flagged else {}
    media = official_media(data['players'], data['teams'])
    games = lambda pid, e=shown: opponents(data['fixtures'], clubs, teams.get(pid), e)
    st.html(pitch_html(by_event(players_by_event, shown), lineup, new=new, chip=chip, chip_text=chip_text, media=media, flags=flags, event=shown, games=games))
    by_week = {e: {r['player_id']: r for r in by_event(players_by_event, e)} for e in weeks}
    club_names = {t['id']: t.get('name', '') for t in data['teams']}
    news = {p['id']: p.get('news') or '' for p in data['players']}
    st.html(''.join(player_html(i, shown, {e: by_week[e][i] for e in weeks if i in by_week[e]}, media=media.get(i) or {},
                                club=club_names.get(teams.get(i), ''), games=games, price=by_week[shown][i].get('price'), news=news.get(i, ''))
                    for i in (*lineup['starters'], *lineup['bench'])))
    times = 'tre gange' if chip == 'triple_captain' else 'dobbelt'
    st.caption(f'Tallet er spillerens forventede point. Anførerens tæller {times}. Tryk på en spiller for at se mere.')


def render():
    from fpl_model.io import SnapshotError
    from fpl_model.ui import my_team as base
    root, now = base.LOCAL_ROOT, datetime.now(timezone.utc)
    try:
        data = official_data(root)
    except (SnapshotError, OSError, ValueError, KeyError) as exc:
        return _empty('Ingen data endnu', f'{exc} Hent dem på Justér.')
    future = sorted((e for e in data['events'] if utc(e['deadline_time']) > now), key=lambda e: e['id'])
    if not future:
        return _empty('Ingen kommende runde', 'De hentede data har ingen kommende deadline. Hent nye data på Justér.')
    event = future[0]
    try:
        profile = load_profile(root/'data/processed/my_team.json')
    except (OSError, ValueError, KeyError):
        return _empty('Hent dit hold først', 'Indtast dit hold-ID på Justér. Bank, transfers og chips regnes ud for dig.')

    files = [p for sub in ('transfers', 'forecast_reviews') for p in (root/'artifacts'/sub).glob('*/report.json')]
    stamp = tuple(sorted((str(p), p.stat().st_mtime_ns) for p in files))
    reports, reviewed = base._checklist_inputs(str(root), stamp)
    chosen = use_odds(root)
    saved = advice_row(reports, event['id'], event['deadline_time'], chosen)
    report = None
    if saved:
        try:
            report = json.loads(saved['path'].read_text())
            decision, other = sequence_decision(report), runner_up(report)
        except (OSError, ValueError, KeyError):
            report = None
    if report is None:
        return _empty(f"Intet forslag til GW{event['id']} endnu",
                      f"Autopiloten laver det, når deadline nærmer sig ({friendly_time(event['deadline_time'])}). "
                      'Du kan også beregne det selv på Justér.')

    plan = next(p for p in report['packages'] if p['plan_id'] == decision['plan_id'])
    rows = {r['player_id']: r for r in by_event(report['players_by_event'], decision['event'])}
    name = lambda ids: [rows[i]['name'] for i in ids]
    left = utc(event['deadline_time'])-now
    days_left = (f'om {left.days} dag'+('e' if left.days != 1 else '') if left.days else
                 f'om {int(left.total_seconds()//3600)} timer')
    if not same_team(report, profile):
        st.warning('Dit hold er ændret, siden forslaget blev beregnet. Beregn et nyt på Justér.')
    elif left < timedelta(hours=36) and now-utc(data['as_of_at']) > STALE_DATA:
        st.warning(f"Data er fra {friendly_time(data['as_of_at'])}. Hent nye på Justér, før du handler.")
    elif last_run_missing(report['created_at'], event['deadline_time'], now):
        st.warning(f"Den sidste beregning før deadline er ikke kommet. Rådet er fra {friendly_time(report['created_at'])}, "
                   'så tjek nyheder om dine spillere, eller beregn et nyt på Justér.')
    if note := st.session_state.pop('home_note', None):
        st.info(note)
    weeks = [s['event'] for s in plan['steps']]
    st.html(card_html(decision, names=name, captain=rows[by_event(plan['lineups'], decision['event'])['captain']]['name'],
                      chip=plan['steps'][0].get('chip'), other=other, last_event=weeks[-1], days_left=days_left, deadline=friendly_time(event['deadline_time'])))
    if wished := wish_line(report, name):
        st.caption(wished)
    odds_choice(root, reports, event, report, chosen)
    with st.container(horizontal=True):
        st.button('Lang plan: op til 10 runder og Wildcard', on_click=open_tool, args=('langplan',), icon=':material/calendar_month:')
        st.button('Sammenlign spillere', on_click=open_tool, args=('sammenlign',), icon=':material/compare_arrows:')

    used = {s['event']: s['chip'] for s in plan['steps'] if s.get('chip')}
    label = lambda e: round_label(e, used.get(e))
    shown = weeks[0]
    if len(weeks) > 1:
        shown = st.segmented_control('Runde', weeks, default=weeks[0], format_func=label,
                                     key=f"home_week_{report.get('created_at')}", label_visibility='collapsed') or weeks[0]
    step = next(s for s in plan['steps'] if s['event'] == shown)
    if shown != weeks[0]:
        week_names = {r['player_id']: r['name'] for r in by_event(report['players_by_event'], shown)}
        move = (f"Planlagt: sælg {_join(week_names[i] for i in step['out'])}, køb {_join(week_names[i] for i in step['in'])}."
                if step['in'] else 'Ingen transfer planlagt.')+(f" Det koster {step['hits']} point." if step.get('hits') else '')+' '
        if step.get('chip') in REBUILDS:
            move = ''  # the banner on the pitch says it
        st.caption(move+'Planen regnes ud igen før hver deadline og kan nå at ændre sig.')
    show_squad(data, report['players_by_event'], weeks, shown, by_event(plan['lineups'], shown), chip=step.get('chip'),
               new=() if step.get('chip') in REBUILDS else step['in'], flagged=shown == weeks[0])

    st.subheader('Hvorfor?')
    st.markdown('\n'.join('- '+line for line in why(report, plan, decision, chips=chip_lines(report.get('chip_advice'), event['id']) or chip_line(profile, event['id']))))

    finished = [e['id'] for e in data['events'] if e.get('finished') and e.get('data_checked')]
    transfers = profile['free_transfers']
    steps = week_checklist(event=event['id'], deadline_at=event['deadline_time'],
                           last_finished_event=max(finished) if finished else None,
                           data_ready=now-utc(data['as_of_at']) <= STALE_DATA, data_at=friendly_time(data['as_of_at']),
                           team_ready=True, team_detail=f"Bank £{da(profile['bank']/10)}m · {transfers} gratis transfer"+('s' if transfers != 1 else ''),
                           reports=reports, reviewed=reviewed)
    for s in steps:
        if s.get('created_at'):
            s['detail'] = f"Gemt {friendly_time(s['created_at'])}"
        s['detail'] = s['detail'].replace('nedenfor', 'på Justér')
    missing = sum(s['state'] == 'todo' for s in steps)
    with st.expander('Status: alt er klar' if not missing else f'Status: {missing} ting mangler'):
        st.html(week_checklist_html(steps))
        st.button('Skriv en transfer ind, eller få et nyt råd', on_click=open_tool, args=('juster',), icon=':material/tune:')

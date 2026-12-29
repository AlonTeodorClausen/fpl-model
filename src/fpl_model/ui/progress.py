"""Udvikling: how the season goes, round by round, and whether the model has been right."""
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from fpl_model.chips import LABELS
from fpl_model.my_team import load_profile
from fpl_model.saved_reports import ADVICE_MODEL, CANDIDATE_EVENTS, CANDIDATE_MODEL, NEWEST_EVENTS, NEWEST_MODEL, ODDS_MODEL, model_label
from fpl_model.season_progress import duel, latest_history, model_record, past_seasons, scored_reviews, season_rows
from fpl_model.ui.charts import COMMA, GREEN, GREY, INK, MUTED, rounds_axis, show, tips
from fpl_model.ui.presentation import da


def count(value):
    return f'{value:,.0f}'.replace(',', '.')


def millions(value):
    return f'{da(value/1e6, 2)} mio.' if value >= 1e6 else count(value)


def signed(value):
    return da(value, 0, sign=True) if round(value) else '0'


def points(value, *, sign=False):
    return f'{signed(value) if sign else da(value, 0)} point'


def hero_html(rows, seasons, name=''):
    last = rows[-1]
    ahead = sum(r['difference'] for r in rows)
    title = (f"Top {last['percentile']:.0f} % efter {len(rows)} runder" if last['percentile'] is not None
             else f"{last['total']} point efter {len(rows)} runder")
    best = max(seasons, key=lambda s: s['ahead'], default=None)
    note = ''
    if best and last['percentile'] is not None:
        now = 100-last['percentile']
        note = (f"Holder placeringen, bliver det din bedste sæson. Den bedste hidtil er {best['season']} med top {best['percentile']:.0f} %."
                if now > best['ahead'] else f"Din bedste sæson er {best['season']} med top {best['percentile']:.0f} %.")
    stats = [('Point', count(last['total'])), ('Mod gennemsnittet', points(ahead, sign=True)),
             ('Placering', millions(last['rank'])), ('Holdets værdi', f"£{da(last['value'])}m")]
    return ('<section class="home-card" aria-label="Sæsonen indtil nu">'
            f'<div class="home-when"><span>{escape(name) or "Sæsonen indtil nu"}</span><span>Til og med GW{last["event"]}</span></div>'
            f'<h1>{title}</h1><dl>'+''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in stats)+'</dl>'
            + (f'<p class="home-note">{note}</p>' if note else '')+'</section>')


def rank_chart(rows):
    frame = pd.DataFrame([dict(event=r['event'], rank=r['rank']/1e6, shown=millions(r['rank']),
                               top='' if r['percentile'] is None else f"Top {r['percentile']:.0f} %",
                               points=points(r['points']), chip=LABELS.get(r['chip'], '')) for r in rows])
    x = rounds_axis(frame.event)
    base = alt.Chart(frame).encode(x=x)
    y = alt.Y('rank:Q', title=None, scale=alt.Scale(reverse=True, zero=False, padding=22),
              axis=alt.Axis(tickCount=5, labelExpr=COMMA+"+' mio.'"))
    near = alt.selection_point(on='pointerover', nearest=True, fields=['event'], empty=False)
    tip = tips(('shown', 'Placering'), ('top', 'Blandt alle'), ('points', 'Runden'), ('chip', 'Chip'))
    line = base.mark_line(color=GREEN, strokeWidth=2, strokeJoin='round', strokeCap='round').encode(y=y)
    dots = base.mark_point(color=GREEN, filled=True, size=90, opacity=1, stroke='white', strokeWidth=2).encode(
        y=y, tooltip=tip, size=alt.condition(near, alt.value(190), alt.value(80))).add_params(near)
    named = alt.Chart(frame[frame.chip != '']).mark_text(dy=-13, dx=-3, align='left', color=MUTED, fontSize=12, fontWeight=600).encode(x=x, y=y, text='chip:N')
    return line+dots+named


def bars(rows, value, shown, tip, *, label=()):
    """Green above zero, grey below; the direction says the same without colour."""
    frame = pd.DataFrame([dict(r, shown=shown(r[value]), up=r[value] >= 0) for r in rows])
    x = rounds_axis(frame.event)
    base = alt.Chart(frame).encode(x=x, tooltip=tip)
    y = alt.Y(f'{value}:Q', title=None, scale=alt.Scale(padding=22), axis=alt.Axis(tickCount=5, labelExpr="replace(datum.label, '-', '−')"))
    marks = base.mark_bar(width=alt.RelativeBandSize(.55), cornerRadiusEnd=4).encode(y=y, color=alt.condition('datum.up', alt.value(GREEN), alt.value(GREY)))
    zero = alt.Chart(pd.DataFrame([dict(zero=0)])).mark_rule(color=MUTED, strokeWidth=1).encode(y='zero:Q')
    named = frame[frame.event.isin(label)]
    text = lambda part, dy: alt.Chart(part).mark_text(dy=dy, color=INK, fontSize=12, fontWeight=700).encode(x=x, y=y, text='shown:N')
    return marks+zero+text(named[named.up], -10)+text(named[~named.up], 11)


def seasons_chart(seasons, current):
    rows = [dict(s, now=False, shown=f"{s['ahead']:.0f}", result=f"Top {s['percentile']:.0f} %", total=count(s['points']))
            for s in seasons]
    if current['percentile'] is not None:
        rows.append(dict(season='Nu', ahead=100-current['percentile'], now=True, shown=f"{100-current['percentile']:.0f}",
                         result=f"Top {current['percentile']:.0f} %", total=count(current['total'])))
    frame = pd.DataFrame(rows)
    x = alt.X('season:N', sort=None, title=None, axis=alt.Axis(labelAngle=0, labelExpr="length(datum.label) > 4 ? slice(datum.label, 2) : datum.label"))
    y = alt.Y('ahead:Q', title=None, axis=None, scale=alt.Scale(domain=[0, 100]))
    base = alt.Chart(frame).encode(x=x, y=y, tooltip=tips(('season', 'Sæson'), ('result', 'Placering'), ('total', 'Point')))
    return (base.mark_bar(width=alt.RelativeBandSize(.38), cornerRadiusEnd=4).encode(color=alt.condition('datum.now', alt.value(GREEN), alt.value(GREY)))
            + base.mark_text(dy=-10, color=INK, fontSize=12, fontWeight=700).encode(text='shown:N'))


def error_chart(record):
    """Two lines; rounds without a saved forecast are left open, not bridged."""
    by_round, names = {r['event']: r for r in record}, ('Modellen', 'Simpelt gennemsnit')
    rows = []
    for event in range(record[0]['event'], record[-1]['event']+1):
        r = by_round.get(event, {})
        for name, field in zip(names, ('error', 'simple_error')):
            value = r.get(field)
            rows.append(dict(event=event, name=name, value=value, shown='' if value is None else f'{da(value, 2)} point',
                             made_by=model_label(r['model']) if r else ''))
    frame = pd.DataFrame(rows)
    y = alt.Y('value:Q', title=None, scale=alt.Scale(zero=False, nice=True), axis=alt.Axis(tickCount=5, labelExpr=COMMA))
    color = alt.Color('name:N', scale=alt.Scale(domain=list(names), range=[GREEN, GREY]), legend=alt.Legend(symbolType='stroke'))
    base = alt.Chart(frame).encode(x=rounds_axis(set(frame.event)), y=y, color=color)
    return (base.mark_line(strokeWidth=2, strokeJoin='round', strokeCap='round')
            + base.transform_filter('isValid(datum.value)').mark_point(filled=True, size=90, opacity=1, stroke='white', strokeWidth=2)
            .encode(tooltip=tips(('name', 'Prognose'), ('shown', 'Fejl pr. spiller'), ('made_by', 'Beregnet af'))))


def duel_html(rows, new, old):
    cells = ''
    for r in rows:
        if r['new'] is None:
            state, detail, css = 'Ikke afgjort', 'Venter på resultater', ''
        else:
            won = r['new'] < r['old']
            state, css = (f'{new} bedst', ' is-won') if won else (f'{old} bedst' if r['new'] > r['old'] else 'Lige', '')
            detail = f"Fejl {da(r['new'], 3)} mod {da(r['old'], 3)}"
        cells += f'<li class="duel{css}"><span>GW{r["event"]}</span><strong>{state}</strong><small>{detail}</small></li>'
    return f'<ol class="duel-row">{cells}</ol>'


def show_duel(rows, new, old, text):
    done = [r for r in rows if r['new'] is not None]
    st.subheader(f"Model {new} mod {old}, GW{rows[0]['event']}–{rows[-1]['event']}", anchor=False)
    st.caption(text + (f"{new} er foran i {sum(r['new'] < r['old'] for r in done)} af {len(done)} runder. " if done else '')
               + f"Dommen falder efter GW{rows[-1]['event']}.")
    st.html(duel_html(rows, f'Model {new}', f'Model {old}'))


def card(title, text, key):
    box = st.container(border=True, key=f'chart_{key}')
    box.subheader(title, anchor=False)
    box.caption(text)
    return box


def _span(rows):
    first, last = rows[0]['event'], rows[-1]['event']
    return f'GW{first}' if first == last else f'GW{first}–{last}'


def show_season(rows, seasons):
    left, right = st.columns(2)
    best = min(rows, key=lambda r: r['rank'])
    with left, card('Placering', f"Højere er bedre. Bedst efter GW{best['event']}: nummer {millions(best['rank'])}", 'rank'):
        show(rank_chart(rows))
    above, top, low = sum(r['difference'] > 0 for r in rows), max(rows, key=lambda r: r['difference']), min(rows, key=lambda r: r['difference'])
    with right, card('Point mod gennemsnittet', f'Over gennemsnittet i {above} af {len(rows)} runder. Pointfradrag er trukket fra.', 'average'):
        data = [dict(r, own=points(r['points']), mean=points(r['average'])) for r in rows]
        show(bars(data, 'difference', signed, tips(('own', 'Dit hold'), ('mean', 'Gennemsnit'), ('shown', 'Forskel')),
                  label={top['event'], low['event']}))
    if seasons:
        with card('Sæson for sæson', 'Hvor mange procent af alle hold du endte foran. Den grønne er denne sæson indtil nu.', 'seasons'):
            show(seasons_chart(seasons, rows[-1]), height=220)


def show_model(best):
    st.header('Har modellen haft ret?', anchor=False)
    record = model_record(best)
    if record:
        left, right = st.columns(2)
        compared = [r for r in record if r['simple_error'] is not None]
        if compared:
            wins = sum(r['error'] < r['simple_error'] for r in compared)
            with left, card('Prognosens fejl pr. spiller', f'Lavere er bedre. Modellen var tættest på i {wins} af {len(compared)} runder.', 'error'):
                show(error_chart(compared))
        advised = [r for r in record if r['gain'] is not None]
        if advised:
            total, promised = sum(r['gain'] for r in advised), sum(r['promised'] or 0 for r in advised)
            worst = max(advised, key=lambda r: abs(r['gain']))
            with right, card('Hvad rådene gav', f"{points(total, sign=True)} i {_span(advised)} mod at beholde holdet. Modellen lovede {points(promised, sign=True)}.", 'advice'):
                data = [dict(r, own=points(r['suggested']), kept=points(r['hold']), said=f"{da(r['promised'], 1, sign=True)} point") for r in advised]
                show(bars(data, 'gain', signed, tips(('own', 'Med rådet'), ('kept', 'Uændret hold'), ('shown', 'Forskel'), ('said', 'Lovet')),
                          label={r['event'] for r in advised}))
        earlier = [r for r in record if r['model'] != ADVICE_MODEL]
        if earlier:
            st.caption(f'{_span(earlier)} er beregnet med en tidligere model. '
                       + (f"GW{worst['event']} alene gav {points(worst['gain'], sign=True)}, og så få runder kan ikke afgøre, om rådene er gode. " if advised else '')
                       + 'Runder uden en gemt prognose er ikke med.')
    show_duel(duel(best), 'v4', 'v3', 'Runderne blev valgt på forhånd, så ingen kan vælge dem, der passer bedst. ')
    show_duel(duel(best, CANDIDATE_EVENTS, model=CANDIDATE_MODEL, against=ADVICE_MODEL), 'v5', 'v4',
              'v5 er på prøve: den kender skaderne bedre, men giver ikke rådene. ')
    show_duel(duel(best, NEWEST_EVENTS, model=NEWEST_MODEL, against=CANDIDATE_MODEL), 'v6', 'v5',
              'v6 er på prøve: den ser også, hvem andre køber og sælger, men giver ikke rådene. ')
    if any(model == ODDS_MODEL for _, model in best):
        rows = duel(best, model=ODDS_MODEL, against=ADVICE_MODEL)
        done = [r for r in rows if r['new'] is not None]
        st.subheader('Hjælper oddsene?', anchor=False)
        st.caption('Samme model med og uden bookmakernes odds. '
                   + (f"Med odds er foran i {sum(r['new'] < r['old'] for r in done)} af {len(done)} runder." if done else ''))
        st.html(duel_html(rows, 'Med odds', 'Uden odds'))


def table(rows):
    return pd.DataFrame([{'Runde': f"GW{r['event']}", 'Point': r['points'], 'Gennemsnit': r['average'], 'Forskel': signed(r['difference']),
                          'I alt': r['total'], 'Placering': count(r['rank']), 'På bænken': r['bench'], 'Transfers': r['transfers'],
                          'Chip': LABELS.get(r['chip'], '')} for r in reversed(rows)])


def render():
    from fpl_model.ui import my_team as base
    root = base.LOCAL_ROOT
    try:
        entry = (load_profile(root/'data/processed/my_team.json').get('import_provenance') or {}).get('entry_id')
    except (OSError, ValueError, KeyError):
        entry = None
    saved = latest_history(root/'data/raw', entry)
    rows = season_rows(saved['history'], saved['bootstrap']) if saved else []
    if not rows:
        st.html('<section class="home-card home-empty"><h1>Ingen runder endnu</h1>'
                '<p>Siden fyldes, når autopiloten har hentet dit hold, og en runde er færdigspillet.</p></section>')
    else:
        seasons = past_seasons(saved['history'])
        st.html(hero_html(rows, seasons))
        show_season(rows, seasons)
    show_model(scored_reviews(root))
    if rows:
        with st.expander('Se alle runder som tabel'):
            st.dataframe(table(rows), hide_index=True, width='stretch')

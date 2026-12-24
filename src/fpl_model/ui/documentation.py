"""Dokumentation: how the advice is made, what has been tested and what it cannot do."""
from html import escape
import json

import streamlit as st

from fpl_model.experiment_overview import overview_rows
from fpl_model.saved_reports import ADVICE_MODEL, GAIN_KEPT, saved_reports
from fpl_model.ui.guest_state import guest_mode
from fpl_model.ui.presentation import da

# The final tests on 2025/26 (notes/model_v3.md, notes/odds_blend.md); v3 as the app uses it, without patience.
FORECAST_ERROR = (('Model v3', .993), ('Simpelt gennemsnit', 1.101), ('Tidligere model', 1.142))
SEASON_POINTS = (('v3 med odds', 1867), ('Model v3', 1854), ('Simpelt gennemsnit', 1819), ('Ingen transfers', 1586))

ODDS = (
    ('Kampene: bedre', 'Odds gjorde gættet på, hvor mange mål holdene scorer, mere præcist. Også for de tre næste runder.'),
    ('Faste spillere: lidt bedre', 'Prognosen var bedre i 27 af 35 runder. Fejlen blev 0,7 % mindre. Forskellen er sikker, men lille.'),
    ('Dit holds point: ved vi ikke', '13 point mere på en hel sæson. Så lidt kan være held.'),
)
LIMITS = (
    ('Den kender ikke startopstillingen', 'Den gætter ud fra de seneste kampe og FPL’s skadesmeldinger. Tjek altid nyheder tæt på deadline.'),
    ('En enkelt runde er mest held', 'En god transfer er ofte kun et par point værd. Udfaldet af en runde svinger meget mere.'),
    ('Den lover for meget', f'I testen holdt cirka {GAIN_KEPT[ADVICE_MODEL]*100:.0f} % af den lovede gevinst. Regn med det halve.'),
    ('Priser og ejerskab er ikke med', 'Den går efter flest point, ikke efter prisstigninger eller hvad andre hold gør.'),
)
AUTOMATIC = (
    ('Hver dag kl. 9 og 16', 'Autopiloten ser efter, om der er noget at gøre. Mac’en skal være vågen og Claude-appen åben.'),
    ('De sidste 36 timer før deadline', 'Den henter nye tal og odds, beregner rådet igen og sender besked.'),
    ('Når runden er slut', 'Den sammenligner prognosen med virkeligheden og opdaterer siden Udvikling.'),
    ('Det gør du selv', 'Transfers, anfører og chips. FPL Lab logger aldrig ind på dit FPL-hold.'),
)
WORDS = (
    ('Forventede point', 'Gennemsnittet over 3.000 simulerede runder. Et tal på 5 betyder ikke, at spilleren får 5.'),
    ('xG og xA', 'Hvor mange mål og assists en spillers chancer normalt giver. Mere stabilt end de mål, der faktisk faldt.'),
    ('Odds', 'Bookmakernes priser på en kamp. De kan regnes om til, hvor mange mål hvert hold ventes at score.'),
    ('Bench Boost', 'Chip: alle 15 spillere tæller i én runde.'),
    ('Free Hit', 'Chip: et helt nyt hold i én runde. Bagefter får du dit eget tilbage.'),
    ('Triple Captain', 'Chip: anføreren tæller tre gange i stedet for to.'),
    ('Wildcard', 'Chip: skift så mange spillere, du vil, uden pointfradrag.'),
)


def example(root):
    """The saved advice's captain, so the steps show real numbers. None without a saved advice."""
    for row in saved_reports(root, models=(ADVICE_MODEL,)):
        try:
            report = json.loads(row['path'].read_text())
            event = str(row['event'])
            plan = next(p for p in report['packages'] if p['plan_id'] == report['recommendation']['plan_id'])
            captain = plan['lineups'][event]['captain']
            player = next(p for p in report['players_by_event'][event] if p['player_id'] == captain)
            return dict(player, event=row['event'], weeks=len(plan['steps']), draws=report['forecast']['draws'])
        except (OSError, ValueError, KeyError, StopIteration):
            continue
    return None


def steps_html(shown=None):
    steps = [
        ('Kommer spilleren på banen?', 'Modellen ser på de seneste kampe: hvem starter, hvem bliver skiftet ind, og hvem er skadet.',
         shown and shown.get('p_start') is not None and (f"{shown['p_start']*100:.0f} %", 'chance for at starte')),
        ('Hvor mange mål og assists?', 'Det regnes ud fra spillerens chancer i sæsonen, og hvor stærk modstanderen er hjemme eller ude.',
         shown and (f"{shown['expected_minutes']:.0f} min.", 'forventet på banen')),
        ('Hvor mange point giver det?', 'Runden spilles tusindvis af gange på computeren, og hver gang tælles point efter FPL’s regler.',
         shown and (f"{da(shown['xp'])} point", f"typisk {shown['p10']:.0f} til {shown['p90']:.0f}")),
        ('Hvad skal du gøre?', 'Lovlige transfers, opstillinger og chips prøves af flere runder frem. Det bedste bliver rådet.',
         shown and (f"{shown['weeks']} runder", 'frem i planen')),
    ]
    return '<ol class="doc-steps">'+''.join(
        f'<li><b>{n}</b><h3>{title}</h3><p>{text}</p>'
        + (f'<div class="doc-number"><strong>{fact[0]}</strong><span>{fact[1]}</span></div>' if fact else '')+'</li>'
        for n, (title, text, fact) in enumerate(steps, 1))+'</ol>'


def meter_html(rows, shown, unit):
    """Bars from zero; the number beside each carries the exact value."""
    top = max(v for _, v in rows)
    return '<div class="doc-meters">'+''.join(
        f'<div class="{"is-ours" if name == "Model v3" else ""}"><span>{name}</span><i><b style="width:{100*v/top:.1f}%"></b></i>'
        f'<strong>{shown(v)}</strong></div>' for name, v in rows)+f'<small>{unit}</small></div>'


def pairs_html(rows, css='doc-pairs'):
    return f'<dl class="{css}">'+''.join(f'<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>' for k, v in rows)+'</dl>'


def experiments_html():
    return '<ul class="doc-tests">'+''.join(
        f'<li><div><strong>{escape(r["name"])}</strong><span class="doc-status is-{r["status"].lower()}">{escape(r["status"])}</span></div>'
        f'<p>{escape(r["changes"])}</p><p class="doc-result">{escape(r["result"])}</p></li>' for r in overview_rows())+'</ul>'


def show_overview(root):
    shown = example(root) if root else None
    st.header('Fra spiller til råd', anchor=False)
    if shown:
        st.caption(f"Eksemplet er {shown['name']} i GW{shown['event']}, fra det seneste gemte råd.")
    st.html(steps_html(shown))

    st.header('Virker det?', anchor=False)
    st.markdown('Model v3 lærte af sæsonerne 2023/24 og 2024/25. Bagefter blev den prøvet én gang på 2025/26, som den ikke havde set.')
    left, right = st.columns(2)
    with left, st.container(border=True, key='doc_error'):
        st.subheader('Prognoserne er bedre', anchor=False)
        st.html(meter_html(FORECAST_ERROR, lambda v: da(v, 2), 'Fejl pr. spiller og runde i point. Lavere er bedre.'))
        st.markdown('**Sikkert.** v3 var bedre end den tidligere model i alle 35 runder.')
    with right, st.container(border=True, key='doc_points'):
        st.subheader('Transferrådene er måske bedre', anchor=False)
        st.html(meter_html(SEASON_POINTS, lambda v: f'{v:,.0f}'.replace(',', '.'), 'Point over GW5–38, snit af 20 hold. Højere er bedre.'))
        st.markdown('**Ikke sikkert.** v3 fik 35 point mere end at vælge efter simpel form. Det kan være held.')

    st.header('Hjælper odds?', anchor=False)
    st.markdown('På Mit hold kan du slå **Regn med bookmakernes odds** til. Så er holdenes forventede mål halvt modellens og halvt bookmakernes. '
                'Spilletiden ændres ikke. Reglerne for testen blev skrevet ned, før den blev kørt på 2025/26.')
    st.html(pairs_html(ODDS))

    st.header('Det kan den ikke', anchor=False)
    st.html(pairs_html(LIMITS))
    if root:
        st.header('Det sker af sig selv', anchor=False)
        st.html(pairs_html(AUTOMATIC))
    st.header('Ordbog', anchor=False)
    st.html(pairs_html(WORDS, 'doc-pairs doc-words'))


def render():
    from fpl_model.ui import model_guide, my_team as base
    st.title('Sådan virker modellen', anchor=False)
    st.markdown('FPL Lab forudsiger, hvor mange point hver spiller får, og finder de transfers, der giver dit hold mest. '
                'Her kan du se hvordan, og hvor meget du kan stole på det.')
    overview, tests, formulas = st.tabs(['Kort fortalt', 'Alle forsøg', 'Formler'])
    with overview:
        show_overview(None if guest_mode() else base.LOCAL_ROOT)
    with tests:
        st.markdown('Alt, der er prøvet undervejs. Det meste blev droppet, fordi det ikke gjorde en målbar forskel.')
        st.html(experiments_html())
    with formulas:
        model_guide.render()

"""Dokumentation: how the advice is made, what has been tested and what it cannot do."""
from html import escape
import json

import streamlit as st

from fpl_model.experiment_overview import overview_rows
from fpl_model.saved_reports import ADVICE_MODEL, GAIN_KEPT, PREVIOUS_MODEL, saved_reports
from fpl_model.ui.guest_state import guest_mode
from fpl_model.ui.presentation import da

# The final tests on 2025/26 (notes/model_v5.md, notes/model_search.md for v6); the forecast error is the RMSE for all players, and everyone knows who is injured.
OURS = ('Model v4', 'v4 med odds')
FORECAST_ERROR = (('v6 på prøve', 1.896), ('v5 på prøve', 1.899), ('v4 med odds', 1.906), ('Model v4', 1.910), ('Model v3', 1.925), ('Tidligere model', 1.962), ('Simpelt gennemsnit', 2.002))
SEASON_POINTS = (('v4 med odds', 1941), ('Model v4', 1921), ('v6 på prøve', 1920), ('v5 på prøve', 1905), ('Simpelt gennemsnit', 1819), ('Ingen transfers', 1590))

ODDS = (
    ('Kampene: bedre', 'Odds gjorde gættet på, hvor mange mål holdene scorer, mere præcist. Også for de tre næste runder.'),
    ('Faste spillere: lidt bedre', 'Prognosen var bedre i 26 af 35 runder. Fejlen blev 0,5 % mindre. Forskellen er sikker, men lille.'),
    ('Dit holds point: ved vi ikke', '20 point mere på en hel sæson. Så lidt kan være held.'),
)
COMEBACKS = (
    ('Meldt klar igen: v5 er langt tættere på', 'I 2025/26 spillede 72 % af de faste spillere i den første runde, efter FPL meldte dem klar. v4 troede 31 %, v5 77 %.'),
    ('Alle spillere: v5 rammer lidt bedre', 'Prognosen var bedre end v4’s i alle 35 runder af 2025/26 og i 13 af 13 i denne sæson.'),
    ('Transferrådene: ikke bedre', '16 point færre end v4 på 2025/26, og stort set det samme over tre sæsoner. Derfor giver v4 stadig rådene. v5 bliver målt på GW18–21.'),
    ('Er en af dine spillere lige kommet tilbage?', 'Så er v4’s tal nok for lavt. Du kan se v5’s bud i Transferlaboratoriet.'),
)
CEILING = (
    ('Næste runde: lidt bedre', 'Det bedste blev samlet i model v6, som også ser på, hvem andre managere køber og sælger. Den ramte 0,4 % tættere end v5 i 2025/26. Længere frem var de lige gode.'),
    ('Transferrådene: ikke bedre', 'v4, v5 og v6 ender på næsten samme point over tre sæsoner. Derfor giver v4 stadig rådene. v6 bliver målt på GW19–22.'),
    ('Resten er mest held', 'Kun cirka 10 % af udsvingene i point mellem spillere på banen kan forudsiges med de data, vi har. Modellen ved til gengæld godt, hvor usikker den er: For et helt hold holdt dens 80 %-interval 79 % af gangene.'),
    ('Ingen spillere er “svingende” i sig selv', 'De, der før havde svinget mest, svingede bagefter som alle andre. Udsving følger af rolle, pris og modstander, og det ved modellen.'),
    ('Det eneste store, der mangler', 'Startopstillingerne. Kendte man dem, ville fejlen falde 12 %, men de kommer først efter deadline.'),
)
LIMITS = (
    ('Den kender ikke startopstillingen', 'Den gætter ud fra de seneste kampe og FPL’s skadesmeldinger. Tjek altid nyheder tæt på deadline.'),
    ('En enkelt runde er mest held', 'En god transfer er ofte kun et par point værd. Udfaldet af en runde svinger meget mere.'),
    ('Den lovede gevinst er et gennemsnit', f'I testen holdt cirka {GAIN_KEPT[ADVICE_MODEL]*100:.0f} % af den. Den enkelte transfer kan sagtens give minus.'),
    ('Den går kun efter point', 'Pris og ejerskab hjælper med at gætte point. Men den jagter ikke prisstigninger og ser ikke på, hvad andre hold gør.'),
)
AUTOMATIC = (
    ('Hver time, når din Mac er vågen', 'Autopiloten kører på GitHub og ser efter, om der er noget at gøre. Intet skal være åbent. '
                                        'Er Mac’en slukket, starter GitHub den selv, men tit for sent. Mit hold siger til, hvis den sidste beregning mangler.'),
    ('De sidste 36 timer før deadline', 'Den henter nye tal og odds, beregner rådet op til tre gange og skriver til dig. Den gemmer også odds på målscorere, men de tæller ikke med endnu.'),
    ('Når runden er slut', 'Den sammenligner prognosen med virkeligheden og opdaterer siden Udvikling.'),
    ('Det gør du selv', 'Transfers, anfører og chips. FPL Lab logger aldrig ind på dit FPL-hold.'),
)
LONG = (
    ('Modellen kan godt se 10 runder frem', 'De 30 spillere, den troede mest på, gav 4,7 point i næste runde og 4,0 ti runder ude. Pointgennemsnittet fandt spillere til 4,1 og 3,8.'),
    ('De ugentlige råd ser stadig fire frem', 'Seks runder gav 2 point mere på en sæson, otte gav 25 færre. Begge dele kan være held.'),
    ('Et Wildcard gav 15 point i snit', 'Det var en fordel i 55 % af tilfældene, og gevinsten kom i de første fem runder. Siden råder dig derfor til at gemme det, når den ikke kan finde mindst 15.'),
    ('Lang plan fortsætter der, hvor Mit hold slutter', 'De første fire runder er de samme. Derefter er mange planer næsten lige gode, så siden viser de navne, der går igen i de fleste.'),
)
WORDS = (
    ('Forventede point', 'Gennemsnittet af alt, der kan ske i kampen, vægtet efter hvor sandsynligt det er. Et tal på 5 betyder ikke, at spilleren får 5.'),
    ('xG og xA', 'Hvor mange mål og assists en spillers chancer normalt giver. Mere stabilt end de mål, der faktisk faldt.'),
    ('Odds', 'Bookmakernes priser på en kamp. De kan regnes om til, hvor mange mål hvert hold ventes at score.'),
    ('Bench Boost', 'Chip: alle 15 spillere tæller i én runde.'),
    ('Free Hit', 'Chip: et helt nyt hold i én runde. Bagefter får du dit eget tilbage.'),
    ('Triple Captain', 'Chip: anføreren tæller tre gange i stedet for to.'),
    ('Wildcard', 'Chip: skift så mange spillere, du vil, uden pointfradrag.'),
)


def example(root):
    """The saved advice's captain, so the steps show real numbers. None without a saved advice."""
    for row in saved_reports(root, models=(ADVICE_MODEL, PREVIOUS_MODEL)):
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
        ('Kommer spilleren på banen?', 'Modellen ser på de seneste kampe, prisen og konkurrencen om pladsen. Skader kommer fra FPL’s egen status.',
         shown and shown.get('p_start') is not None and (f"{shown['p_start']*100:.0f} %", 'chance for at starte')),
        ('Hvor mange mål og assists?', 'Det regnes ud fra spillerens chancer nu og sidste sæson, og hvor stærk modstanderen er hjemme eller ude.',
         shown and (f"{shown['expected_minutes']:.0f} min.", 'forventet på banen')),
        ('Hvor mange point giver det?', 'Alle måder, kampen kan ende på, lægges sammen efter FPL’s regler. Bonus følger mål, assists og clean sheet.',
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
        f'<div class="{"is-ours" if name in OURS else ""}"><span>{name}</span><i><b style="width:{100*v/top:.1f}%"></b></i>'
        f'<strong>{shown(v)}</strong></div>' for name, v in rows)+f'<small>{unit}</small></div>'


def error_saved():
    """Per cent smaller error than the simple average. The raw errors are too alike to compare as bars."""
    simple = dict(FORECAST_ERROR)['Simpelt gennemsnit']
    return [(name, 100*(1-v/simple)) for name, v in FORECAST_ERROR if v != simple]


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
    st.markdown('Model v4 lærte af de foregående sæsoner. Bagefter blev den prøvet på 2025/26, som den ikke havde set. '
                'Reglerne for testen var skrevet ned på forhånd.')
    left, right = st.columns(2)
    with left, st.container(border=True, key='doc_error'):
        st.subheader('Prognoserne er bedre', anchor=False)
        st.html(meter_html(error_saved(), lambda v: f'{da(v)} %', 'Så meget mindre er fejlen end ved et simpelt gennemsnit af spillerens point. Alle kender skaderne. Højere er bedre.'))
        st.markdown('En stor del af pointene er held, som ingen model kan gætte. Derfor er tallene små.')
        st.markdown('**Sikkert, men lille spring fra v3.** v4 ramte bedre end v3 i 30 af 35 runder for faste spillere, '
                    'når hele spredningen af point tælles med. I denne sæson er det 11 af 13.')
    with right, st.container(border=True, key='doc_points'):
        st.subheader('Transferrådene er bedre end simpel form', anchor=False)
        st.html(meter_html(SEASON_POINTS, lambda v: f'{v:,.0f}'.replace(',', '.'), 'Point over GW5–38, snit af 20 hold. Højere er bedre.'))
        st.markdown('**Mod simpel form: sikkert i testen.** v4 fik 102 point mere. **Mod v3: sandsynligt.** I en tidligere test fik v4 60 point mere, men det kan være held.')

    st.header('Hvad med skader?', anchor=False)
    st.markdown('v4 undervurderer spillere, der lige er vendt tilbage. Model v5 har lært af fire sæsoners skadesmeldinger fra FPL og er nu på prøve ved siden af v4.')
    st.html(pairs_html(COMEBACKS))

    st.header('Hjælper odds?', anchor=False)
    st.markdown('På Mit hold kan du slå **Regn med bookmakernes odds** til. Så er holdenes forventede mål halvt modellens og halvt bookmakernes. '
                'Spilletiden ændres ikke. Reglerne for testen blev skrevet ned, før den blev kørt på 2025/26.')
    st.html(pairs_html(ODDS))

    st.header('Hvor langt frem?', anchor=False)
    st.markdown('Siden **Lang plan** åbner du fra Mit hold. Den er testet på tre tidligere sæsoner med samme model, trænet uden den sæson, der blev testet.')
    st.html(pairs_html(LONG))

    st.header('Kan den blive bedre?', anchor=False)
    st.markdown('I december 2026 prøvede vi syv slags idéer, blandt andet neurale net, modeller, der gætter pointene direkte, og skævere fordelinger. '
                'Vi stoppede, da nye idéer ikke længere gav noget.')
    st.html(pairs_html(CEILING))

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

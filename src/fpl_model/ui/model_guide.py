"""The formulas behind the forecast and the decision; a tab on Dokumentation."""
import streamlit as st

from fpl_model.forecast_review import model_family
from fpl_model.models.baseline import BaselineConfig, model_version, player_parameters


_VARIANTS = {
    'component_baseline_v1': 'Tidligere model',
    'component_defensive_odds_v1': 'Odds kun til forsvar',
    'component_attacking_odds_v1': 'Odds til angreb og forsvar',
    'component_role_minutes_v1': 'Forsøg med nylig spillerrolle',
    'component_role_transitions_v2': 'Forsøg med rolleskift i spilletid',
    'component_shared_goals_v1': 'Forsøg med fælles holdmål',
    'component_minutes_v2': 'Minutmodel v2 (første udgave)',
    'component_minutes_v2_1': 'Minutmodel v2.1',
    'component_v6': 'Model v6',
    'component_v6_odds': 'Model v6 med odds',
    'component_v5': 'Model v5',
    'component_v5_odds': 'Model v5 med odds',
    'component_v4': 'Model v4',
    'component_v4_odds': 'Model v4 med odds',
    'component_v3': 'Model v3',
    'component_v3_odds': 'Model v3 med odds',
}


def worked_minutes_example(config):
    """Six complete fixtures, evaluated by the same parameter code as live forecasts."""
    rows = [dict(event=1, fixture_id=i, minutes=m, starts=s)
            for i, (m, s) in enumerate([(90, 1), (85, 1), (80, 1), (75, 1), (20, 0), (0, 0)], 1)]
    baseline = player_parameters(dict(element_type=3, status='a'), rows, 6, config)
    doubtful = player_parameters(dict(element_type=3, status='d',
                                      chance_of_playing_next_round=75), rows, 6, config)
    return dict(p_start_before_status=baseline['p_start'],
                p_sub_before_status=baseline['p_sub'],
                p_dnp_before_status=1-baseline['p_start']-baseline['p_sub'],
                p_start_after_status=doubtful['p_start'],
                p_sub_after_status=doubtful['p_sub'],
                p_dnp_after_status=1-doubtful['p_start']-doubtful['p_sub'],
                start_minutes=baseline['start_minutes'], sub_minutes=baseline['sub_minutes'])


def _position_priors(config):
    rows = []
    for pos, label in ((1, 'Målmand'), (2, 'Forsvarer'), (3, 'Midtbane'), (4, 'Angriber')):
        rates = player_parameters(dict(element_type=pos), [], 0, config)['explanation']['rates']
        rows.append(dict(Position=label, **{'xG/90-prior': rates['goals']['prior_per90'],
                                           'xA/90-prior': rates['assists']['prior_per90']}))
    return rows


def _decimal(value, places=3):
    return f'{value:.{places}f}'.replace('.', ',')


def render():
    config = BaselineConfig()
    standard = model_version(config)
    st.caption(f'Først det nye i v4, som giver rådene, og i v5 og v6, som er på prøve. Afsnit 1–5 er den tidligere model, `{standard}`, som v3 og v4 er bygget på. '
               'Den gemmes stadig hver runde som sammenligning.')
    for key, area in (('transfer_result', 'Justér'), ('lab_transfer_result', 'Transferlaboratorium')):
        report = st.session_state.get(key)
        forecast = report.get('forecast') if isinstance(report, dict) else None
        if isinstance(forecast, dict) and forecast.get('model_version'):
            version = forecast['model_version']
            st.markdown(f'**Åbent forslag under {area}:** '
                        f'{_VARIANTS.get(model_family(version), "Forsøgsvariant")} (`{version}`).')
    st.markdown('**Det estimerede objekt:** en diskret fordeling af FPL-point for spiller $i$ '
                'i gameweek $g$, $Y_{ig}$. Modellen estimerer først spilletid og hændelsesrater, '
                'simulerer dernæst point og overlader holdvalget til en separat optimizer.')

    with st.expander('Det nye i model v4', expanded=True):
        st.markdown('v4 gør fire ting anderledes. Holdenes styrke måles som i v3 (nederst i afsnit 2).')
        st.markdown('**Spilletid.** $p_S$, $p_B$ og chancen for en hel kamp er gennemsnittet af en logistisk regression og '
                    '140 små beslutningstræer. De ser på 34 tegn, blandt andet starter i de seneste kampe, pris, ejerskab, '
                    'konkurrencen om pladsen, hviledage og sidste sæson. FPL’s spillechance ganges på til sidst.')
        st.markdown('**Mål og assists pr. 90 minutter** kommer fra en Poisson-regression. $x$ er blandt andet xG, FPL’s trusselstal, '
                    'pris, sidste sæson og modstanderens forsvar:')
        st.latex(r'\lambda_{ig}=\exp(\beta_0+\beta^\top x_{ig}).')
        st.markdown('**Bonus** ($0$–$3$) er en multinomial regression på det, der skete i samme udfald: mål, assists, clean sheet og spilletid.')
        st.markdown('**Pointfordelingen regnes ud** ved at lægge alle kombinationer sammen, i stedet for at trække 3.000 gange:')
        st.latex(r'P(Y=y)=\sum_{m,g,a,c}P(m)\,P(g\mid m)\,P(a\mid m)\,P(c\mid m)\,P(\text{rest}=y-\text{point}(m,g,a,c)\mid m,g,a,c).')
        st.markdown('Scenarierne til hele holdet trækkes stadig, så holdkammerater deler clean sheet. Men værdierne aflæses i den '
                    'udregnede fordeling, så gennemsnittet er uden tilfældig støj.')
        st.caption('Se notes/model_v4.md for træning, test og det, der blev prøvet uden gevinst.')

    with st.expander('Det nye i model v5 (på prøve): spilletid'):
        st.markdown('v5 er v4 med én ny del. Chancerne for at starte ($p_S$), blive skiftet ind ($p_B$) og spille hele kampen læres af '
                    'kamphistorikken $h$ og FPL’s status $s$ på samme tid. I v4 blev status ganget på bagefter:')
        st.latex(r'\text{v4: } p=\widehat p(h)\cdot \text{FPL-chance}(s)\qquad \text{v5: } p=\widehat p_k(h,s),\quad k=\text{runder frem}.')
        st.markdown('$s$ er FPL’s chance, om spilleren er skadet eller i karantæne, nyhedens alder, datoen for tilbagekomst i forhold til kampen, '
                    'hvor fast spilleren var før fraværet, og om rivalerne til pladsen er klar. Der er egne modeller for $k=0,1,2,3$ og én '
                    'fælles for $k=4$–$9$. Regnemåden er som i v4: gennemsnittet af en logistisk regression og 250 små beslutningstræer.')
        st.markdown('En manuel skadesantagelse ganges på chancen, hvis spilleren var meldt klar i dag.')
        st.caption('Se notes/model_v5.md for træning og test.')

    with st.expander('Det nye i model v6 (på prøve): andre managere og pointfordelingen'):
        st.markdown('v6 er v5 med to ændringer. **Spilletiden i næste runde** ser også på 23 tegn fra FPL’s side: køb og salg i ugen, ejerskab, '
                    'FPL’s egen forventning, prisændringer og dødbolde. Først gættes alles chance for at starte. Så lærer modellen af, '
                    'hvor mange der kæmper om de samme pladser:')
        st.latex(r'p=\tfrac13\,\widehat p_{\text{regression}}+\tfrac13\,\widehat p_{\text{træer}}+\tfrac13\cdot\tfrac15\sum_{j=1}^{5}\widehat p_{\text{net }j}.')
        st.markdown('**Pointfordelingen justeres til sidst.** Ni simple former $f_k$ (blandt andet 0 point, 1 point, mindst 8 og mindst 16) får lidt mere '
                    'eller mindre vægt efter spillerens rolle, pris, ejerskab og forventede point $z$:')
        st.latex(r'P_{\text{v6}}(y\mid z)\propto P(y)\,\exp\Big(\sum_{k=1}^{9} w_k(z)\,f_k(y)\Big).')
        st.markdown('I runderne efter den næste er spilletiden den samme som i v5.')
        st.caption('Se notes/model_search.md for alt, der blev prøvet, og for testen.')

    with st.expander('1 · Data og informationssæt', expanded=False):
        st.markdown('**Datakilder:** Officiel FPL API leverer '
                    '`bootstrap-static`, `fixtures` og spillerens `element-summary`. '
                    'The Odds API bruges kun, når en oddsvariant er valgt.')
        st.dataframe([
            {'Input': 'Officiel FPL API · bootstrap-static', 'Niveau': 'Spiller/hold/GW',
             'Brug': 'ID, position, pris, status og deadlines'},
            {'Input': 'Officiel FPL API · fixtures', 'Niveau': 'Kamp',
             'Brug': 'Hjemme/ude, kickoff, GW og tidligere resultater'},
            {'Input': 'Officiel FPL API · element-summary', 'Niveau': 'Spiller × kamp',
             'Brug': 'Minutter, starter, xG/xA og øvrige hændelser'},
            {'Input': 'The Odds API · William Hill (valgfri)', 'Niveau': 'Kamp × marked',
             'Brug': 'Kun forsøgsvarianter; 1X2 og over/under præcis 2,5'},
        ], hide_index=True, width='stretch')
        st.markdown('**Informationsmængden ved prognosen:** en historikrække skal være '
                    'observeret senest ved prognosetidspunktet (`available_at ≤ forecast_origin_at`). '
                    'Tidligere holdkampe skal være afsluttet. Data observeret efter den officielle '
                    'GW-deadline kan ikke bruges til den aktuelle prognose. Kampdatoen alene '
                    'dokumenterer ikke historisk tilgængelighed.')
        st.markdown('En eksplicit nulminuttersrække tæller som DNP. **En manglende række gør ikke.** '
                    'Hvis historikkens nævner er ufuldstændig, eller klubtilhørsforhold er uklart, '
                    'markeres fallback til sæsonaggregater eller positionspriorer. FPL Core og '
                    'football-data.org indgår ikke i standardprognosen. Hentetiderne for valgt '
                    'datagrundlag vises i boksen **Data og hentetider** ved dit hold.')

    with st.expander('2 · Spilletid: frekvens, betingede minutter og skader'):
        st.markdown('Tidligere brugbare spiller-kampe klassificeres som start ($S$), indhop '
                    '($B$) eller eksplicit nul minutter. Med $N$ observationer og '
                    f'priorstyrke $\\kappa={config.frequency_prior_games:g}$ kamp:')
        st.latex(r'\widehat p_S=\frac{S+\kappa\pi_S}{N+\kappa},\quad '
                 r'\widehat p_B=\frac{B+\kappa\pi_B}{N+\kappa},\quad '
                 r'\widehat p_0=1-\widehat p_S-\widehat p_B.')
        st.markdown(f'Standardprioren er $\\pi_S={config.prior_start:.2f}$ for start, '
                    f'$\\pi_B={config.prior_sub:.2f}$ for indhop og '
                    f'${1-config.prior_start-config.prior_sub:.2f}$ for DNP. Formlen svarer '
                    'til en Dirichlet-posterior-middelværdi. Implementationen bruger kun '
                    'punktestimatet; parameterusikkerheden trækkes ikke fra posterioren.')
        x = worked_minutes_example(config)
        st.markdown('**Gennemregnet eksempel:** 6 komplette kampe med 4 starter, 1 indhop '
                    f'og 1 eksplicit DNP giver før skadefaktor '
                    f'`p_start = (4+0,45)/7 = {_decimal(x["p_start_before_status"])}`, '
                    f'`p_indhop = (1+0,10)/7 = {_decimal(x["p_sub_before_status"])}` og '
                    f'`p_DNP = {_decimal(x["p_dnp_before_status"])}`. Ved FPL-spillechance 75% '
                    f'ganges de to spilleudfald med 0,75: {_decimal(x["p_start_after_status"])} '
                    f'og {_decimal(x["p_sub_after_status"])}; DNP bliver '
                    f'{_decimal(x["p_dnp_after_status"])}. Faktoren er ikke en medicinsk '
                    'estimeret skadesmodel.')
        st.markdown(f'Minutter **givet** start/indhop udglattes separat mod '
                    f'{config.starter_minutes:g}/{config.sub_minutes:g} minutter med '
                    f'vægt svarende til {config.minutes_prior_games:g} observation. Eksemplet '
                    f'giver centre på {_decimal(x["start_minutes"], 1)} og '
                    f'{_decimal(x["sub_minutes"], 1)} minutter. Scenarier bruger afrundede '
                    'normaltræk omkring centrene (standardafvigelse 8 ved start, 9 ved indhop), '
                    'afgrænset til 1–90 og 1–59 minutter.')
        st.warning('**Kendt svaghed:** afgrænsningen ved 90 trækker gennemsnittet ned. En spiller, '
                   'der altid spiller hele kampen, har et center på omkring 89 minutter, men '
                   'næsten halvdelen af normaltrækkene ligger over 90 og klippes til 90. '
                   'Gennemsnittet bliver derfor omkring 86 minutter. Det passer med, at '
                   'den tidligere model undervurderer faste spilleres minutter med 1–3 minutter i GW8–10.')
        st.markdown('**Sådan gjorde v3:** Modellen lærte af to hele sæsoner, hvad der faktisk '
                    'afgør, om en spiller starter: især minutterne i de seneste kampe, og hvor mange kampe i træk '
                    'han har misset. Den regner for sig på næste runde og på runder længere fremme, fordi en '
                    'startplads er mindre sikker om en måned. Holdenes angreb og forsvar måles på xG frem for mål '
                    'og justeres for de modstandere, de har mødt.')
        st.caption('Se notes/model_v3.md for træning og test.')
        st.caption('Manglende kampvis historik bruger aktuelle sæsonaggregater som proxy, '
                   'hvis de findes; ellers eksplicitte priors. Ukendt skadechance ved visse '
                   f'FPL-statusser giver faktor {_decimal(config.injury_unknown_factor, 2)}. Fremtidige '
                   'skadeforløb er synlige planlægningsscenarier, ikke forudsagte raskmeldinger.')

    with st.expander('3 · Spillerintensiteter og holdmål'):
        st.markdown('Spillerens kampvise **xG og xA** bruges som henholdsvis mål- og '
                    'assistintensitet. For hændelse $k$, observeret sum $C_{ik}$ og '
                    'eksponering $E_i$ i 90-minuttersenheder:')
        st.latex(r'\widehat r_{ik}=\frac{C_{ik}+\alpha\pi_{k,\mathrm{pos}(i)}}'
                 r'{E_i+\alpha},\qquad \alpha=3.')
        st.markdown('Prioren svarer til tre fulde kampe med positionens standardrate. '
                    'For mål/assists er $C$ forventede hændelser (xG/xA), ikke faktiske '
                    'scoringer. Andre hændelser udglattes fra deres egne observerede antal.')
        st.dataframe(_position_priors(config), hide_index=True, width='stretch')
        st.markdown(f'Holdstyrke estimeres fra tidligere **scorede og indkasserede mål**. '
                    f'Ligagennemsnittet er $m=({config.home_goals:.2f}+'
                    f'{config.away_goals:.2f})/2$. Med $k={config.team_prior_games:g}$ '
                    'pseudokampe er $A_t=(GF_t+km)/(n_t+k)/m$ og '
                    '$D_t=(GA_t+km)/(n_t+k)/m$. Kampens målrater er:')
        st.latex(r'\lambda_H=\operatorname{clip}(H A_H D_A,\,0.15,\,4.5),\qquad '
                 r'\lambda_A=\operatorname{clip}(A A_A D_H,\,0.15,\,4.5).')
        st.markdown(f'Her er hjemme-/udebasis $H={config.home_goals:.2f}$ og '
                    f'$A={config.away_goals:.2f}$. Spillerens standard-intensitet for mål '
                    'og assists multipliceres med $\\lambda_{eget\\ hold}/m$ '
                    f'(angrebsskala {config.attack_scale:g}). Det kan delvis tælle '
                    'holdstyrke dobbelt, fordi spillerens xG/xA allerede er opnået på '
                    'det samme hold. Denne justering er endnu ikke særskilt kalibreret.')

    with st.expander('4 · Monte Carlo, odds og pointfordeling'):
        st.markdown('For hvert scenarie trækkes først spilletid. Mål og assists følger '
                    '**uafhængige Poisson-antal** med intensitet '
                    '$\\widehat r_{ik} M_i/90$ gange kampens angrebsfaktor. Holdenes mål '
                    'trækkes separat som Poisson med rater $\\lambda_H,\\lambda_A$. '
                    'Deres måltidspunkter deles af holdkammerater, så clean sheets er '
                    'korrelerede. Spillernes minutter og egne mål/assists danner derimod '
                    'ikke en fælles, konsistent holdopstilling.')
        st.markdown('**FPL-point beregnes inde i hvert scenarie:** 1 for at spille og '
                    'yderligere 1 ved mindst 60 minutter; mål giver 10/6/5/4 for '
                    'målmand/forsvarer/midtbane/angriber, assists 3. Clean sheet kræver '
                    'mindst 60 minutter og ingen indkasserede mål i spillerens relevante '
                    'interval (4 for målmand/forsvarer, 1 for midtbane). Kort, redninger, '
                    'defensive bidrag og øvrige FPL-komponenter følger samme pointkode. '
                    'Bonus er en begrænset binomialtilnærmelse, ikke en fælles BPS-rangering.')
        st.latex(r'\widehat{xP}_{ig}=R^{-1}\sum_{s=1}^{R}Y_{ig}^{(s)},\qquad '
                 r'\widehat P(\mathrm{DNP})=R^{-1}\sum_{s=1}^{R}'
                 r'\mathbf1\{M_{ig}^{(s)}=0\}.')
        st.markdown('Dobbeltrunder summerer point fra begge kampe. Percentilerne kommer '
                    'fra samme fordeling som xP. Fast seed gør simulationen reproducerbar, '
                    'men siger intet om kalibrering eller modelusikkerhed.')
        st.markdown('**Valgfri oddsvariant:** William Hills komplette 1X2 og over/under '
                    'præcis 2,5 omregnes ved normalisering af inverse decimalodds '
                    '**inden for hvert marked**. Positive Poisson-målrater tilpasses de fem '
                    'markedssandsynligheder ved mindste kvadrater:')
        st.latex(r'q_j=\frac{1/o_j}{\sum_{\ell\in marked}1/o_\ell},\qquad '
                 r'(\widehat\lambda_H,\widehat\lambda_A)='
                 r'\arg\min_{\lambda_H,\lambda_A>0}\sum_{j=1}^{5}'
                 r'(P_j^{Poisson}-q_j)^2.')
        st.markdown('Ugyldigt marked, tvetydig kampmatch, maksimal sandsynlighedsfejl '
                    'over 0,06 eller odds hentet efter prognose/deadline giver eksplicit '
                    'baseline-fallback. **Angreb og forsvar** ændrer clean sheets og '
                    'indkasserede mål og fordeler desuden forventede '
                    'holdmål proportionalt med spillerens xG/xA-rate × forventet spilletid; '
                    'hændelser trækkes stadig individuelt. Bookmakerens `last_update` '
                    'er ikke dokumenteret publikationstid; lokal hentetid styrer tilgængelighed.')

    with st.expander('5 · Optimering af trup, XI og transfers'):
        st.markdown('**Forecasting og beslutning er adskilt.** For hver mulig mængde '
                    'transfers nu (0, 1, 2, …) løser en MILP (mixed-integer linear '
                    'programming) en *åben* plan for op til fire GWs: truppen kan ændres '
                    'igen i senere GWs, men alle beslutninger planlægges med dagens '
                    'informationssæt. En hurtig surrogatmålfunktion summerer xP for XI '
                    'og anfører, plus 0,1 × bænkens xP, minus pointfradrag. Den modellerer '
                    'bank og faktiske salgsværdier, gratis transfers, trupstørrelse og '
                    'positioner samt højst tre spillere pr. klub.')
        st.markdown('For hver **fastlagt trup i hver GW** gennemsøges lovlige XI, '
                    'bænkerækkefølger og anfører/vice på planlægningsscenarier. Autosubs '
                    'og manuelt valgte chips indgår her. Den raffinerede målværdi er '
                    'gennemsnitlige holdpoint minus hits på disse scenarier. Den viste '
                    'gevinst mod uændret hold måles på **separate evalueringsscenarier** '
                    'under de samme prognoser. Opstillingen vælges før udfaldet, aldrig '
                    'med kampresultatet kendt.')
        st.caption('Dette er en risikoneutral pointmålsætning, ikke en vurdering af '
                   'rang, ejerskab eller personlige præferencer. Solver-gap gælder kun '
                   'den lineære kandidatsøgning, ikke et bevis for globalt optimal '
                   'transferstrategi med autosubs. Fremtidige priser antages faste; '
                   'ukendt fremtidig information har ingen værdi i planen, så den bør '
                   'genberegnes efter nye nyheder.')

    with st.expander('6 · Evaluering, identifikation og Begrænsninger'):
        st.markdown('Retrospektiv evaluering bruger kronologiske splits: tidligere '
                    'kampe estimerer parametre, senere endelige spiller-GW-point er mål. '
                    'En simpel reference er spillerens tidligere pointgennemsnit på '
                    '**præcis samme evalueringsrækker**. Point og minutter vurderes med '
                    'MAE/RMSE, DNP med Brier-score og pointfordelingen med CRPS.')
        st.markdown('Det er **ikke** automatisk en strikt historisk før-deadline-test: '
                    'nogle historiske kampdata blev først hentet senere. Aktuelle odds, '
                    'pris/status og slut-sæsonaggregater må ikke være historiske inputs. '
                    'En prospektiv test kræver gemte før-deadline-prognoser og senere '
                    'officielle slutresultater.')
        st.markdown('Fordelingerne er endnu ikke dokumenteret kalibrerede. Uafhængige '
                    'spiller-minutter, skader, bonus og manglende fælles hold-XI kan give '
                    'systematiske fejl. Gemte sammenligninger og faktisk efterkontrol '
                    'findes på siden **Udvikling**; intet eksperiment bliver '
                    'automatisk ny standard.')

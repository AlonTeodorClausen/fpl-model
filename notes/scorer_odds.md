# Målscorer-odds: samles, bruges ikke endnu

Besluttet 24. december 2026, før GW17-deadline. Autopiloten gemmer odds på, om en spiller scorer eller laver assist. **De påvirker ingen prognose og intet råd.** Først når de har bestået testen nedenfor, må de blive et tilvalg.

## Hvad der hentes

- The Odds API med brugerens egen nøgle: markederne `player_goal_scorer_anytime` og `player_assists`, region `us`. Kilden har kun amerikanske bookmakere til spillerodds.
- Kun kampe i den kommende runde, og kun de sidste 36 timer før deadline, på samme tid som kampodds.
- **Pris:** 2 opslag pr. kamp, altså cirka 20 pr. hentning og højst 30. Listen over kampe er gratis. Hentningen stopper, før der er under 100 opslag tilbage i måneden, så kampoddsene til rådet altid har plads.
- **Gemmes** som egen kilde, `the_odds_api_players`, i `data/raw`. De læses aldrig som kampodds. En fejl stopper aldrig autopiloten.

## Hvad vi ved på forhånd

- Oddsene gælder normalt kun, hvis spilleren er med. De siger derfor noget om mål, ikke om startopstillingen.
- I én kamp, Newcastle – Manchester City i GW17, var de næsten enige med v4 (korrelation 0,97). Gevinsten ventes derfor at være lille.
- Kilden har odds for 2024/25 og 2025/26, men ingen på to prøvedatoer i 2023/24. To sæsoner med begge markeder koster cirka 15.200 opslag. Det kræver en betalt måned og er fravalgt indtil videre.

## Test, låst før den første runde

For hver kamp bruges de sidst gemte odds før FPL-deadline. En spiller er med, hvis mindst to bookmakere har odds på spilleren, og spilleren fik mindst ét minut.

1. **Odds til mål:** medianen af 1/pris bliver til forventede mål, −ln(1 − chance). Alle tal i en runde ganges med samme faktor, så summen passer med modellens sum for de samme spillere. Det fjerner bookmakernes fortjeneste.
2. **Modellen:** forventede mål i `component_v4_odds`, hvis spilleren er med, fra den sidst gemte prognose før deadline.
3. **Kandidaten:** det geometriske gennemsnit af de to. Vægten er en halv, som for kampodds, og må ikke justeres bagefter.
4. **Mål:** gennemsnitlig Poisson-fejl på de mål, spillerne faktisk scorede. Usikkerheden findes ved at trække hele runder.

**Afgørelse:** først efter GW28 og sidste gang efter GW38. Er hele 97,5 %-intervallet for kandidat minus modellen under 0, bygges den som tilvalg og testes på point efter protokollen. Ellers bruges oddsene ikke. Runder uden gemte odds før deadline tæller ikke, og der skal være mindst otte.

Assists vurderes på samme måde for sig. FPL giver flere assists end den officielle statistik, men den fælles faktor pr. runde retter niveauet.

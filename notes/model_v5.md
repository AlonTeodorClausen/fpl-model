# Model v5: spilletid lært af FPL's egen status

28. december 2026. Reglerne under "Afgørende test" er skrevet og gemt, før v5 er kørt på 2025/26 eller på denne sæson.

## Problemet

v4 er lært på sæsoner uden skadesnyt. Den ser kun, at en spiller manglede i en kamp, og ikke hvorfor. Det giver to fejl i appen:

1. **Spillere, der vender tilbage, ligner spillere, der er vraget.** Faste spillere, som FPL havde meldt klar igen, startede i 55 % af tilfældene. v4 sagde 23 % (388 tilfælde i 2023/24 og 2024/25).
2. **Skadede bliver talt ned to gange, og for længe.** Først i kamphistorikken og så med FPL's procent. En spiller på 0 % står på nul i alle fire runder i planen, også når FPL skriver, at karantænen slutter i næste uge. To runder senere startede 72 % af de faste spillere med karantæne.

## Hvad er nyt?

Kun spilletiden. Mål, assists, bonus, holdstyrke og odds er v4's og er ikke rørt.

Chancerne for at starte, blive skiftet ind og spille hele kampen læres nu af kamphistorikken **og** FPL's status på én gang. De nye tegn:

- FPL's chance, og om spilleren er skadet, i tvivl eller i karantæne
- hvor gammel nyheden er, og om den forklarer de kampe, spilleren mangler
- FPL's dato for tilbagekomst i forhold til kampen
- hvor fast spilleren var før fraværet, hvor længe det varede, og hvor mange kampe der er gået siden
- om fraværet var en karantæne (rødt kort, eller 5, 10 eller 15 gule)
- om konkurrenterne på samme plads og andre faste spillere på holdet er klar eller ude

Der er egne modeller for næste runde og for en, to og tre runder frem, og én fælles for runderne derefter. Regnemåden er som i v4: halvt regression, halvt beslutningstræer (nu 250 mindre træer i stedet for 140).

## Kilden

[fplcache](https://github.com/Randdalf/fplcache) (Unlicense) har gemt FPL's offentlige data fire gange om dagen siden 2021. `scripts/fetch_status_history.py` henter én fil pr. runde: den sidste mindst to timer før deadline. Det er samme slags viden, som autopiloten har i sin sidste kørsel.

## Udviklingssæsonerne, 2023/24 og 2024/25

Hver sæson er scoret af en model, der er lært uden den. v4 får FPL's procent ganget på, som i appen. CRPS er fejlen på hele pointfordelingen; lavere er bedre.

| | v4 | v5 | Forskel (95 %) | Bedre i |
|---|---:|---:|---:|---:|
| Næste runde, alle | 0,6443 | 0,6341 | −0,0102 (−0,0117 til −0,0087) | 68 af 70 |
| Næste runde, faste | 1,4285 | 1,4157 | −0,0127 (−0,0175 til −0,0081) | 52 af 70 |
| 1–3 runder frem, alle | 0,7201 | 0,7015 | −0,0184 (−0,0205 til −0,0162) | 68 af 68 |
| 1–3 runder frem, faste | 1,5096 | 1,4773 | −0,0321 (−0,0391 til −0,0259) | 64 af 68 |
| Meldt klar igen, næste runde | 1,5713 | 1,2300 | −0,2903 (−0,3765 til −0,2020) | 52 af 67 |

Hver gruppe af tegn er prøvet fjernet for sig. Uden rivalernes status, uden spillerens historie før fraværet eller uden datoerne blev startchancerne sikkert dårligere.

## Afgørende test

Modellen er låst: ingen tal må ændres, efter testen er set.

**Test A, 2025/26, GW4–38** (`scripts/model_v5_backtest.py --test finished`). v5 er lært på 2022/23 (fra GW20), 2023/24 og 2024/25, og v4-delen er den samme som i v4's test. 3.000 scenarier, seed 42. Sammenligningen er v4 med FPL's procent, som i appen. v5 består, hvis alle fem krav holder:

- CRPS for alle spillere i næste runde er lavere end v4's, og hele 95 %-intervallet er under 0
- CRPS for alle spillere 1–3 runder frem er lavere end v4's, og hele 95 %-intervallet er under 0
- CRPS for faste spillere i næste runde er ikke højere end v4's
- fejlen på de forventede point (RMSE) for faste spillere er ikke højere end v4's
- 80 %-intervallet for faste spillere rammer mellem 70 % og 92 %

**Test B, denne sæson fra GW4** (`--test running`). Her bruges præcis den fil, appen får: samme opskrift, nu også lært på 2025/26. Der er få runder, så i de to første krav skal gennemsnittet blot være under v4's. De øvrige krav er de samme.

**Transferspillet på 2025/26** køres med 20 hold og vises, uanset hvad det siger. Er v5 dårligere end v4 i gennemsnit, anbefales skiftet ikke.

Forbehold: 2025/26 har tidligere afgjort v3, oddsene og v4, og jeg målte v4's fejl ved comebacks på alle tre sæsoner, før v5 blev bygget. Sæsonen er altså ikke helt frisk. Ingen af v5's dele er valgt ud fra den. Test B er frisk, men lille. Den endelige dom er de kommende runder.

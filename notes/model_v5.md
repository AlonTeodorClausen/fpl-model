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

## Resultat (28. december 2026)

**Begge test er bestået på alle fem krav.** Hver er kørt én gang, og intet er ændret bagefter.

**Test A, 2025/26**

| | v4 | v5 | Forskel (95 %) | Bedre i |
|---|---:|---:|---:|---:|
| Næste runde, alle | 0,6203 | 0,6117 | −0,0086 (−0,0108 til −0,0065) | 35 af 35 |
| Næste runde, faste | 1,5033 | 1,4908 | −0,0131 (−0,0187 til −0,0082) | 26 af 35 |
| 1–3 runder frem, alle | 0,6983 | 0,6802 | −0,0177 (−0,0208 til −0,0147) | 34 af 34 |
| 1–3 runder frem, faste | 1,5952 | 1,5603 | −0,0344 (−0,0416 til −0,0274) | 34 af 34 |
| Meldt klar igen, næste runde | 1,5205 | 1,2665 | −0,3323 (−0,5479 til −0,1539) | 25 af 35 |
| Ude nu, 1–3 runder frem | 0,8256 | 0,5561 | −0,2865 (−0,3327 til −0,2428) | 34 af 34 |

RMSE for faste spillere faldt fra 3,084 til 3,070, og 80 %-intervallet ramte 88 %. Med odds er v5 bedre end v4 i 34 af 35 runder.

**Test B, denne sæson, GW4–16**

| | v4 | v5 | Forskel (95 %) | Bedre i |
|---|---:|---:|---:|---:|
| Næste runde, alle | 0,7319 | 0,7220 | −0,0099 (−0,0124 til −0,0075) | 13 af 13 |
| Næste runde, faste | 1,5707 | 1,5579 | −0,0132 (−0,0197 til −0,0064) | 10 af 13 |
| 1–3 runder frem, alle | 0,8072 | 0,7868 | −0,0196 (−0,0227 til −0,0158) | 12 af 12 |
| 1–3 runder frem, faste | 1,6044 | 1,5757 | −0,0275 (−0,0386 til −0,0169) | 12 af 12 |

RMSE for faste spillere faldt fra 3,123 til 3,110, og 80 %-intervallet ramte 88 %.

**Skævheden er væk.** v4 gav spillere, der var meldt klar igen, 1,24 point for lidt i 2025/26. v5 rammer 0,14 over. Faste spillere fik 0,12 for lidt af v4 og 0,02 for meget af v5.

**Den gennemsnitlige pointfejl (MAE) er lidt større:** 0,949 mod 0,922 for alle og 2,265 mod 2,233 for faste. MAE belønner et gæt, der ligger for lavt, fordi de fleste runder giver få point. Rådene bygger på gennemsnittet, og det måles af RMSE, som er bedre.

**Transferspillet** (`scripts/season_replay.py`, alle modeller kender FPL's status før deadline)

| Point GW5–38 | 2023/24 (10 hold) | 2024/25 (10 hold) | 2025/26 (20 hold) |
|---|---:|---:|---:|
| Ingen transfers | 1533 | 1462 | 1590 |
| Simpel form | 1912 | 1698 | 1819 |
| v4 | 2016 | 1947 | 1921 |
| v4 med odds | | | 1941 |
| v5 | 2035 | 1940 | 1905 |
| v5 med odds | | | 1895 |

- v5 mod v4 på 2025/26: −16 (95 % −63 til +26), bedst for 9 af 20 hold. Over alle tre sæsoner: −2 (−35 til +30).
- v5 med odds mod v4 med odds: −46 (−105 til +7), bedst for 3 af 20 hold.
- v5 mod simpel form: +86 (+11 til +158). v4 mod simpel form: +102 (+28 til +180).
- v4 med odds mod v4: +20 (−13 til +65).
- v5 lover mindre og holder mere: 87 % af den lovede gevinst kom i 2025/26 mod v4's 79 %. Over de tre sæsoner 91 % mod 77 %.

## Beslutning

**v4 bliver ved med at give rådene. v5 kører med på prøve.** Reglen ovenfor siger, at skiftet ikke anbefales, når v5 er dårligere i transferspillet, og den er skrevet før testen. v5's prognoser er klart bedre, men det er ikke blevet til flere point. Forskellen i point er mindre end tilfældighederne, så testen viser heller ikke, at v5's råd er dårligere. v5 gemmes hver runde og måles på GW18–21 ([protokollen](evaluation_protocol.md)).

Appen skrev før, at cirka 90 % af v4's lovede gevinst holder. Det var målt uden skadesnyt. Målt som i appen er det cirka 80 %, og det skriver den nu.

## Længere frem

På udviklingssæsonerne (14 startrunder, modeller lært uden sæsonen) var v5 bedre end v4 i alle 14, både fem og otte runder frem: CRPS 0,783 → 0,750 og 0,827 → 0,792 for alle spillere. v4 havde her kun FPL's procent. Siden Lang plan giver v4 også FPL's datoer, og den udgave er ikke sammenlignet. Lang plan er derfor uændret.

## Alle modeller med den samme skadesviden

`scripts/documentation_figures.py` måler alle modeller på test A's 23.106 rækker. Alle kender FPL's status før deadline. Det simple gennemsnit er spillerens point pr. kamp gange FPL's procent.

| | v5 med odds | v5 | v4 med odds | v4 | v3 | Første model | Simpelt gennemsnit |
|---|---:|---:|---:|---:|---:|---:|---:|
| RMSE, alle | 1,896 | 1,899 | 1,906 | 1,910 | 1,925 | 1,962 | 2,002 |
| RMSE, faste | 3,060 | 3,070 | 3,073 | 3,084 | 3,101 | 3,112 | 3,205 |

Tallene kan ikke sammenlignes med dem i [model_v4.md](model_v4.md), hvor ingen kendte skaderne. Med skadesviden bliver det simple gennemsnit også bedre, så forspringet ser mindre ud her.

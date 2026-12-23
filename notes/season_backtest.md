# Test på hele sæsoner

Formålet er at afgøre med langt flere runder end tre, om prognoserne er gode, og om transferrådene giver point.

## Data

Vaastav Anand, [FPL Historical Dataset](https://github.com/vaastav/Fantasy-Premier-League/) (MIT), fastlåst version `7ca01d38`. Hent med `scripts/fetch_history.py`; filerne bliver lokalt. Brugt: 2023/24, 2024/25 og 2025/26, i alt 114 runder. 2022/23 er udeladt, fordi startere og xG mangler i GW1–15.

Kontrolleret: 380 kampe pr. sæson, alle afsluttet; 22 startere pr. kamp; ingen uoverensstemmelser i runde, kampstart eller modstander. Ti rene kopier i 2025/26 og 322 manager-rækker i 2024/25 er fjernet.

## Sådan ligner testen virkeligheden

Ved hver deadline fjernes alt, der skete senere, også resultater af senere kampe. En automatisk test ændrer fremtiden og kontrollerer, at prognosen er præcis den samme.

Forskelle fra virkeligheden:

- **Ingen skadesnyheder.** Kilden gemmer ikke, hvad FPL skrev før hver deadline. Både prognoser og transfers er derfor dårligere stillet end i appen.
- Deadline sættes til 90 minutter før rundens første kamp.
- Før 2025/26 gav defensive bidrag ikke point. De er slået fra i de sæsoner.
- Spillere, der har skiftet klub eller mangler rækker, får ingen prognose, som i den almindelige evaluering.

## Del 2: giver transferrådene point? Fastlagt før kørslen

- **Hold:** 10 tilfældige lovlige hold pr. sæson ved GW5, udtrukket efter hvor mange managers der ejede spillerne, med en pris på £96–100m. Altså typiske hold, ikke modellens egne.
- **Forløb:** GW5–38. Én gratis transfer pr. runde, højst fem opsparet, højst to pr. runde. Ingen pointfradrag og ingen chips. Rigtige priser og FPL's salgsregel.
- **Beslutning:** appens optimering på summen af de næste fire runders forventede point. Transferen med den højeste målværdi vælges, også når gevinsten er lille, præcis som i appen.
- **Strategier:** (1) ingen transfers, (2) simpel form: hver spillers pointgennemsnit, (3) standardmodellen, (4) v2.1. Hver strategi vælger selv XI og anfører; "ingen transfers" bruger v2.1 til det.
- **Primært mål:** samlede point pr. sæson for v2.1 minus simpel form. Det svarer på, om modellen er bedre end at følge med i tabellen over point.
- **Sekundært:** v2.1 minus v1, og forventet mod faktisk gevinst pr. transfer over fire runder, delt op efter hvor stor modellen troede gevinsten var.
- Forventet gevinst måles på samme måde som faktisk: forskellen mellem den købte og den solgte spillers point i de fire runder.
- Resultatet rapporteres, uanset hvad det viser. Regler, hold og modeller ændres ikke bagefter.

## Resultater, 23. december 2026

### Del 1: prognoserne (`artifacts/season_backtest/20261223T122623Z`)

GW4–38 i tre sæsoner: 105 runder og 65.189 spillerrunder, heraf 14.110 for faste spillere. 1.000 scenarier, seed 42.

| | v1 | v2.1 | Simpelt gennemsnit |
|---|---:|---:|---:|
| Point-CRPS, alle | 0,738 | **0,709** | |
| Point-MAE, alle | 1,183 | **1,098** | 1,127 |
| Point-CRPS, faste | 1,635 | **1,609** | |
| Minut-MAE, faste | 24,0 | **21,1** | 21,6 |
| Minut-bias, faste | +3,0 | +5,9 | |
| Brier for 0 minutter, alle | 0,120 | **0,107** | |

- v2.1 har lavere point-CRPS end v1 i **105 af 105 runder** (forskel −0,029; 95 %-interval −0,032 til −0,026) og lavere minutfejl for faste spillere i 105 af 105.
- v1 er dårligere end det simple gennemsnit målt på point-MAE. Det er v2.1 ikke.
- v2.1 overvurderer faste spilleres minutter med 5,9. Det er 2,96 længere fra 0 end v1, og blokeringsgrænsen i evalueringsprotokollen er 3. v2.1 kan altså blive blokeret på GW17–20 alene på grund af tilfældig variation omkring den grænse.
- Dækningen af 80 %-intervallet er 0,92 for alle og 0,83 for faste.

### Del 2: transferrådene (`artifacts/season_replay/20261223T122948Z`)

10 hold i hver af tre sæsoner, GW5–38, 500 scenarier. Point uden chips og pointfradrag.

| Strategi | 2023/24 | 2024/25 | 2025/26 | Snit |
|---|---:|---:|---:|---:|
| Ingen transfers | 1528 | 1469 | 1587 | 1528 |
| Simpel form | 1912 | 1698 | 1808 | 1806 |
| Standardmodel | 1858 | 1715 | 1839 | 1804 |
| v2.1 | 1908 | 1758 | 1815 | 1827 |

| Forskel pr. sæson | Snit | 95 %-interval | Bedst i antal hold |
|---|---:|---:|---:|
| **v2.1 − simpel form (primært mål)** | **+21** | **−31 til +71** | **14 af 30** |
| v2.1 − v1 | +22 | −11 til +55 | 19 af 30 |
| v1 − simpel form | −2 | −52 til +47 | |
| v2.1 − ingen transfers | +299 | +216 til +384 | 29 af 30 |

Intervallerne kommer fra gentagen udtrækning af blokke på fire runder. Hold i samme sæson møder de samme kampe og er ikke uafhængige.

**Konklusion:** det betaler sig klart at lave transfers. Der er ikke dokumentation for, at modellen vælger dem bedre end et simpelt pointgennemsnit. En prøvekørsel med ét hold pr. sæson viste +151 og var altså held.

**Den lovede gevinst er for høj.** Over fire runder blev 60 % af v2.1's forventede gevinst til virkelighed (7,7 forventet, 4,6 faktisk pr. beslutning) og 65 % af v1's. Det er forventeligt, når man vælger den bedste blandt hundredvis af usikre tal, men appen retter ikke for det i dag.

**Hvor fordelen findes (undersøgt bagefter, ikke fastlagt på forhånd):** de 20 spillere, v2.1 sætter højest i hver runde, scorede 4,64 point i snit mod 4,40 for v1's og 4,32 for pointgennemsnittets. Modellen er altså bedre til at udpege spillere én runde frem. Fordelen forsvinder i transferbeslutningen, som ser fire runder frem og næsten altid bruger sin transfer.

### Hvad det betyder for trin 3

1. Forventet gevinst skal skaleres ned, så appen ikke lover for meget.
2. En transfer skal være mere værd end at gemme den. I testen blev der brugt 34 af 34 mulige.
3. Prognosen flere runder frem skal forbedres, især holdstyrke og modstander.

Nye idéer må udvikles på 2023/24 og 2024/25 og afgøres én gang på 2025/26. Den sæson er allerede brugt i tabellerne ovenfor, så den er ikke helt uberørt; endelig bekræftelse kommer fra autopilotens runder.

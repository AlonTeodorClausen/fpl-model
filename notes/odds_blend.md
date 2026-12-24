# Model v3 med odds

Udviklet på 2023/24 og 2024/25. Regler og indstillinger er fastlagt 24. december 2026, før blandingen er kørt på 2025/26.

## Idéen

Model v3 har sit eget bud på, hvor mange mål hvert hold scorer. Bookmakerne har deres, som også kender skader, hvile og form. Kombimodellen bruger begge:

- **Næste runde:** holdets forventede mål er midt imellem modellen og oddsene (geometrisk gennemsnit, vægt 0,5). Spillerens mål og assists ændres med samme faktor som holdets, og clean sheets følger modstanderens.
- **Senere runder:** der findes sjældent odds endnu. Det, oddsene sagde om de to hold i næste runde, flytter derfor holdenes styrke, halvt på angrebet og halvt på det forsvar, det mødte (`CARRY = 1`).
- **Spilletid ændres aldrig af odds.** Mangler en kamp odds, bruges v3 alene i den kamp.

Oddsene omregnes til mål med den eksisterende metode i `defensive_odds.py` (kampresultat og over/under 2,5 mål, uden bookmakerens margin).

## Data

[football-data.co.uk](https://www.football-data.co.uk/) har gennemsnitlige odds for alle 1.140 kampe. Ifølge kildens noter er de indsamlet fredag eftermiddag for weekendkampe og tirsdag eftermiddag for midtugekampe. Testen antager kl. 16 britisk tid og bruger kun odds, der dermed var samlet ind før rundens deadline. Kampe uden regnes med v3 alene. Slutodds bruges aldrig.

## Hvad udviklingen viste

GW4–38 i begge sæsoner. Lavere er bedre.

| Vægt på odds | Målfejl i kampe 2023/24 | 2024/25 | Point-CRPS, faste spillere |
|---|---:|---:|---:|
| 0 (v3 alene) | 1,4932 | 1,6959 | 1,5123 |
| 0,25 | 1,4784 | 1,6871 | 1,5099 |
| **0,50** | 1,4692 | 1,6829 | 1,5094 |
| 0,75 | 1,4655 | 1,6837 | 1,5093 |
| 1 (kun odds) | 1,4672 | 1,6895 | 1,5121 |

Målfejl er den gennemsnitlige negative log-likelihood pr. kamp. 0,5 er valgt som midten af et fladt optimum. For de næste tre runder gav 0,5 med fuld overførsel 1,4942 og 1,6775 mod 1,5022 og 1,6822 for v3 alene.

Gevinsten på spillerpoint er lille: −0,0031 for faste spillere (95 % −0,0066 til +0,0003), selv på de sæsoner, vægten er valgt på.

## Afgørelsen på 2025/26: fastlagt på forhånd

Kørt én gang med `scripts/odds_backtest.py`: GW4–38, 1.000 scenarier, seed 42, samme spillere for begge modeller. Sæsonen har før været brugt til at afgøre v3, men aldrig sammen med odds.

**Hovedmål:** forskel i point-CRPS for faste spillere i næste runde, kombi minus v3, med 95 %-interval ved at trække hele runder.

- **Bedre:** hele intervallet er under 0.
- **Mindst lige så god:** gennemsnittet er højst 0, og intervallets øvre grænse er under +0,0075 (0,5 % af v3's fejl).
- **Ellers ikke bestået.**

**Krav:** 80 %-dækning for faste spillere mellem 0,70 og 0,90, og point-CRPS for alle spillere højst 0,003 dårligere.

**Konsekvens:** Består den, kan odds vælges til i appen. Består den ikke, bliver den et forsøg i Transferlaboratoriet. I begge tilfælde gemmes v3 uden odds stadig hver runde, så afgørelsen på GW17–20 ikke påvirkes.

**Rapporteres også, uden at afgøre noget:** målfejl i kampe for næste runde og de tre følgende, og point GW5–38 for 20 hold, der følger modellens transferråd, efter samme regler som i [testen på hele sæsoner](season_backtest.md).

## Resultat på 2025/26, kørt én gang 24. december 2026

**Afgørelse: bedre** (`artifacts/odds_backtest/20261224T093855Z`, reglerne i commit `579eedd`). 343 af 350 kampe havde odds før deadline.

| | v3 | v3 med odds | Forskel (95 %) |
|---|---:|---:|---:|
| Point-CRPS, faste spillere | 1,5819 | **1,5714** | −0,0104 (−0,0147 til −0,0059) |
| Point-CRPS, alle | 0,6508 | **0,6484** | −0,0025 (−0,0036 til −0,0012) |
| Point-MAE, alle | 0,9935 | **0,9907** | |
| 80 %-dækning, faste | 0,843 | 0,843 | krav 0,70–0,90 ✓ |
| Målfejl i kampe, næste runde | 1,8155 | **1,7924** | |
| Målfejl i kampe, 1–3 runder senere | 1,8163 | **1,8048** | |

Bedre i 27 af 35 runder for faste spillere og 26 af 35 for alle. Forbedringen er sikker, men lille: 0,7 % mindre fejl for faste spillere. På udviklingssæsonerne var den kun en tredjedel så stor, så regn med noget midt imellem.

**Transferråd, 20 hold** (`artifacts/season_replay/20261224T093905Z`):

| Strategi | Point GW5–38 |
|---|---:|
| Ingen transfers | 1586 |
| Simpel form | 1819 |
| v3 | 1854 |
| v3 med odds | 1867 |

+13 mod v3 (95 % −28 til +56), bedst for 11 af 20 hold. Det er altså ikke dokumenteret, at odds giver flere point. 58 % af den lovede gevinst holdt, mod 55 % uden odds.

## I appen

- **Mit hold** har valget **Regn med bookmakernes odds**. Det er slået fra, til brugeren vælger det, og det huskes i `data/processed/preferences.json`. Autopiloten gemmer begge prognoser, så skiftet kræver ingen beregning.
- **Odds hentes** fra The Odds API med brugerens egen nøgle, ét opslag pr. autopilotkørsel de sidste 36 timer før deadline. Der bruges medianen af mindst tre bookmakeres kampodds og af alle priser på over/under 2,5 mål. Odds ældre end 48 timer bruges ikke.
- **Forskel fra testen:** testen brugte football-data.co.uk's gennemsnitlige odds fra fredag eller tirsdag. I appen er det medianen fra en anden kilde og typisk tættere på deadline.

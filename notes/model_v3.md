# Model v3

Udviklet på 2023/24 og 2024/25. Fastlagt 23. december 2026, før modellen er kørt på 2025/26.

## Hvad der er nyt

1. **Spilletid lært af data.** Tre små logistiske modeller giver chancen for at starte, for at komme ind, når spilleren ikke starter, og for at spille hele kampen. De bruger de seneste tre kampe, vægtede gennemsnit med halveringstid på 2 og 5 kampe, sæsonens startandel, antal missede kampe i træk og position. Der er ét sæt pr. antal runder frem (0–3), fordi en startplads er mindre sikker om en måned end i næste runde. Trænet på 162.038 rækker med `scripts/train_minutes_v3.py`; koefficienterne ligger i `src/fpl_model/minutes_v3.json`. Minutter givet rolle er som i v2.1.
2. **Holdstyrke på xG.** Hvert holds angreb og forsvar måles på 80 % xG og 20 % mål, justeret for modstandere. Nyere kampe vægter mest (halveringstid 10 kampe), og alle trækkes mod gennemsnittet med 4 kampe.
3. **Spillerens rate justeres kun for modstander og bane,** ikke for eget hold, fordi hans xG allerede indeholder holdets angreb.
4. **Tålmodighed.** En gratis transfer bruges kun, hvis den er mindst 4 point mere værd over fire runder end at gemme den. Har man fem, er den første gratis at bruge.

Alt andet er som i standardmodellen.

## Hvad udviklingen viste

Hver anden runde, GW5–35, i de to sæsoner. "Top 20" er de 20 spillere, modellen sætter højest over fire runder.

| | v1 | v2.1 | v3 |
|---|---:|---:|---:|
| Point-CRPS, næste runde | 0,745 | 0,717 | 0,673 |
| Korrelation med faktiske point over 4 runder | 0,419 | 0,456 | 0,507 |
| Top 20, lovet pr. runde | 5,23 | 5,32 | 4,23 |
| Top 20, faktisk pr. runde | 4,18 | 4,25 | 4,32 |
| Minutbias, spillere med mindst 45 minutter i snit | +3,8 | +5,5 | +0,3 |

Afprøvede variationer, der ikke gjorde en målbar forskel, og som derfor ikke blev valgt: xG-vægt 0,5 og 1,0; halveringstid 20; stærkere prior for hold og spillere; at gange spillerens rate med eget holds styrke.

Transfers, 10 hold pr. sæson: v3 slog pointgennemsnittet med 98 point (95 % +18 til +172). Tålmodighed på 1, 2, 3, 4, 5, 6 og 8 point gav +14, +27, +35, +76, +91, +62 og +56 oveni. 4 er valgt som midten af et bredt optimum, ikke som den højeste.

## Afgørelsen på 2025/26: fastlagt på forhånd

Kørt én gang, med 20 hold og ellers samme regler som i [testen på hele sæsoner](season_backtest.md). 2025/26 indgik i v2.1's resultater dér, men er ikke brugt til at vælge noget i v3.

**Prognosen består, hvis alle fire gælder mod v2.1:**
- lavere point-CRPS for alle,
- lavere minutfejl (MAE) for faste spillere,
- minutbias for faste spillere under 3 minutter,
- 80 %-dækning for faste spillere mellem 0,70 og 0,90.

**Transferrådet består, hvis** v3 med tålmodighed 4 giver flere point end "simpel form" i snit og for mere end halvdelen af holdene. Er 95 %-intervallet over 0, kaldes det dokumenteret, ellers kun en indikation.

Sekundært rapporteres v3 uden tålmodighed og simpel form med samme tålmodighed, så det kan ses, hvad der skyldes prognosen, og hvad der skyldes tålmodigheden.

## Resultat på 2025/26, kørt én gang 23. december 2026

**Prognosen: bestået på alle fire krav** (`artifacts/season_backtest/20261223T125239Z`, GW4–38, 1.000 scenarier).

| | v1 | v2.1 | v3 | Krav |
|---|---:|---:|---:|---|
| Point-CRPS, alle | 0,718 | 0,692 | **0,651** | under v2.1 ✓ |
| Minut-MAE, faste | 23,6 | 20,8 | **19,8** | under v2.1 ✓ |
| Minutbias, faste | +2,6 | +5,6 | **+0,5** | under 3 ✓ |
| 80 %-dækning, faste | 0,83 | 0,82 | **0,84** | 0,70–0,90 ✓ |
| Point-MAE, alle | 1,142 | 1,058 | **0,993** | (simpelt gennemsnit: 1,101) |

v3 har lavere point-CRPS end v1 i 35 af 35 runder og end v2.1 i 34 af 35.

**Transferrådet: bestået, men kun som indikation** (`artifacts/season_replay/20261223T125240Z`, 20 hold).

| Strategi | Point GW5–38 |
|---|---:|
| Ingen transfers | 1586 |
| Simpel form | 1819 |
| Simpel form med tålmodighed 4 | 1844 |
| v2.1 | 1817 |
| v3 uden tålmodighed | 1854 |
| v3 med tålmodighed 4 | 1847 |

- **Primært:** v3 med tålmodighed minus simpel form: +28 (95 % −102 til +183), bedst for 15 af 20 hold. Intervallet dækker 0, så fordelen er ikke dokumenteret.
- **Tålmodighed virkede ikke:** −7 mod v3 uden. De +76 fra udviklingen var tilfældige eller særlige for de to sæsoner. Den bygges derfor ikke ind i appen.
- Med samme tålmodighed er forskellen mellem v3 og simpel form kun +3.
- Lovet gevinst bliver stadig ikke fuldt til virkelighed: 7,7 forventet mod 4,2 faktisk pr. beslutning (55 %) i 2025/26. På udviklingssæsonerne var det cirka 90 %.

**Hvad testen ikke kan:** én sæson med samme kampe for alle hold giver et interval på omkring ±140 point. En reel fordel på 30–50 point om året kan ikke bevises med tre sæsoner. Prognosekvaliteten kan måles præcist, sæsonpoint kan ikke.

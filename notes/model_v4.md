# Model v4: lært af flere tegn, og regnet ud i stedet for trukket

24. december 2026. Reglerne under "Afgørende test" er skrevet og gemt, før v4 er kørt på 2025/26 eller på denne sæson.

## Kort fortalt

v3 gætter på point ved at trække 3.000 tilfældige udfald pr. spiller. v4 beholder v3's holdstyrke, skadesstatus og valgfrie odds, men skifter fire dele ud:

1. **Spilletid.** Chancen for at starte bruger nu også pris, ejerskab, konkurrencen om pladsen, hviledage og sidste sæson. Halvdelen kommer fra en almindelig regression, halvdelen fra beslutningstræer.
2. **Mål og assists.** Chancen pr. minut læres af xG og xA sammen med FPL's trussels- og kreativitetstal, pris, ejerskab og sidste sæson. v3 brugte kun xG og xA og et fast gennemsnit pr. position.
3. **Bonus.** Bonuspoint følger det, der sker i kampen: mål, assists og clean sheet. I v3 var bonus et uafhængigt lod.
4. **Regnemåden.** Hele pointfordelingen regnes ud direkte. Der er ingen tilfældig støj i de forventede point. Holdkammerater deler stadig modstanderens mål, så clean sheets kommer samlet.

## Hvor kom ideerne fra?

- **Andre FPL-modeller.** [OpenFPL](https://arxiv.org/html/2508.09992v1) lærer point direkte med mange beslutningstræer. [AIrsenal](https://github.com/alan-turing-institute/airsenal) deler holdets mål ud på spillerne.
- **Finans.** Pris og ejerskab bruges som markedets mening, ligesom i Black-Litterman, og usikre tal trækkes mod et fornuftigt gennemsnit.
- **Vejrudsigter.** Rækkefølgen i scenarierne kommer fra en simulation, mens værdierne kommer fra den udregnede fordeling (Schaake shuffle).

## Hvad blev målt på 2023/24 og 2024/25?

Hver sæson blev scoret af en model, der var lært uden den sæson. CRPS er fejlen på hele pointfordelingen for faste spillere; lavere er bedre. Tallene i den første tabel er fra en forenklet udgave, hvor én del skiftes ad gangen.

| Ændring | CRPS |
|---|---|
| v3 | 1,4931 |
| Kun ny spilletid | 1,4909 |
| Kun nye målchancer | 1,4875 |
| Kun nye assistchancer | 1,4916 |
| Kun ny bonus | 1,4778 |
| Kun nye kort og redninger | 1,4911 |
| Alt sammen | 1,4636 |
| Hvis man kendte startopstillingen på forhånd | 1,2843 |

Den sidste linje viser, at usikkerhed om startopstillingen er den største fejlkilde, der kan gøres noget ved.

Prøvet uden sikker gevinst og derfor ikke med:

- skævere fordelinger for mål, redninger og modstanderens mål
- krav om, at startchancerne på et hold skal give præcis 11
- holdstyrke justeret med truppens pris (bedre på mål pr. kamp, ikke på point)
- beslutningstræer direkte på point, alene eller oven på v4 (70/30-blanding gav 0,0005)
- blanding af v3 og v4, og bredere eller smallere fordelinger
- odds med større vægt end halvdelen

Med den færdige kode og 1.000 lodtrækninger: v3 1,5123 mod v4 1,4793, bedre i 62 af 70 runder. Transferspillet med 10 tilfældige hold gav v4 75 point mere end v3 pr. sæson (95 % −2 til +153).

Ugens transfers op til deadline gav endnu 0,03 i de gamle sæsoner. Det skyldes formentlig, at de afslører skader, som filerne ikke har. I den rigtige prognose kender modellen allerede FPL's skadesstatus, så gevinsten kan ikke overføres. Idéen er ikke med.

## Afgørende test

Modellen er låst: ingen tal må ændres, efter testen er set.

**Test A, 2025/26, GW4–38.** v4 er lært på GW20–38 i 2022/23 og GW4–38 i 2023/24 og 2024/25. Point for defensive aktioner findes først fra 2025/26, så den ene del er lært på GW4–16 i denne sæson. 3.000 scenarier, seed 42. v4 består, hvis alle fire krav holder:

- CRPS for faste spillere er lavere end v3's, og hele 95 %-intervallet er under 0
- CRPS for alle spillere er ikke højere end v3's
- fejlen på de forventede point (RMSE) for faste spillere er ikke højere end v3's
- 80 %-intervallet rammer mellem 70 % og 92 %

**Test B, denne sæson, GW4–16.** Her bruges præcis den fil, appen får: samme opskrift, nu også lært på 2025/26. Der er kun 13 runder, så her skal gennemsnittet blot være under v3's. De øvrige krav er de samme.

**Transferspillet på 2025/26** køres med 20 hold og vises, uanset hvad det siger. Er v4 dårligere end v3 i gennemsnit, anbefales skiftet ikke.

v4 med odds vises ved siden af med samme vægt som i v3 (halvdelen).

Forbehold: 2025/26 har tidligere afgjort v3 og oddsene, så sæsonen er ikke helt frisk. v4's dele er ikke valgt ud fra den. Test B er frisk, men lille. Den endelige dom er de kommende runder.

## Resultat, kørt én gang 24. december 2026

**Test A, 2025/26: bestået** (`artifacts/model_v4_backtest/finished_20261224T102521Z`, reglerne i commit `80e9ae2`). 23.106 spillerrunder, heraf 4.657 for faste spillere.

| | v3 | v3 med odds | v4 | v4 med odds |
|---|---:|---:|---:|---:|
| CRPS, faste spillere | 1,5788 | 1,5690 | 1,5574 | **1,5492** |
| CRPS, alle | 0,6498 | 0,6475 | 0,6405 | **0,6387** |
| RMSE, faste spillere | 3,153 | 3,140 | 3,141 | **3,130** |
| RMSE, alle | 1,952 | 1,947 | 1,941 | **1,937** |
| 80 %-dækning, faste | 0,845 | 0,848 | 0,879 | 0,881 |

| Forskel i CRPS, faste spillere | Snit | 95 % | Bedre i |
|---|---:|---:|---:|
| v4 minus v3 | −0,0210 | −0,0269 til −0,0153 | 30 af 35 |
| v4 med odds minus v3 med odds | −0,0194 | −0,0252 til −0,0136 | 30 af 35 |
| v4 med odds minus v4 | −0,0082 | −0,0119 til −0,0044 | 26 af 35 |

På samme rækker har simpelt gennemsnit RMSE 2,092 og den tidligere model 2,050 for alle spillere.

**Test B, denne sæson GW4–16: bestået** (`artifacts/model_v4_backtest/running_20261224T102505Z`). Faste spillere: 1,6246 mod 1,6032, forskel −0,0219 (−0,0315 til −0,0130), bedre i 11 af 13 runder. RMSE 3,168 mod 3,156. Forsvarere blev ikke bedre (1,658 mod 1,662); v4 giver dem i snit 0,15 point for lidt i denne sæson, v3 0,02.

**Transferspillet 2025/26, 20 hold** (`artifacts/season_replay/20261224T102532Z`):

| Strategi | Point GW5–38 | Andel af lovet gevinst, der holdt |
|---|---:|---:|
| Ingen transfers | 1586 | |
| Simpel form | 1819 | 16 % |
| v3 | 1854 | 55 % |
| v3 med odds | 1867 | 58 % |
| v4 | 1914 | 90 % |
| v4 med odds | 1922 | 94 % |

- v4 mod v3: +60 (95 % −44 til +156), bedst for 16 af 20 hold. Sandsynligt, men ikke sikkert.
- v4 mod simpel form: +95 (95 % +19 til +170), bedst for 17 af 20 hold.
- v4 med odds mod v4: +8 (95 % −37 til +52). Kan være held.

På udviklingssæsonerne holdt 85–102 % af v4's lovede gevinst, så "cirka 90 %" er et rimeligt tal.

**Rettet 28. december:** testen kendte ikke skaderne. Med FPL's status, som i appen, holder cirka 80 % ([model_v5.md](model_v5.md)).

## Hvad betyder det?

- **Forbedringen er sikker, men ikke stor.** Fejlen på hele pointfordelingen er 1,3 % mindre for faste spillere og 1,4 % mindre for alle. Med odds er den 1,9 % mindre end v3 uden odds.
- **v3 undervurderede angribere** med 0,3–0,5 point pr. runde i alle fire sæsoner. Det er stort set væk i de færdige sæsoner og mere end halveret i denne.
- **De 15 højest spåede spillere** gav nogenlunde det samme i v3 og v4. Fremskridtet ligger mest i spredningen og i spillerne lige under toppen.
- **Startopstillingen** er stadig den største kendte fejlkilde.

## I appen

- Spillere med for lidt eller ufuldstændig historik bruger v3 inde i v4.
- `model_v4.npz` indeholder kun tal: vægte, træer og sidste sæsons tal pr. spiller. Den laves med `scripts/train_model_v4.py`. Før næste sæson skal den laves igen med denne sæson som den seneste.
- Forskel fra testen: appen ganger FPL's spillechance på til sidst, og odds kommer tættere på deadline.

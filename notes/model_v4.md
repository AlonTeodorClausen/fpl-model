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

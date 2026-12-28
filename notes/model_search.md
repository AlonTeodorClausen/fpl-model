# Modeljagten: kan prognosen blive bedre med de data, vi har?

28. december 2026. Afsnittet "Regler" er skrevet og gemt, før den første idé er målt.

## Spørgsmålet

Ejeren har bedt om, at modeller bliver prøvet, indtil der ikke er mere at hente i de data, vi har. Det gælder også udsvingene fra uge til uge og de sjældne store runder (halerne).

## Nye oplysninger, som ingen model har brugt

FPL's egen side er gemt fra timerne før hver deadline siden 2022/23. v5 brugte kun skadesstatus. Filerne har også:

- hvem der står først til straffe, frispark og hjørner
- FPL's egen forventning til næste runde
- køb og salg i ugen op til deadline
- ejerskab og prisændringer lige før deadline

Appen kan hente det samme gratis.

## Regler

**Sæsonerne.** Der ledes på 2023/24 og 2024/25. Hver sæson bliver forudsagt af modeller, der er lært uden den. Anden halvdel af 2022/23 er en ekstra kontrol. 2025/26 må bruges til at lære af, men ingen idé må måles på den. 2025/26 og denne sæson bruges først til sidst, en gang, på en færdig og låst model.

**Målet.** CRPS er fejlen på hele pointfordelingen, lavere er bedre. Den måles for alle spillere og for faste spillere. Ved siden af vises fejlen på de forventede point (RMSE), hvor godt chancen for mindst 10 point passer (Brier), og hvor tit 80 %-intervallet rammer.

**Hvornår kommer en idé med?** Når CRPS for alle spillere er lavere i begge sæsoner, hele 95 %-intervallet er under 0, og hverken RMSE eller Brier for 10 point bliver dårligere.

**Hvad skal prøves?** Mindst disse syv familier:

1. de nye oplysninger i spilletid, mål og assists
2. andre måder at lære spilletid på
3. andre måder at lære mål, assists og bonus på
4. modeller, der gætter hele pointfordelingen direkte
5. andre modeller for holdenes mål
6. udsving og haler: skævere fordelinger, bredde pr. spiller og efterjustering
7. sammenhæng mellem spillere på samme hold, målt på et helt holds point

**Hvornår stoppes der?** Når alle syv familier er prøvet, og en sidste runde med kombinationer af det bedste giver under 0,1 % lavere CRPS.

**Den afgørende test.** Den færdige model låses og måles en gang mod v5 og v4 på 2025/26 og på denne sæson fra GW4. Den består, hvis alle fem krav holder:

- CRPS for alle spillere i næste runde er lavere end v5's; på 2025/26 skal hele 95 %-intervallet være under 0
- CRPS for faste spillere i næste runde er ikke højere end v5's
- CRPS for alle spillere 1–3 runder frem er ikke højere end v5's
- RMSE for faste spillere er ikke højere end v5's
- 80 %-intervallet for faste spillere rammer mellem 70 % og 92 %

**Transferspillet** køres på alle tre hele sæsoner og vises, uanset hvad det siger. Kun en model, der består og mindst er lige så god som v4 i transferspillet, bliver foreslået til rådene. Ellers kører den med på prøve ligesom v5.

**De låste modeller** (baseline, v3, v4 og v5, med og uden odds) ændres ikke. De bliver bedømt efter GW20 og GW21 som aftalt i [protokollen](evaluation_protocol.md).

Forbehold: Mange idéer på de samme to sæsoner giver altid nogle falske fund. Derfor skal tallene fra jagten tages med et gran salt, og kun den afgørende test tæller. 2025/26 har før afgjort v3, v4 og v5 og er derfor ikke helt frisk.

## Hvad viste jagten? (28. december 2026)

Alle tal er ændringen i procent på 2023/24 og 2024/25 mod v5, hvor intet andet står. Negativt er bedre. Hver kamp er scoret for sig med den udregnede pointfordeling, uden lodtrækninger.

**Hvor rammer v5 forkert?** Den er i forvejen godt afstemt: chancen for 10 point, 15 point og 0 point passer næsten overalt. Tre ting stak ud: de højeste spådomme lovede for meget (spået 7,2 point, fik 6,4), keepernes store runder var undervurderet (2,1 % mod 3,3 %), og spillere, der næsten aldrig spiller, havde for bred en fordeling.

| Familie | Idé | CRPS alle | 95 % | Med? |
|---|---|---:|---:|---|
| 1 | Køb og salg, ejerskab og prisændring i spilletiden | −0,24 | −0,34 til −0,15 | ja |
| 1 | FPL's egen forventning i spilletiden | −0,06 | −0,12 til −0,00 | ja, sammen med køb og salg: −0,28 |
| 1 | Straffe-, frisparks- og hjørneskytter i mål og assists | 0 | | nej, pris og mål siger det allerede |
| 1 | Køb, salg og FPL's forventning i mål og assists | −0,06 | −0,16 til +0,05 | nej |
| 2 | Dybere, flere eller langsommere træer | højst 0,1 | | nej |
| 2 | Fem små neurale net ved siden af regression og træer, og spillerne sammenlignet med hinanden om pladserne | −0,37 i alt | −0,50 til −0,25 | ja |
| 3 | Beslutningstræer på mål, assists, kort og redninger | dårligere | | nej |
| 3 | Bonus med flere tegn eller med træer | 0,00 | −0,02 til +0,02 | nej |
| 4 | Neuralt net direkte på pointene | +0,80 | +0,50 til +1,13 | nej |
| 4 | De 300 mest ens spillerrunder ("naboer") | +0,59 | +0,40 til +0,79 | nej |
| 4 | Neuralt net oven på modellen | −0,08 | −0,18 til +0,02 | nej |
| 5 | 45 andre indstillinger af holdstyrken, sidste sæson, truppens pris, tabte spillere | +0,01 | −0,19 til +0,22 | nej, bedre på holdenes mål, ikke på spillernes point |
| 6 | Skævere fordelinger for mål, assists og redninger | 0 | | nej, mål og assists følger allerede tilfældet |
| 6 | Spillere, der før har svinget mere end ventet | under 0,05 | | nej, de svinger ikke mere bagefter |
| 6 | Stram efterjustering af pointfordelingen | −0,13 | −0,22 til −0,05 | ja |
| 7 | Sammenhæng mellem holdkammerater | | | intet at rette: for hold på 11 ramte 80 %-intervallet 79 % og 95 %-intervallet 96 % |

Familie 4 er målt oven på den nye spilletid. Efterjusteringen er målt oven på den endelige spilletid.

**Kan nogle spillere kaldes "svingende"?** Næsten ikke. Den femtedel, der før havde svinget mest mod forventningen, svingede bagefter præcis som ventet (1,00 gange det ventede). Udsvingene følger af rollen, prisen og modstanderen, og det ved modellen allerede.

**Stopreglen.** De fire modeltyper blandet sammen gav højst 0,03 procentpoint mere end den enkle efterjustering alene. Det er under grænsen på 0,1 %, så jagten stopper her.

**Hvor tæt er vi på loftet?** Hvis modellen var præcis rigtig, og resten var rent held, ville fejlen for faste spillere være 1,386. Den er 1,396. Kun 10 % af udsvingene i point mellem spillere, der er på banen, kan forudsiges med de data, vi har. Kendte man startopstillingerne, ville fejlen falde 12 % ([model_v4.md](model_v4.md)). Det er det eneste store, der er tilbage, og det kræver nye data.

## Model v6: den låste opskrift

v6 er v5 med to ændringer:

1. **Spilletiden i næste runde** bruger også 23 tegn fra FPL's side: køb, salg, ejerskab, FPL's egen forventning, form, prisændring og dødbolde, og hvordan spilleren ligger i forhold til dem, han konkurrerer med. Først gættes alles chance for at starte. Så lærer modellen af, hvor mange der kæmper om pladserne. Regnemåden er en tredjedel regression, en tredjedel beslutningstræer (som v5) og en tredjedel fem små neurale net.
2. **Pointfordelingen justeres til sidst** i alle runder. Ni enkle former (gennemsnit, bredde, 0, 1, 2, 4–6 point og mindst 8, 12 og 16) flyttes en smule efter spillerens rolle, pris, ejerskab og forventede point. Vægtene er lært på prognoser for sæsoner, som spilletiden ikke havde set, og de holdes meget små (ridge 10.000).

I runderne efter den næste er spilletiden v5's. Der gjorde de nye tegn det ikke sikkert bedre. Har ugen haft under 300.000 køb i alt, bruges v5's spilletid også. Mål, assists, bonus, holdstyrke og odds er v4's.

`scripts/train_model_v6.py` laver filen, `scripts/model_v6_backtest.py` kører testen.

**Forbehold:** De gamle filer er gemt få timer før deadline. Appen regner også 36 og 18 timer før, hvor færre har købt og solgt, og det er ikke målt. Alle mængder er andele, så tallene betyder det samme, men de siger formentlig lidt mindre så tidligt.

**Den færdige kode på udviklingssæsonerne** (`--test development`, 1.000 scenarier; dobbeltrunder tæller som en runde):

| CRPS | v4 | v5 | v6 | v6 mod v5 (95 %) | Bedre i |
|---|---:|---:|---:|---:|---:|
| Næste runde, alle | 0,6443 | 0,6341 | 0,6307 | −0,0033 (−0,0044 til −0,0023) | 52 af 70 |
| Næste runde, faste | 1,4285 | 1,4157 | 1,4121 | −0,0040 (−0,0068 til −0,0014) | 44 af 70 |
| 1–3 runder frem, alle | 0,7201 | 0,7015 | 0,7008 | −0,0006 (−0,0011 til −0,0002) | 44 af 68 |
| 1–3 runder frem, faste | 1,5096 | 1,4773 | 1,4757 | −0,0019 (−0,0037 til −0,0000) | 39 af 68 |

Modellen er låst her. Ingen tal må ændres, efter den afgørende test er set.

## Den afgørende test (kørt én gang, 28. december 2026)

**Afgørelse: ikke bestået.** 2025/26 klarede alle fem krav. Denne sæson klarede fire: 1–3 runder frem var v6 en anelse dårligere end v5 (0,7871 mod 0,7868). Det er langt inden for tilfældighederne, men reglen er, at alle krav skal holde.

| CRPS | v4 | v5 | v6 | v6 mod v5 (95 %) | Bedre i |
|---|---:|---:|---:|---:|---:|
| **2025/26** (23.106 rækker) | | | | | |
| Næste runde, alle | 0,6203 | 0,6117 | 0,6095 | −0,0022 (−0,0032 til −0,0011) | 26 af 35 |
| Næste runde, faste | 1,5033 | 1,4908 | 1,4888 | −0,0021 (−0,0046 til +0,0005) | 22 af 35 |
| 1–3 runder frem, alle | 0,6983 | 0,6802 | 0,6801 | −0,0001 (−0,0004 til +0,0004) | 19 af 34 |
| 1–3 runder frem, faste | 1,5952 | 1,5603 | 1,5600 | −0,0003 (−0,0017 til +0,0013) | 17 af 34 |
| **Denne sæson, GW4–16** (7.709 rækker) | | | | | |
| Næste runde, alle | 0,7319 | 0,7220 | 0,7201 | −0,0018 (−0,0038 til +0,0003) | 10 af 13 |
| Næste runde, faste | 1,5707 | 1,5579 | 1,5575 | −0,0004 (−0,0037 til +0,0032) | 7 af 13 |
| 1–3 runder frem, alle | 0,8072 | 0,7868 | 0,7871 | +0,0003 (−0,0006 til +0,0012) | 7 af 12 |
| 1–3 runder frem, faste | 1,6044 | 1,5757 | 1,5769 | +0,0010 (−0,0018 til +0,0042) | 4 af 12 |

RMSE for faste spillere: 3,070 → 3,067 i 2025/26 og 3,1095 → 3,1095 i denne sæson. RMSE for alle i 2025/26: 1,899 → 1,896, og med odds 1,892. 80 %-intervallet for faste spillere ramte 88 % og 87 %.

- **Næste runde: en lille, reel gevinst.** 0,36 % bedre end v5 i 2025/26 og 0,25 % i denne sæson. I jagten var det 0,5 %. At gevinsten skrumper på nye kampe, er normalt, når man har valgt det bedste af mange forsøg.
- **Længere frem: ingen gevinst.** Efterjusteringen, som så sikker ud på udviklingssæsonerne, hjalp ikke på de nye kampe.

**Transferspillet** (`scripts/season_replay.py`, samme hold og regler som for v5)

| Point GW5–38 | 2023/24 (10 hold) | 2024/25 (10 hold) | 2025/26 (20 hold) |
|---|---:|---:|---:|
| Ingen transfers | 1533 | 1462 | 1590 |
| Simpel form | 1912 | 1698 | 1819 |
| v4 | 2016 | 1947 | 1921 |
| v4 med odds | | | 1941 |
| v5 | 2035 | 1940 | 1905 |
| v5 med odds | | | 1895 |
| v6 | 2043 | 1890 | 1920 |
| v6 med odds | | | 1916 |

- v6 mod v4 over de tre sæsoner: −11 (95 % −45 til +23), bedst for 19 af 40 hold. v6 mod v5: −9 (−35 til +17).
- v6 med odds mod v4 med odds på 2025/26: −25 (−81 til +23), bedst for 5 af 20 hold.
- v6 mod simpel form: +141 (+87 til +195), bedst for 37 af 40 hold.
- v6 fik 90 % af den lovede gevinst, v5 91 % og v4 77 %.

v4 og v5 fik præcis de samme point som i deres egen test, så de låste modeller er uændrede.

## Hvad betyder det?

1. **v4 bliver ved med at give rådene.** v6 kører med på prøve og måles mod v5 på GW19–22 ([protokollen](evaluation_protocol.md)).
2. **Bedre prognoser giver ikke længere flere transferpoint.** v4, v5 og v6 er blevet bedre og bedre til at gætte point, men holdene ender på det samme. De store valg er de samme i alle tre modeller, og forskellen mellem to gode transfers er meget mindre end tilfældighederne i en runde.
3. **Med de data, vi har, er loftet nået.** Det næste, der kan flytte noget, er nye data: startopstillinger før deadline, som ikke findes gratis, eller odds på målscorere, som gemmes nu og afgøres efter GW28 ([scorer_odds.md](scorer_odds.md)).

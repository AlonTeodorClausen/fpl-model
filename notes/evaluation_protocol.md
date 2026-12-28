# Præregistreret evalueringsprotokol

Fastlagt 15. november 2026, før GW11-deadline (21. november). Formålet er at bestemme på forhånd, hvordan prognoser og nye modelvarianter vurderes, så resultaterne ikke kan fortolkes efter, hvad der passer bedst bagefter. Ændringer i protokollen dateres og tilføjes nederst; de gælder kun for runder, der ikke er spillet endnu.

## Data og runder

- **Udviklingsdata:** GW3–10. Alle resultater herfra er allerede set eller brugt til diagnostik og kan ikke dokumentere en forbedring.
- **Prospektive vurderingsrunder:** GW11 og frem. En runde tæller kun, hvis prognosen er gemt før officiel deadline og efterkontrolleres med `evaluate_saved_forecast.py` mod endelige officielle labels.
- **Valg af kørsel:** den eksisterende regel i `notes/daily_forecast_review.md`: sidste gemte kørsel før deadline, for hver model for sig. En senere kørsel med en anden model erstatter aldrig standardmodellens kørsel. Ingen manuel udvælgelse af kørsler bagefter.
- **Faste indstillinger:** `component_baseline_v1` som standard, seed 42, 3.000 prognosescenarier, ingen hits som standard.

## Mål

**Primære mål (afgør accept):**
1. Point-CRPS på de fælles evalueringsrækker (hele puljen).
2. Minut-MAE i gruppen `regular` (mindst to tidligere kampe, mindst 60 minutter i gennemsnit, deltagelse i mindst 75%).

**Sekundære mål (rapporteres altid, kan blokere):**
- Point-MAE/RMSE og minut-bias, samlet og pr. position.
- DNP-Brier samlet og for `regular`.
- Dækning af 80%-pointintervallet for `regular` og øvrige. Målområde 0,75–0,85.

**Beslutningsmål:**
- Kumulativ realiseret gevinst: gemt forslag minus gemt behold-plan, summeret over alle opgjorte runder.
- Forventet gevinst for samme runder, så det kan ses, om modellen systematisk over- eller undervurderer værdien af transfers.

## Accept af en ny modelvariant

En kandidat (fx minutmodel v2) sammenlignes med `component_baseline_v1` på præcis samme spiller-GW-rækker og seeds. Kriterierne fastlægges, før kandidaten bruges på vurderingsrunder:

- Mindst **fire** prospektive runder, som ikke er brugt til at udvikle eller justere kandidaten.
- **Accept**, hvis begge gælder:
  - point-CRPS samlet er lavere end baseline, og
  - minut-MAE for `regular` er lavere end baseline.
- **Blokering**, uanset primære mål, hvis noget af følgende gælder:
  - DNP-Brier for `regular` er mere end 0,005 dårligere,
  - minut-bias for `regular` er mere end 3 minutter længere fra 0 end baseline,
  - 80%-intervaldækningen for `regular` ligger uden for 0,70–0,90.
- **Blandet resultat** (et primært mål bedre, et dårligere): kandidaten forbliver et eksperiment. Ingen kombination af kriterier opfindes bagefter.
- Monte Carlo-støj: forskelle mindre end spændet over tre seeds (42, 43, 44) tolkes som ingen forskel.

Kun én komponent ændres ad gangen. Parametre må ikke justeres efter at have set udfald i vurderingsrunderne; en justeret kandidat starter forfra med nye runder.

## Logbog

| GW | Gemt kørsel | Point-CRPS model | Point-MAE model / ref | Minut-MAE regular model / ref | Forslag / behold | Forventet gevinst |
|---|---|---:|---:|---:|---:|---:|
| 6 (udvikling) | `artifacts/transfers/20261009T051834156876Z_23b7b98b` | 0,776 | 1,149 / 1,269 | 19,41 / 18,16 | 64 / 90 | 0,49 |
| 7 (udvikling) | `artifacts/transfers/20261017T063218842919Z_2649d7b0` | 0,760 | 1,147 / 1,285 | 18,25 / 15,13 | 67 / 54 | 8,74 |
| 8 (udvikling) | `artifacts/transfers/20261023T133449649991Z_6594f210` | 0,797 | 1,190 / 1,310 | 18,86 / 18,57 | 35 / 34 | 0,81 |
| 9 (udvikling) | samme | 0,755 | 1,126 / 1,220 | 20,22 / 17,45 | 40 / 39 | 1,90 |
| 10 (udvikling) | `artifacts/transfers/20261106T180710726635Z_8e580a61` | 0,720 | 1,074 / 1,133 | 16,73 / 16,00 | 60 / 59 | 2,29 |
| 11 | `artifacts/transfers/20261115T172725583325Z_bacc160d` | 0,859 | 1,253 / 1,340 | 20,65 / 19,30 | 35 / 35 | 1,20 |
| 12–16 | ingen kørsel gemt før deadline | | | | | |

GW8–9 er hentet fra efterkontrollen `artifacts/forecast_reviews/20261107T091352950331Z_42b770aa/report.json` (`forecast_review_v3`, udfaldssnapshot `42716fdf2d574c8bb88cfbcd8a1964ce`). Point-CRPS er modellens på de 593 fælles rækker; minut-MAE er gruppen `regular` (156 rækker pr. runde). Realiseret gevinst var +1 point i både GW8 og GW9. Kørslen fra 23. oktober tillod hits, men begge planer brugte nul. For GW10 er sidste gemte kørsel før deadline (6. november kl. 18:30 UTC) kørslen fra kl. 18:07 UTC, ikke kørslen fra 23. oktober. Den er efterkontrolleret i `artifacts/forecast_reviews/20261115T165659890631Z_12c9b54b/report.json` (`forecast_review_v3`, udfaldssnapshot `539c4edb0d8346fca9567cf112b57f59`, hentet 15. november, 672/672 spillere): 670 endelige udfald, 593 fælles rækker og 154 i `regular`. Realiseret gevinst var +1 point mod 2,29 forventet. Minutmodellen er igen dårligere end referencen for `regular` (bias −3,1 min), mens DNP-Brier for `regular` er bedre (0,039 mod 0,066) og 80%-dækningen er 0,82.

**Rettelse 23. december 2026:** tidligere stod her, at forslagene samlet havde givet +3 point mod 5,00 forventet. Det gjaldt kun GW8–10. Autopiloten fandt to ældre kørsler, der ikke var efterkontrolleret. I GW6 gav forslaget 64 point mod 90 ved at beholde holdet, altså −26, blandt andet på grund af et pointfradrag på 4. I GW7 var forslaget at spille Triple Captain uden transfers; de +13 skyldes chippen. Samlet for GW6–11 er forslagene dermed 10 point bagud, og uden chippen 23 point bagud. En enkelt dårlig runde fylder næsten det hele, så det beviser ikke, at modellen er dårlig, men der er heller ingen dokumenteret gevinst ved at følge transferforslagene.

GW11 er efterkontrolleret 23. december i `artifacts/forecast_reviews/20261223T120427519876Z_03cf5d9a/report.json`.

## Registrerede kandidater

| Kandidat | Frosset | Vurderingsrunder | Status |
|---|---|---|---|
| `component_minutes_v2` ([specifikation](minutes_v2.md)) | 15. november 2026, commit `0e5e6e4` | ingen | Trukket tilbage 23. december, før nogen vurderingsrunde |
| `component_minutes_v2_1` (v2 uden fraværsreglen) | 23. december 2026 | ingen | Trukket tilbage samme dag, før nogen vurderingsrunde |
| `component_v3` ([specifikation](model_v3.md)) | 23. december 2026, commit `be984b0`, før GW17-deadline | GW17–20 | Afventer |
| `component_v3_odds` ([specifikation](odds_blend.md)) | 24. december 2026, før GW17-deadline | GW17–20, mod `component_v3` | Afventer |
| `component_v4` ([specifikation](model_v4.md)) | 24. december 2026, før GW17-deadline | GW17–20, mod `component_v3` | Afventer |
| `component_v4_odds` ([specifikation](model_v4.md)) | 24. december 2026, før GW17-deadline | GW17–20, mod `component_v4` | Afventer |
| `component_v5` ([specifikation](model_v5.md)) | 28. december 2026, commit `8f53f31`, før GW18-deadline | GW18–21, mod `component_v4` | Afventer |
| `component_v5_odds` ([specifikation](model_v5.md)) | 28. december 2026, før GW18-deadline | GW18–21, mod `component_v5` | Afventer |
| `component_v6` ([specifikation](model_search.md)) | 28. december 2026, commit `f0b30e1`, før GW19-deadline | GW19–22, mod `component_v5` | Afventer |
| `component_v6_odds` ([specifikation](model_search.md)) | 28. december 2026, før GW19-deadline | GW19–22, mod `component_v6` | Afventer |

For hver vurderingsrunde gemmes både en standardprognose og en v3-prognose før deadline, med samme datagrundlag, seed 42 og 3.000 scenarier. Begge efterkontrolleres mod samme endelige udfald.

## Ændringer i protokollen

- **15. november 2026, før GW11-deadline:** reglen for valg af kørsel gælder for hver model for sig. Uden den præcisering kunne en v2-kørsel, gemt efter standardkørslen, blive valgt som standardmodellens kørsel. Appens standardvalg i **Efter runden** og oprydningen i prognosecaches følger nu denne regel. Ingen runde er påvirket.
- **23. december 2026, før GW17-deadline (26. december):** vurderingsrunderne for `component_minutes_v2` flyttes fra GW12–15 til GW17–20. Årsagen er, at der ikke blev gemt nogen prognose før deadline i GW12–16, hverken med standardmodellen eller v2. De runder indgår derfor heller ikke i logbogen eller den kumulative gevinst. Kandidaten, parametrene og acceptkriterierne er uændrede. Ændringen er skrevet, før nogen resultater for GW11–16 er efterkontrolleret.
- **23. december 2026, før GW17-deadline:** `component_minutes_v2` trækkes tilbage og erstattes af `component_minutes_v2_1`, som er den samme model uden reglen "tilbage efter fravær". Efterkontrollen af GW11 viste, at reglen gav raske reserver alt for mange minutter. Kandidaten starter forfra på GW17–20, og acceptkriterierne er uændrede.
- **23. december 2026, før GW17-deadline:** autopilotens faste indstillinger er horisont fire runder, `short_doubt_next_gw`, højst to transfers pr. runde og fire i alt, ingen hits og ingen chips. Bank, gratis transfers og salgspriser beregnes fra den offentlige transferhistorik; transfers foretaget efter seneste deadline antages at være nul.
- **23. december 2026, før GW17-deadline:** `component_v3` erstatter `component_minutes_v2_1` som kandidat på GW17–20. v3 var bedre end v2.1 i 34 af 35 runder af 2025/26, en sæson den ikke er trænet på, og har ikke v2.1's overvurdering af faste spilleres minutter. Acceptkriterierne er uændrede.
- **23. december 2026, før GW17-deadline:** brugeren har valgt, at `component_v3` giver rådene på Mit hold og i autopiloten fra GW17. Det er et valg af, hvad man følger, ikke en accept efter protokollen. `component_baseline_v1` er stadig referencen; begge gemmes hver runde på samme data, og v3 afgøres efter de samme kriterier efter GW20. Falder v3 igennem, skal valget tages op igen.
- **23. december 2026, før GW17-deadline:** autopilotens v3-kørsel planlægger nu også chips, der udløber inden for horisonten (`notes/chip_plan.md`). Det ændrer ikke spillerprognoserne, som v3 bedømmes på. Kørslen indeholder stadig planerne uden chips. Når en chip indgår i forslaget, indgår den også i forslagets forventede og faktiske point, så de runder kan ikke sammenlignes direkte med tidligere transfergevinster. Den tidligere model gemmes uden chips.
- **24. december 2026, før GW17-deadline:** `component_v3_odds` tilføjes som tilvalg. Den sammenlignes med `component_v3`, fordi odds er det eneste, der er ændret, og spilletiden er den samme. Den er bedre på vurderingsrunderne, hvis point-CRPS er lavere både samlet og for `regular`, og 80 %-dækningen for `regular` er mellem 0,70 og 0,90. Kun runder med gemte odds før deadline tæller, og der skal være mindst fire. `component_v3` og `component_baseline_v1` gemmes uændret hver runde, så deres egen afgørelse påvirkes ikke af valget på Mit hold.
- **24. december 2026, før GW17-deadline:** `component_v4` tilføjes og sammenlignes med `component_v3` på GW17–20. Den er bedre, hvis point-CRPS er lavere både samlet og for `regular`, RMSE for `regular` ikke er højere, og 80 %-dækningen for `regular` er mellem 0,70 og 0,92. Den øvre grænse er 0,92 og ikke 0,90, fordi v4's fordelinger er lidt bredere end nødvendigt i 80 %-intervallet, når point er hele tal; grænsen er den samme som i den låste test. `component_v4_odds` sammenlignes med `component_v4` efter samme regler som v3-parret. v4 ændrer flere dele på én gang. Det bryder med reglen om én ændring ad gangen; til gengæld er hver del målt for sig på udviklingssæsonerne, og helheden er afgjort på to sæsoner, den ikke havde set.
- **24. december 2026, før GW17-deadline:** v4 giver rådene på Mit hold, når brugeren har sagt ja til at flette den ind. `component_v3`, `component_v3_odds` og `component_baseline_v1` gemmes stadig uændret hver runde, og deres afgørelser står ved magt. Deres gemte planer er fra nu af uden chips; spillerprognoserne, som de bedømmes på, er de samme.
- **24. december 2026, før GW17-deadline:** autopiloten gemmer også odds på målscorere og assists. De bruges ikke i nogen prognose, så ingen kandidat påvirkes. Reglerne for, hvornår de må bruges, står i [scorer_odds.md](scorer_odds.md).
- **24. december 2026, før GW17-deadline:** autopiloten flyttes fra Mac'en til GitHub ([cloud_autopilot.md](cloud_autopilot.md)). Kode, seed og indstillinger er uændrede. En kørsel tæller stadig, når den er modellens sidste før deadline.
- **28. december 2026, før GW18-deadline:** autopiloten beregner nu tre gange pr. runde (36, 18 og 5 timer før deadline, eller ved den første start derefter). Færdigspillede kampe uden bekræftet bonus tæller med i prognosens historik; før kunne der ikke laves en prognose. Modellerne er uændrede. GW17's sidste kørsel før deadline var 25. december kl. 22.01 dansk tid, fordi GitHub sprang morgenens kørsel over.
- **28. december 2026, før GW18-deadline:** siden Lang plan (`notes/long_plan.md`) regner op til 10 runder frem med v4 og FPL's tilbagekomstdatoer. Den gemmes for sig og tæller ikke med her. Autopilotens indstillinger er uændrede.
- **28. december 2026, før GW18-deadline:** `component_v5` tilføjes og sammenlignes med `component_v4` på GW18–21 efter samme regler som v4 mod v3: point-CRPS skal være lavere både samlet og for `regular`, RMSE for `regular` må ikke være højere, og 80 %-dækningen for `regular` skal være mellem 0,70 og 0,92. Kun spilletiden er ændret. `component_v5_odds` sammenlignes med `component_v5` efter samme regler som de andre oddspar. Er der ikke gemt en v5-prognose før GW18-deadline, rykkes begge til GW19–22.
- **28. december 2026, før GW18-deadline:** v4 bliver ved med at give rådene. v5 bestod begge låste test af prognoserne, men fik 16 point færre end v4 i transferspillet på 2025/26 (95 % −63 til +26), og reglen var på forhånd, at skiftet så ikke anbefales. `component_v5` og `component_v5_odds` gemmes og efterkontrolleres hver runde som de andre. v5 har selv lært, hvad FPL's status betyder for hver runde, så `short_doubt_next_gw` bruges ikke på den. De andre modeller gemmes med samme data, seed og indstillinger som før. Efter GW21 vurderes både prognoserne og de gemte forslags point, og brugeren vælger.
- **28. december 2026, før GW19-deadline:** `component_v6` tilføjes og sammenlignes med `component_v5` på GW19–22 efter samme regler som v5 mod v4: point-CRPS skal være lavere både samlet og for `regular`, RMSE for `regular` må ikke være højere, og 80 %-dækningen for `regular` skal være mellem 0,70 og 0,92. `component_v6_odds` sammenlignes med `component_v6` som de andre oddspar. v6 bestod ikke alle krav i den låste test ([model_search.md](model_search.md)) og giver derfor ikke rådene. Mangler der en v6-prognose før GW19-deadline, rykkes begge til GW20–23. Fejler en model på prøve under en kørsel, springes den over, så rådet stadig kommer; den runde tæller så ikke for den. De andre modeller regner det samme som før.

# Modelforsøg · status

Samme oversigt vises på **Dokumentation → Alle forsøg**. Kilden er `src/fpl_model/experiment_overview.py`. Pensionerede forsøg kan ikke længere vælges i appen. Koden, rapporterne og noterne ligger i git-historikken, og gemte forslag, der brugte dem, kan stadig åbnes.

| Forsøg | Status | Ændrer | Resultat |
|---|---|---|---|
| Tidligere model (`component_baseline_v1`) | Sammenligning | Hele prognosen | Reference. Bedre point-MAE end det simple gennemsnit i GW8–10, men dårligere minut-MAE for faste spillere. |
| [Odds til angreb og forsvar](attacking_odds.md) | Tilvalg | Mål, assists og clean sheets fra bookmakerodds | Endnu ikke efterkontrolleret på endelige udfald. Bygger på den tidligere model. Brug hellere Model v4 med odds. |
| [Model v4](model_v4.md) | Bruges | Spilletid, mål, assists og bonus lært af fire sæsoner; pointfordelingen regnes ud | Bedre prognoser end v3 i 30 af 35 runder af 2025/26 og 11 af 13 i denne sæson. Transferråd +60 point mod v3, ikke sikkert. Afprøves på GW17–20. |
| [Model v4 med odds](model_v4.md) | Tilvalg | Som v4, men holdenes mål er halvt bookmakernes | Bedre prognoser end v4 i 26 af 35 runder. Transferråd +8 og +20 point i to test, kan være held. |
| [Model v5](model_v5.md) | Afprøves | Som v4, men spilletiden er lært af kampene og FPL's skadesstatus på én gang | Bedre prognoser end v4 i 35 af 35 runder af 2025/26 og 13 af 13 i denne sæson. Transferråd −16 point mod v4, kan være held, så v4 beholder pladsen. Afgøres på GW18–21. |
| [Model v5 med odds](model_v5.md) | Afprøves | Som v5, men holdenes mål er halvt bookmakernes | Bedre prognoser end v5 uden odds. Transferråd −46 point mod v4 med odds, kan være held. Afgøres på GW18–21. |
| [Model v6](model_search.md) | Afprøves | Som v5, men spilletiden i næste runde ser også på andre managers køb og salg, og pointfordelingen justeres til sidst | Næste runde 0,2–0,4 % bedre end v5 i de to test, men ikke bedre længere frem. Klarede ni af ti krav og bestod derfor ikke. Transferråd −11 point mod v4, kan være held. Afgøres på GW19–22. |
| [Model v6 med odds](model_search.md) | Afprøves | Som v6, men holdenes mål er halvt bookmakernes | Den bedste prognose i testen. Transferråd −25 point mod v4 med odds, kan være held. Afgøres på GW19–22. |
| [Pointfradrag](points_hits.md) | Tilvalg | Rådet må bruge ekstra transfers, der koster 4 point | +38 point over tre hele sæsoner, men −15 i den friske halve sæson. Slået fra; kan vælges på Justér. |
| [Model v3](model_v3.md) | Sammenligning | Spilletid lært af data, holdstyrke på xG | Bedre prognoser i alle 35 runder af en utrænet sæson. Transferråd +28 point, ikke sikkert. Afprøves på GW17–20. |
| [Model v3 med odds](odds_blend.md) | Sammenligning | Holdenes forventede mål er halvt modellens, halvt bookmakernes | Bedre prognoser for faste spillere i 27 af 35 runder, men kun lidt. Transferråd +13 point mod v3, ikke sikkert. |
| [Målscorer-odds](scorer_odds.md) | Afprøves | Ingenting endnu: odds på mål og assists gemmes før hver deadline | Afgøres efter GW28 efter regler, der er skrevet ned på forhånd. |
| [Minutmodel v2.1](minutes_v2.md) | Pensioneret | Kun spilletid | Bedre end den tidligere model i 105 af 105 tidligere runder; v3 er klart bedre endnu. |
| [Holdstyrke justeret med pris](model_v4.md) | Pensioneret | Truppens pris indgår i holdets forventede mål | Bedre på mål pr. kamp, ikke på point. |
| [Maskinlæring direkte på point](model_v4.md) | Pensioneret | Beslutningstræer gætter pointene direkte | Dårligere end v4 alene; blandet gav det næsten ingenting. |
| [Neurale net og naboer på point](model_search.md) | Pensioneret | Hele pointfordelingen gættes direkte | 0,6–0,8 % dårligere end modellen, der regner kampen ud trin for trin. |
| [Tålmodighed med transfers](model_v3.md) | Pensioneret | Gem en transfer under 4 points gevinst | +76 point under udvikling, −7 på den utrænede sæson. |
| [Defensiv oddsvariant](defensive_odds.md) | Pensioneret | Kun clean sheets og indkasserede mål | 0 af 10 kampe fik odds i testen. Dækket af oddsmodellen for angreb og forsvar. |
| [Rolle, returminutter og fælles mål](model_evolution.md) | Pensioneret | Nyere rollehistorik, returantagelser, fælles holdmål | Faste spilleres minut-MAE 21,46 → 22,92. Afløses af v2. |
| [Rollespecifik spilletid](role_minutes.md) | Pensioneret | Spilletid ud fra rolle | Det simple gennemsnit var stadig bedre samlet. Afløses af v2. |
| [Frekvensprior 0,25 og 0,10](frequency_prior_experiment.md) | Pensioneret | Svagere udglatning af start/indhop | Færre minutfejl, men dårligere point-CRPS for faste spillere. |
| [Dødboldsroller](set_piece_roles.md) | Pensioneret | Mål og assists til dødboldsskytter | Antagede vægte uden data at kalibrere mod. |
| [Præstationsafhængig bonus](conditional_bonus.md) | Pensioneret | Kun bonus | Små, blandede forskelle. |
| [Sidste sæsons xG/xA som prior](previous_season_priors.md) | Pensioneret | Kun xG/xA-udgangspunkt | Små, blandede forskelle. |
| [FPL-assistkorrektion](fpl_assist_correction.md) | Pensioneret | Én fælles assistfaktor | Dårligere: point-MAE 2,5442 → 2,5665 for faste spillere. |

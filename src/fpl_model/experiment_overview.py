"""One status table for every model experiment; mirrors notes/experiments.md."""

STATUS_ORDER = ['Bruges', 'Sammenligning', 'Tilvalg', 'Afprøves', 'Pensioneret']

EXPERIMENTS = [
    dict(name='Tidligere model', version='component_baseline_v1', status='Sammenligning',
         changes='Hele prognosen: spilletid, mål, assists, clean sheets, bonus og øvrige hændelser.',
         result='Reference for alle andre forsøg. Bedre point-MAE end det simple gennemsnit i GW8–10, '
                'men dårligere minut-MAE for faste spillere.',
         note=None),
    dict(name='Odds til angreb og forsvar', version='component_attacking_odds_v1', status='Tilvalg',
         changes='Mål, assists og clean sheets fordeles ud fra bookmakerodds, hvor der er gemte odds.',
         result='Endnu ikke efterkontrolleret på endelige udfald. Bygger på den tidligere model. Brug hellere Model v4 med odds.',
         note='attacking_odds.md'),
    dict(name='Model v4', version='component_v4', status='Bruges',
         changes='Spilletid, mål, assists og bonus lært af fire sæsoner. Pris og ejerskab tæller med. Pointfordelingen regnes ud uden lodtrækning.',
         result='Bedre prognoser end v3 i 30 af 35 runder af 2025/26, som den ikke havde set, og i 11 af 13 runder i denne sæson. '
                'Transferråd: 60 point mere end v3, men det er ikke sikkert. Cirka 100 mere end simpel form. Kontrolleres mod v3 på GW17–20.',
         note='model_v4.md'),
    dict(name='Model v4 med odds', version='component_v4_odds', status='Tilvalg',
         changes='Holdenes forventede mål er halvt modellens og halvt bookmakernes. Resten er som i v4.',
         result='Bedre prognoser end v4 uden odds i 26 af 35 runder af 2025/26. '
                'Transferråd: 8 og 20 point mere i to test, som kan være held. Vælges på Mit hold.',
         note='model_v4.md'),
    dict(name='Model v5', version='component_v5', status='Afprøves',
         changes='Som v4, men spilletiden er lært af kampene og FPL’s skadesstatus på én gang, også for de næste runder.',
         result='Bedre prognoser end v4 i 35 af 35 runder af 2025/26 og 13 af 13 i denne sæson, især for spillere, der vender tilbage. '
                'Men transferrådene gav 16 point færre end v4, så v4 beholder pladsen. Afgøres på GW18–21.',
         note='model_v5.md'),
    dict(name='Model v5 med odds', version='component_v5_odds', status='Afprøves',
         changes='Holdenes forventede mål er halvt modellens og halvt bookmakernes. Resten er som i v5.',
         result='Den bedste prognose i testen, men transferrådene gav 46 point færre end v4 med odds. Det kan være held. Afgøres på GW18–21.',
         note='model_v5.md'),
    dict(name='Målscorer-odds', version='scorer_odds', status='Afprøves',
         changes='Ingenting endnu. Odds på mål og assists gemmes før hver deadline fra GW17.',
         result='Afgøres efter GW28 efter regler, der er skrevet ned på forhånd. I den første kamp var de næsten enige med v4.',
         note='scorer_odds.md'),
    dict(name='Model v3', version='component_v3', status='Sammenligning',
         changes='Spilletid lært af to tidligere sæsoner, holdstyrke målt på xG og justeret for modstandere.',
         result='Bedre prognoser end den tidligere model i alle 35 runder af 2025/26, som den ikke er trænet på. '
                'Transferråd: +28 point mod et simpelt gennemsnit, men det er ikke sikkert. Kontrolleres mod den tidligere model på GW17–20.',
         note='model_v3.md'),
    dict(name='Model v3 med odds', version='component_v3_odds', status='Sammenligning',
         changes='Holdenes forventede mål er halvt modellens og halvt bookmakernes. Spilletiden er som i v3.',
         result='Bedre prognoser for faste spillere i 27 af 35 runder af 2025/26, men kun lidt. '
                'Transferråd: +13 point mod v3 uden odds, som kan være held.',
         note='odds_blend.md'),
    dict(name='Minutmodel v2.1', version='component_minutes_v2_1', status='Pensioneret',
         changes='Kun spilletid: tre trin, nyere kampe vægter mest.',
         result='Bedre end den tidligere model i 105 af 105 tidligere runder, men v3 er klart bedre endnu.',
         note='minutes_v2.md'),
    dict(name='Holdstyrke justeret med pris', version='squad_price_strength', status='Pensioneret',
         changes='Holdets forventede mål bruger også, hvor dyr truppen er.',
         result='Bedre gæt på mål pr. kamp, men ikke bedre pointprognoser på de to udviklingssæsoner.',
         note='model_v4.md'),
    dict(name='Maskinlæring direkte på point', version='direct_point_trees', status='Pensioneret',
         changes='Beslutningstræer gætter pointene direkte, som i modellen OpenFPL.',
         result='Alene dårligere end v4. Blandet 30/70 med v4 gav det næsten ingenting.',
         note='model_v4.md'),
    dict(name='Tålmodighed med transfers', version='saved_value_4', status='Pensioneret',
         changes='Gemmer en transfer, medmindre den er mindst 4 point værd.',
         result='Så lovende ud på to sæsoner (+76 point), men gav intet på den tredje (−7).',
         note='model_v3.md'),
    dict(name='Defensiv oddsvariant', version='component_defensive_odds_v1', status='Pensioneret',
         changes='Kun clean sheets og indkasserede mål fra odds.',
         result='0 af 10 kampe fik odds i testen, så der er intet resultat. Dækket af oddsmodellen for '
                'angreb og forsvar.',
         note='defensive_odds.md'),
    dict(name='Rolle, returminutter og fælles mål', version='component_shared_goals_v1', status='Pensioneret',
         changes='Nyere start/indhop-historik, manuelle returantagelser og fælles mål for holdet.',
         result='Samlet minut-MAE 18,22 → 17,57, men faste spillere blev dårligere: 21,46 → 22,92. '
                'Afløses af minutmodel v2.',
         note='model_evolution.md'),
    dict(name='Rollespecifik spilletid', version='component_role_transitions_v2', status='Pensioneret',
         changes='Spilletid ud fra rolle (starter, rotation, indskifter, reserve) lært af tidligere kampe.',
         result='Bedre for startere og reserver, men det simple gennemsnit var stadig bedre samlet. '
                'Afløses af minutmodel v2.',
         note='role_minutes.md'),
    dict(name='Frekvensprior 0,25 og 0,10', version='component_frequency_025_v1', status='Pensioneret',
         changes='Svagere udglatning af start/indhop/ingen spilletid.',
         result='Færre minutfejl, men dårligere point-CRPS for faste spillere (0,019–0,027 over seeds).',
         note='frequency_prior_experiment.md'),
    dict(name='Dødboldsroller', version='set_piece_roles', status='Pensioneret',
         changes='Flytter en antaget del af mål og assists til straffe-, frispark- og hjørnesparkstagere.',
         result='Vægtene er antagelser uden data at kalibrere mod. Ingen evaluering mulig.',
         note='set_piece_roles.md'),
    dict(name='Præstationsafhængig bonus', version='conditional_bonus_v1', status='Pensioneret',
         changes='Kun bonus: lært af tidligere kampe og simulerede præstationer.',
         result='Små, blandede forskelle. Point-MAE for faste spillere 2,5442 → 2,5463.',
         note='conditional_bonus.md'),
    dict(name='Sidste sæsons xG/xA som prior', version='previous_season_attack_prior_v1', status='Pensioneret',
         changes='Kun xG/xA-udgangspunktet for spillere.',
         result='Små, blandede forskelle. Point-MAE for faste spillere 2,5442 → 2,5354, RMSE lidt højere.',
         note='previous_season_priors.md'),
    dict(name='FPL-assistkorrektion', version='fpl_assist_correction_v1', status='Pensioneret',
         changes='Én fælles faktor mellem xA og FPL-assists.',
         result='Dårligere: point-MAE for faste spillere 2,5442 → 2,5665.',
         note='fpl_assist_correction.md'),
]


def overview_rows():
    order = {s: i for i, s in enumerate(STATUS_ORDER)}
    return sorted(EXPERIMENTS, key=lambda r: order[r['status']])

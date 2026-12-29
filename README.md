# FPL Lab

En lokal app, der forudsiger point for alle FPL-spillere ud fra gratis officielle data, simulerer dit hold og foreslår transfers før næste deadline. Prognoserne gemmes, så de bagefter kan holdes op mod de faktiske resultater.

## Start

Fra repositoryets rod:

```bash
make install
```

```bash
make app
```

Åbn http://127.0.0.1:8501. På Mac kan du i stedet dobbeltklikke på `FPL Lab.command` i mappen. `make test` kører de offline tests. Alle kommandoer bruger projektets egen `.venv`.

## Autopilot

`make autopilot` klarer rutinen herunder: henter data, beregner bank, gratis transfers, salgspriser og chips fra din offentlige FPL-historik, efterkontrollerer færdige runder, gemmer en kørsel med hver model og skriver en kort anbefaling i `artifacts/autopilot/briefing.md`. De sidste 36 timer før deadline henter den også odds, ét opslag pr. kørsel, med din egen nøgle til The Odds API (`ODDS_API_KEY` i `.env`). Uden nøgle eller odds regnes der videre uden. Den gør kun noget, når det er nødvendigt, og logger aldrig ind på FPL. Transfers, du har lavet efter seneste deadline, kan den ikke se: skriv dem ind på siden **Justér**, så bruges de.

Den kan også køre på GitHub, så Mac'en kan være slukket, og rådet kommer som mail. Se [autopiloten i skyen](notes/cloud_autopilot.md).

## Siderne

- **Mit hold:** forslaget, holdet på en bane og hvorfor. Tryk på en spiller for at se prognosen for hver runde i planen.
- **Udvikling:** sæsonen runde for runde, tidligere sæsoner, og om modellen har haft ret.
- **Dokumentation:** hvordan modellen virker, hvad der er testet, og formlerne bag.

Siderne henter og beregner intet selv; autopiloten holder dem opdateret. Fem værktøjer har ingen plads i menuen: **Lang plan** åbnes fra Mit hold, starter med ugens råd og ser op til 10 runder frem, med og uden Wildcard (`?vis=langplan`, se [notatet](notes/long_plan.md)). **Sammenlign spillere** åbnes fra Mit hold eller fra en spillers kort og viser op til tre spilleres point indtil nu, modellens gamle gæt og de kommende runder (`?vis=sammenlign`). **Justér** åbnes nederst på Mit hold under status (`?vis=juster`): skriv en transfer ind, du allerede har lavet, eller få et nyt råd med dine egne ønsker. Derfra åbnes **Alle indstillinger**, den fulde planlægger (`?vis=planlaeg`), og **Analyse og eksperimenter** på http://127.0.0.1:8501/?vis=analyse.

## Arbejdsgang hver runde

1. **Hent data.** Når forrige runde er færdigspillet og FPL har bekræftet resultaterne, hent frisk data med **Beregn nyt råd** på **Justér** eller **Hent seneste data** under **Alle indstillinger**, eller fra terminalen:

   ```bash
   .venv/bin/python scripts/capture_all_players.py --season 2026-2027 --request-interval 0.5
   ```

2. **Opdatér dit hold.** På **Justér**: hent holdet med dit hold-ID, og skriv de transfers ind, du har lavet siden sidste deadline.
3. **Beregn.** Tryk **Beregn nyt råd**. Resultatet vises på **Mit hold**.
4. **Gem før deadline.** Den sidste gemte kørsel før deadline er den, der tæller i evalueringen. Autopiloten gemmer også kørsler med de tidligere modeller, så de kan sammenlignes.
5. **Efterkontrollér.** Når runden er færdig, sammenligner autopiloten den gemte prognose med de faktiske udfald, og resultatet vises på **Udvikling**. I hånden: **Efter runden** på analysesiden.

## Modellen kort

For hver spiller og kamp estimeres spilletid (start, indhop eller ingen spilletid, og minutter), mål og assists ud fra xG/xA, holdets mål for og imod, clean sheets, bonus og øvrige hændelser. Tusindvis af scenarier giver en pointfordeling for hver spiller og for dit hold. Optimeringen finder de bedste lovlige transfers, opstilling og anfører. Siden **Dokumentation** i appen forklarer hvert trin, og fanen **Formler** har regneeksemplet.

- **Model v4** (`component_v4`) giver rådene på **Mit hold** og i autopiloten. Den har lært spilletid, mål, assists og bonus af fire sæsoner og regner pointfordelingen ud uden lodtrækning. Se [hvad den gør, og hvordan den er testet](notes/model_v4.md).
- **Model v3** (`component_v3`) og **den tidligere model** (`component_baseline_v1`) gemmes hver runde som sammenligning.
- **Model v5** (`component_v5`) er på prøve og gemmes også hver runde. Den er v4, hvor spilletiden også er lært af FPL's skadesstatus. Prognoserne er bedre, især for spillere, der vender tilbage, men transferrådene var ikke bedre i testen. Se [resultatet](notes/model_v5.md).
- **Model v6** (`component_v6`) er også på prøve. Den er v5, hvor spilletiden i næste runde også ser på andre managers køb og salg, og pointfordelingen justeres til sidst. Den er resultatet af en systematisk jagt gennem syv slags idéer. Næste runde blev lidt bedre, men ikke transferrådene. Se [hvad der blev prøvet](notes/model_search.md).
- **Model v4 med odds** (`component_v4_odds`) er den samme model, hvor bookmakernes odds tæller halvt i holdenes forventede mål. Slå **Regn med bookmakernes odds** til på **Mit hold**. Se [hvad testen viste](notes/odds_blend.md).
- **Odds til angreb og forsvar** er et ældre forsøg oven på den tidligere model og ligger i Transferlaboratoriet.
- Alle andre forsøg er pensioneret. Se [status for alle modelforsøg](notes/experiments.md).

Hvordan prognoser og nye modeller vurderes, er fastlagt på forhånd i [evalueringsprotokollen](notes/evaluation_protocol.md), som også indeholder logbogen over runderne.

## Begrænsninger

- Fordelingerne er **ikke dokumenteret kalibrerede**. Få runder er evalueret prospektivt.
- Spilletid er uafhængig mellem spillere. Modellen kender ikke en sammenhængende startellever.
- Skadesstatus er FPL's officielle chance for næste runde. Senere runder er scenarier, ikke prognoser for raskmelding.
- Bank, gratis transfers og salgspriser beregnes fra offentlig historik og kontrolleres mod FPL's tal. Stemmer de ikke, bruges listepriser som markerede estimater.
- Transferforslagene slog spillernes pointgennemsnit i [testen](notes/model_v5.md), men det er få sæsoner. Omkring 80 % af den viste gevinst blev til virkelighed, og den enkelte transfer svinger meget.
- Bonus er lært af kampens hændelser, ikke en fuld BPS-beregning.
- Optimeringen maksimerer forventede point. Den tager ikke højde for rang, ejerskab eller risikovilje.

## Mere

- [Teknisk reference](notes/technical_reference.md): data, antagelser, evaluering, gæstetilstand og kommandoer i detaljer.
- [Efterkontrol af gemte forslag](notes/daily_forecast_review.md)
- [Chips](notes/chips.md), [chipplanen](notes/chip_plan.md) og [transferforløb](notes/my_team_transfers.md)
- Gamle prognosecaches kan flyttes til side med `make prune-caches` (prøvekørsel; tilføj `--apply` i scriptet for at flytte). Alt, en efterkontrol kan få brug for, beholdes.

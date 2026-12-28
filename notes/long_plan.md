# Plan længere frem end fire runder

Fra GW20 får alle fire nye chips (Wildcard, Free Hit, Bench Boost og Triple Captain), som skal bruges senest i GW38. Kontrolleret i FPL's egne data 28. december 2026. Hold, bank og gratis transfers nulstilles ikke. Et Wildcard kan bygge et helt nyt hold, og fire runder er kort tid at vælge det på.

## Test på tidligere sæsoner. Fastlagt 28. december 2026, før kørslen

- **Prognoser:** model v4, trænet uden den sæson, der testes (2023/24, 2024/25 og 2025/26). Ved hver deadline fra GW5 regnes op til 10 runder frem med det, man vidste dengang. Modellen er trænet til 0–3 runder frem; længere ude bruges den del, der er trænet til 3.
- **Del 1, hvor langt modellen kan se:** de 30 spillere med flest forventede point i hver runde, delt efter hvor mange runder prognosen ser frem. Forventet mod faktisk. Sammenlignet med samme udvalg efter pointgennemsnit.
- **Del 2, Wildcard (hovedresultat):** ved GW8, 11, 14 … 29 bygges det bedste hold for £100m på summen af de næste 2, 4, 6, 8 eller 10 runder. Holdet spiller 10 runder, med appens almindelige transferråd bagefter. Point tælles, ens for alle bortset fra det valgte hold. 24 vinduer.
- **Del 3, almindelige transfers:** de 10 hold pr. sæson fra `notes/season_backtest.md` spiller GW5–38 med råd bygget på 4, 6 eller 8 runder.
- **Del 4, hvad et Wildcard er værd** (tilføjet efter del 1–3, men før del 4 blev kørt): de samme 10 hold pr. sæson har spillet med de ugentlige råd. I hvert af de 24 vinduer sammenlignes at spille videre med at bruge et Wildcard for holdets salgsværdi, valgt på 10 runder. Point tælles over de næste 10 runder. Forskellen vises også i de runder, hvor en klub har to kampe eller ingen, for sig.
- **Valg:** Wildcard-planen får som standard den horisont, der gav flest point i del 2. De ugentlige råd bliver på fire runder, medmindre en længere horisont er bedre med et 95 %-interval, der ikke rummer nul.
- Vinduerne overlapper, og der er kun tre sæsoner, så usikkerheden er stor. Resultatet rapporteres, uanset hvad det viser.

## Resultat, 28. december 2026 (`scripts/long_plan_test.py`)

**Del 1.** Snit af de 30 spillere med flest forventede point pr. runde. r er sammenhængen mellem forventet og faktisk for de 150 højest rangerede.

| Runder frem | v4 forventet | v4 faktisk | Pointgennemsnit faktisk | r, v4 | r, pointgennemsnit |
|---:|---:|---:|---:|---:|---:|
| 0 (næste) | 4,83 | 4,70 | 4,08 | 0,249 | 0,176 |
| 3 | 4,41 | 4,28 | 3,89 | 0,224 | 0,164 |
| 6 | 4,43 | 4,06 | 3,76 | 0,205 | 0,154 |
| 9 | 4,47 | 4,02 | 3,75 | 0,212 | 0,159 |

Modellen er bedre end pointgennemsnittet i alle afstande. Fra fire runder frem og længere lover den lidt for meget (op til 0,45 point pr. spiller), fordi den ikke er trænet så langt ude.

**Del 2.** Wildcard valgt på forskellige horisonter, point over de næste 10 runder mod valg på 4 runder. 24 vinduer.

| Valgt på | Med transfers bagefter | 95 % | Uden transfers bagefter | 95 % |
|---:|---:|---:|---:|---:|
| 2 | −7,4 | −25,9 til +11,2 | −2,5 | −21,1 til +15,3 |
| 6 | −7,5 | −22,4 til +6,4 | −3,4 | −12,2 til +6,0 |
| 8 | −0,7 | −16,5 til +13,9 | **+17,2** | +3,4 til +31,4 |
| 10 | +1,3 | −13,5 til +16,3 | **+14,6** | +1,3 til +28,4 |

Laver man transfers bagefter, er horisonten uden målbar betydning. Lader man holdet stå, er 8–10 runder bedre end 4. Standard er 10 efter den fastlagte regel.

**Del 3.** Ugentlige transfers, GW5–38: 6 runder gav +2 point pr. sæson (−31 til +37), 8 runder −25 (−58 til +7) mod 4. De ugentlige råd bliver på fire runder.

**Del 4.** Et Wildcard mod at spille videre: **+15,2 point over 10 runder (−3,5 til +36,0)**, plus i 55 % af 240 forsøg, 10 nye spillere i snit. Gevinsten kom i de første fem runder. Ved GW20 var den +10, +11 og −23. Runder med dobbelte og tomme kampe gav ikke mere (+0,98 mod +1,69 pr. runde), men testen valgte ikke tidspunktet efter dem.

**FPL's tilbagekomstdatoer** (75 skader og 22 karantæner i denne sæson, sidste oplysning om hver dato). Efter en skade spillede 29 % i første kamp fra datoen, 45 % i anden og 57 % i tredje; datoen blev flyttet senere i 37 % af tilfældene. Efter karantæne spillede 82 % i første kamp.

## Reglerne på siden Lang plan

1. **Planen fortsætter den på Mit hold** (tilføjet 28. december 2026): holdet i hver af de fire runder ligger fast, indtil et eventuelt Wildcard, og de chips, Mit hold har planlagt, er med, for eksempel et gammelt Free Hit i GW19. Ved et Wildcard gælder det kun runderne før. Regnet 28. december kostede det 5 ventede point over 10 runder mod kun at låse holdet i GW18 (596,8 mod 602,0), men søgningen er selv 2–4 point usikker, og del 3 viste, at en længere horisont ikke gav flere point i praksis. Er der intet råd endnu, lægges et ubrugt gammelt Free Hit i GW19. Har du fravalgt en spiller, som rådet vil købe, eller er han blevet for dyr, regnes planen uden rådet, og siden siger det.
2. Planen regnes uden Wildcard og med Wildcard i hver mulig runde, der har mindst fire runder tilbage i planen. Transfers optimeres samtidig: højst to pr. runde og i alt én pr. runde i planen.
3. Under 15 ventede point er rådet at gemme Wildcardet. Grænsen er testens gennemsnit. Den ventede gevinst fra planen og den faktiske fra testen er ikke målt på samme måde, så grænsen er en tommelfingerregel. Slutter planen i GW38, bruges chippen, når den ventes at give noget.
4. Spillere med en dato fra FPL tæller med fra datoen. Efter en skade tæller den første kamp halvt. Uden dato er de ude i hele planen.
5. Planer, der ligger inden for 3 point, kaldes lige gode. Søgningen stopper efter et minut og kan være 2–4 point fra det bedste.
6. Siden viser først en retning: spillere, der er kommet til eller væk efter seks runder i mindst to tredjedele af planerne. Et enkelt skift langt fremme er kun ét af mange næsten lige gode.
7. Siden advarer, når rådet på Mit hold er ændret, siden planen blev lavet.
8. Planen gemmes i `artifacts/long_plans` og indgår hverken i det ugentlige råd, autopiloten eller bedømmelsen af modellerne.

**Hvorfor reglen om Mit hold kom til:** 28. december sagde Lang plan "sælg Isak, køb Calvert-Lewin", mens Mit hold sagde "behold holdet". Den lange plan var regnet på ældre data og kendte ikke det gamle Free Hit. Med samme data gav de to valg det samme over 10 runder (600,9 point hver), så forskellen betød intet, men så ud som to forskellige råd.

**Ikke dækket:** Free Hit, Bench Boost og Triple Captain i anden halvdel, prisændringer og nye skader. Spillere, der vender tilbage, får stadig for lav startchance af v4 (målt 28. december).

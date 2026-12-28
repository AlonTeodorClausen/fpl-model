# Gode runder til chips i resten af sæsonen

Brugeren vil have nogle gode muligheder for hver chip, ikke én sikker runde. FPL's kampprogram er kendt til GW38, men viser 28. december 2026 præcis én kamp pr. klub i alle runder. Cupkampe flytter senere nogle af dem, så nogle klubber får ingen kamp i én runde og to i en anden.

## Test på tidligere sæsoner. Fastlagt 28. december 2026, før kørslen

- **Hold og prognoser:** de samme 10 tilfældige hold pr. sæson som i `notes/season_backtest.md`, med v4's ugentlige råd og de gemte prognoser fra `scripts/long_plan_test.py` (2023/24–2025/26, v4 trænet uden den testede sæson).
- **Rundetyper:** *normal* = alle klubber har én kamp. *Dobbelt* = mindst to klubber har to kampe; 4 eller flere vises for sig. *Tom* = mindst fire klubber har ingen kamp, og ingen har to.
- **Del 1, værdi pr. rundetype:** faktisk og forventet gevinst for Triple Captain (anføreren én gang mere), Bench Boost og Free Hit (det bedste hold for holdets salgsværdi mod holdets egen opstilling) i hver runde GW5–38.
- **Del 2, valg mellem normale runder:** fra GW20–29 ses op til 10 runder frem. Den normale runde med størst forventet gevinst for holdet, som det ser ud ved udgangspunktet, sammenlignes med gennemsnittet af de normale runder i vinduet. Gevinsten tælles med det hold, der faktisk var der.
- **Del 3, Wildcard:** bruges i hver runde GW20–33 med de første 5 hold. Point over de næste 8 runder mod at spille videre. Runder, hvor en dobbeltrunde kommer 1–2 runder efter, mod resten. Bench Boost i den første dobbeltrunde bagefter regnes med og uden Wildcard.
- **Usikkerhed:** hold i samme runde møder de samme kampe. 95 %-intervaller trækkes derfor på runder, ikke hold.

**Regler for siden, fastlagt på forhånd:**
1. En chip foreslås i dobbelte eller tomme runder, hvis den i snit gav mere der end i normale runder.
2. Normale runder rangeres kun som gode bud, hvis del 2 giver et 95 %-interval over nul. Ellers vises de som reserve uden løfte.
3. "Wildcard lige før en dobbeltrunde" foreslås kun, hvis del 3 giver mere end de andre runder.
Resultatet rapporteres, uanset hvad det viser. Der er kun tre sæsoner og få dobbelte og tomme runder.

## Resultat, 28. december 2026 (`scripts/chip_options_test.py`, `artifacts/chip_options.json`)

**Del 1.** Faktisk gevinst i snit pr. runde, 95 %-interval i parentes.

| Rundetype | Runder | Triple Captain | Bench Boost | Free Hit |
|---|---:|---:|---:|---:|
| Normal | 80 | 6,3 (5,6–7,1) | 7,0 (6,3–7,7) | 7,6 (4,5–10,7) |
| Dobbelt, alle | 13 | 7,9 (6,2–9,6) | 8,8 (7,0–11,2) | 17,4 (7,0–27,7) |
| Dobbelt, 2–3 klubber | 8 | 9,5 (7,6–11,3) | 8,6 (6,1–12,3) | 15,7 (4,4–28,0) |
| Dobbelt, 4+ klubber | 5 | 5,4 (4,0–7,0) | 9,2 (7,5–11,7) | 20,2 (−0,3–35,7) |
| Tom, 4+ klubber | 6 | 7,5 (4,9–9,7) | 2,8 (0,2–7,1) | 15,0 (10,2–19,9) |

- **Free Hit** er cirka dobbelt så meget værd i tomme og dobbelte runder. I tomme runder gav den minus i 12 % af tilfældene mod 34 % i normale.
- **Bench Boost** vinder et par point i dobbeltrunder og er dårlig i tomme runder.
- **Triple Captain** vinder også et par point, men modellen lovede for meget i dobbeltrunder (10,1 mod 7,9).

**Del 2.** Den bedste normale runde mod gennemsnittet af de normale runder i vinduet: Triple Captain −0,4 (−1,3 til +0,5), Bench Boost **+0,8 (+0,3 til +1,4)**, Free Hit +3,3 (−1,1 til +7,8).

**Del 3.** Wildcard 1–2 runder før en dobbeltrunde: +12,5 over 8 runder (−5,4 til +29,4, 16 runder). Andre runder: −2,2 (−13,6 til +9,2, 26 runder). Bench Boost i dobbeltrunden blev ikke bedre af et Wildcard lige før: 7,0 mod 7,6.

**Forbehold.** Prognoserne kendte det endelige kampprogram op til 10 runder før, så dobbeltrunder er set tidligere, end man kunne i virkeligheden. Der er kun 13 dobbelte og 6 tomme runder, og en chip i én runde svinger meget.

## Hvor det ventes i 2026/27 (kontrolleret 28. december 2026)

| Runde | Hvad | Hvorfor | Hvor sikkert |
|---|---|---|---|
| GW30 (20. marts) | Fire klubber mangler kamp | Ligacupfinalen. Semifinaler: Everton–Man City og Liverpool–Crystal Palace, afgjort 2.–3. februar. Berørte kampe: Everton–Spurs, Man City–Man Utd, Fulham–Liverpool og Ipswich–Crystal Palace; to af dem flyttes | Meget sandsynligt |
| GW33 (24. april) | Op til otte klubber mangler kamp | FA Cup-semifinaler samme weekend. Klubberne kendes efter kvartfinalerne 3.–4. april | Meget sandsynligt |
| GW32 (17. april) | Nogle klubber har to kampe | Ledig hverdag, og det mest nævnte sted til de flyttede kampe. I 2024/25 og 2025/26 lå den største dobbeltrunde også lige før semifinalerne | Muligt |
| GW35–36 (8.–15. maj) | Nogle klubber har to kampe | De sidste ledige hverdage | Muligt |

GW25–26 er også nævnt for Fulham–Liverpool, men kun hvis Liverpool når finalen og undgår en europæisk ekstrarunde, så den vises ikke. GW37 (FA Cup-finalen) ventes ikke at mangle kampe. Kilder: [Premier League](https://www.premierleague.com/en/news/4675720/how-do-other-competitions-fixtures-affect-the-premier-league-and-its-clubs), [Fantasy Football Scout, december](https://www.fantasyfootballscout.co.uk/2026/12/17/blank-double-gameweeks-what-the-efl-cup-semi-final-draw-means-for-fpl), [Fantasy Football Scout, november](https://www.fantasyfootballscout.co.uk/2026/11/09/when-are-the-fpl-blank-and-double-gameweeks-in-2026-27), [Fantasy Football Hub](https://www.fantasyfootballhub.co.uk/fpl-blank-double-gameweek-guide).

## Reglerne på siden

1. **Free Hit** foreslås i tomme runder, den største først. Den er lige så god i dobbeltrunder, men der kan kun bruges én chip pr. runde, og Bench Boost og Triple Captain har kun dobbeltrunderne.
2. **Bench Boost** foreslås i dobbeltrunder, den største først. Som reserve vises den nærmeste normale runde, hvor bænken i planen har flest forventede point (del 2).
3. **Triple Captain** foreslås i dobbeltrunder, først dem Bench Boost ikke tager. Normale runder rangeres ikke, fordi del 2 viste, at det ikke virker.
4. **Wildcard** foreslås runden før en ventet dobbeltrunde. Den bedste af de nærmeste runder fra Lang plan vises også, og den står først, når den er god nok til at være et råd.
5. De fire første bud må ikke ligge i samme runde. De er et udgangspunkt, ikke en plan, og de ændrer ikke rådene på Mit hold.
6. Så snart FPL's kampprogram selv viser en tom eller dobbelt runde, gælder det i stedet for forventningen. Når de tomme runder er på plads, og alle kampe har en runde, forsvinder de dobbeltrunder, der ikke blev til noget.

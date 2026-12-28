# Plan for chips, der udløber

Chips i første sæsonhalvdel forsvinder efter GW19, i anden halvdel efter GW38. Når udløbet er inden for de fire runder, modellen ser frem, regnes alle lovlige placeringer igennem sammen med transfers.

## Test på tidligere sæsoner. Fastlagt 23. december 2026, før kørslen

- **Hold og prognoser:** de samme 10 tilfældige hold pr. sæson og de gemte prognoser fra `notes/season_backtest.md`. Holdene spiller GW5–38 med v3's transferråd, og hver runde gemmes truppen, før der bruges chip. 2025/26 er hovedresultatet, fordi v3 er trænet på de to andre.
- **Bench Boost:** forventet mod faktisk antal point fra de fire på bænken, efter automatiske udskiftninger. Gevinsten er point for alle 15 minus point for det almindelige hold.
- **Free Hit:** det bedste lovlige hold for én runde for holdets salgsværdi, mod holdets egen opstilling. Forventet mod faktisk.
- **Valg af runde:** ved starten af hvert vindue på tre runder vælges runden med størst forventet gevinst. Den faktiske gevinst sammenlignes med gennemsnittet af de tre runder. Truppen holdes fast i vinduet.
- **Tætte runder:** faste spilleres minutter (startet mindst 4 af klubbens seneste 5 kampe) delt efter antal dage siden klubbens forrige kamp.
- Resultatet rapporteres, uanset hvad det viser. Holdet i samme runde møder de samme kampe, så 10 hold er ikke 10 uafhængige svar.

## Resultat, 23. december 2026 (`scripts/chip_replay.py`, `artifacts/chip_replay.json`)

960 vinduer: 10 hold, 3 sæsoner, GW5–36. "Normale" runder har præcis én kamp pr. klub, som GW17–20 i år.

| | Bench Boost, alle | Bench Boost, normale 2025/26 | Free Hit, alle | Free Hit, normale 2025/26 |
|---|---:|---:|---:|---:|
| Forventet | 9,1 | 10,3 | 7,5 | 5,6 |
| Faktisk | **7,8** | **9,1** | **8,5** | **5,5** |
| Andel med tab | 0 % | 0 % | 31 % | 34 % |
| Valgt runde mod gennemsnittet af tre | +0,9 | +1,1 | +4,5 | +4,4 |

- **Bench Boost er næsten altid et plus**, men lidt mindre end forventet. Forskellen skyldes blandt andet, at forventet tæller hele bænken, mens faktisk trækker de point fra, bænken alligevel ville have givet ved automatiske udskiftninger.
- **Free Hit holder gennemsnittet, men svinger meget:** spredningen er 17 point, og hver tredje giver minus. I dobbelt- og tomme runder er den meget mere værd end i normale.
- **Modellen vælger runde lidt bedre end tilfældigt.** For Bench Boost i normale runder er fordelen kun 0,7 point over alle tre sæsoner.
- **Tætte runder:** faste spilleres minutter var 71,5 / 69,1 / 70,5 med 2–3 dages hvile mod 70,7 / 71,0 / 70,8 med 6 eller flere. Der er intet grundlag for at trække minutter fra i juleprogrammet.
- **Afvigelse fra planen:** Free Hit er her sammenlignet med holdets egen opstilling uden nye transfers. I appen regnes den mod den bedste plan med transfers, og derfor er værdien der lavere.

## Reglerne i appen

1. Kun ubrugte chips, der udløber inden for horisonten, får et råd. Den fælles plan med transfers løses for hver lovlig placering; med tre eller fire chips prøves de ti bedste kombinationer af enkeltplaceringer.
2. Planen med højest målværdi vælges. Er flere runder for Free Hit inden for 1 point, vælges den seneste, fordi chippen også er en forsikring mod skader.
3. En chips værdi er planen med den minus samme plan uden den, hvor transfers må tilpasse sig i begge.
4. Spillere, der er mindst lige så dyre og højst lige så gode i alle runder som spillere fra fem andre klubber, udelades i chipberegningen. Uden det nåede beregningen ikke et svar på 30 sekunder. Kontrolleret på GW17 med tre og otte klubber: samme målværdi i alle seks planer.

**Ikke dækket:** chips i anden halvdel (GW20–38) får først råd, når GW38 er inden for horisonten. Indtil da viser Lang plan gode muligheder for hver chip, se `notes/chip_options.md`.

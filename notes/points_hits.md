# Pointfradrag: kan en ekstra transfer til −4 betale sig?

Appen har aldrig foreslået en transfer, der koster point. Reglen blev valgt fra starten og er aldrig prøvet.

## Hvad en hurtig måling viste (28. december 2026)

På de tre sæsoner, der allerede er brugt til at vælge andre ting, og med en enklere regel end appens (én plan pr. runde, valgt på summen af fire runder):

- Med fradrag tilladt fik v4 81 point mere pr. sæson (95 % +28 til +137) og var bedst for 23 af 30 hold.
- Pr. sæson +30, +177 og +35. Uden de to bedste runder var gevinsten kun +2 i to af sæsonerne.

Det er et fingerpeg, ikke et bevis. Reglerne herunder er skrevet, før appens rigtige planlægger er kørt med fradrag, og før 2022/23 er brugt.

## Test. Fastlagt 28. december 2026, før kørslen

- **Prognoser:** v4, trænet uden den sæson, der testes, og med FPL's skadesstatus før hver deadline. For 2023/24–2025/26 er det de gemte prognoser fra testen af v5.
- **Frisk sæson:** 2022/23, GW20–38. Kilden har først startere og xG fra GW16. v4 trænes til det på de tre senere sæsoner. Sæsonen har aldrig været brugt til at vælge en transferregel. Tal fra sæsonen før findes ikke, så modellen er lidt svagere der.
- **Hold:** 10 tilfældige hold pr. sæson, trukket som i `notes/season_backtest.md`. 30 hele sæsoner fra GW5 og 10 halve fra GW20.
- **Planlægger:** appens egen, som regner fire runder samlet, og kun første runde udføres. Før er kun den enklere regel afprøvet.
  - *Som nu:* højst to transfers pr. runde, højst fire i planen, ingen fradrag.
  - *Med fradrag:* højst to transfers pr. runde, højst otte i planen, 4 point pr. ekstra transfer. Ingen ekstra margin.
- **Mål:** point efter fradrag. 95 %-intervallet findes ved at trække blokke på fire runder, som alle hold i sæsonen deler.

**Afgørelse:**

1. **Bruges i rådet**, hvis alle tre holder: snittet over de tre hele sæsoner er positivt med hele 95 %-intervallet over 0, mindst to af de tre sæsoner er positive, og 2022/23 er positiv.
2. **Bliver et valg, der er slået fra**, hvis snittet over de tre sæsoner er positivt, og mindst tre af de fire sæsoner er positive.
3. **Bygges ikke** ellers.

Resultatet rapporteres, uanset hvad det viser, og reglerne ændres ikke bagefter. Vises også: antal fradrag, gevinst pr. fradrag, de dårligste hold og hvor mange søgninger der ramte tidsgrænsen.

**Begrænsninger:** søgningen stopper 0,2 % fra det bedste og efter 20 sekunder, ens for begge. Ingen chips. Tre af sæsonerne er de samme som i den hurtige måling, så kun 2022/23 er helt frisk.

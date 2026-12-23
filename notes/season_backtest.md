# Test på hele sæsoner

Formålet er at afgøre med langt flere runder end tre, om prognoserne er gode, og om transferrådene giver point.

## Data

Vaastav Anand, [FPL Historical Dataset](https://github.com/vaastav/Fantasy-Premier-League/) (MIT), fastlåst version `7ca01d38`. Hent med `scripts/fetch_history.py`; filerne bliver lokalt. Brugt: 2023/24, 2024/25 og 2025/26, i alt 114 runder. 2022/23 er udeladt, fordi startere og xG mangler i GW1–15.

Kontrolleret: 380 kampe pr. sæson, alle afsluttet; 22 startere pr. kamp; ingen uoverensstemmelser i runde, kampstart eller modstander. Ti rene kopier i 2025/26 og 322 manager-rækker i 2024/25 er fjernet.

## Sådan ligner testen virkeligheden

Ved hver deadline fjernes alt, der skete senere, også resultater af senere kampe. En automatisk test ændrer fremtiden og kontrollerer, at prognosen er præcis den samme.

Forskelle fra virkeligheden:

- **Ingen skadesnyheder.** Kilden gemmer ikke, hvad FPL skrev før hver deadline. Både prognoser og transfers er derfor dårligere stillet end i appen.
- Deadline sættes til 90 minutter før rundens første kamp.
- Før 2025/26 gav defensive bidrag ikke point. De er slået fra i de sæsoner.
- Spillere, der har skiftet klub eller mangler rækker, får ingen prognose, som i den almindelige evaluering.

## Del 2: giver transferrådene point? Fastlagt før kørslen

- **Hold:** 10 tilfældige lovlige hold pr. sæson ved GW5, udtrukket efter hvor mange managers der ejede spillerne, med en pris på £96–100m. Altså typiske hold, ikke modellens egne.
- **Forløb:** GW5–38. Én gratis transfer pr. runde, højst fem opsparet, højst to pr. runde. Ingen pointfradrag og ingen chips. Rigtige priser og FPL's salgsregel.
- **Beslutning:** appens optimering på summen af de næste fire runders forventede point. Transferen med den højeste målværdi vælges, også når gevinsten er lille, præcis som i appen.
- **Strategier:** (1) ingen transfers, (2) simpel form: hver spillers pointgennemsnit, (3) standardmodellen, (4) v2.1. Hver strategi vælger selv XI og anfører; "ingen transfers" bruger v2.1 til det.
- **Primært mål:** samlede point pr. sæson for v2.1 minus simpel form. Det svarer på, om modellen er bedre end at følge med i tabellen over point.
- **Sekundært:** v2.1 minus v1, og forventet mod faktisk gevinst pr. transfer over fire runder, delt op efter hvor stor modellen troede gevinsten var.
- Forventet gevinst måles på samme måde som faktisk: forskellen mellem den købte og den solgte spillers point i de fire runder.
- Resultatet rapporteres, uanset hvad det viser. Regler, hold og modeller ændres ikke bagefter.

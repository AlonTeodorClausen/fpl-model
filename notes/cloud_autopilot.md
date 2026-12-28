# Autopiloten i skyen

Fra 24. december 2026 kan autopiloten køre på GitHub i stedet for på Mac'en. Så behøver intet være tændt eller åbent. Beregningen er den samme kode og de samme faste indstillinger; kun stedet er nyt.

## Sådan hænger det sammen

- **Koden** ligger i det offentlige lager. **Dit hold, dine prognoser og nøglen til odds** ligger i et privat lager, som også kører autopiloten. Intet privat skrives i det offentlige.
- **Hvornår:** GitHub bliver bedt om at starte hver time fra kl. 6 til 23 dansk tid. Autopiloten afgør selv, om der er noget at gøre: tre beregninger pr. runde, ved den første start efter 36, 18 og 5 timer før deadline. Kunne den ikke give et råd, prøver den igen efter to timer.
- **GitHub kommer for sent.** Den første tidsplan havde fire faste tidspunkter om dagen. Fra 24. til 27. december kom kun omkring to af dem, 5–7 timer forsinket, og lørdagens kørsel før GW17-deadline kom først bagefter. Derfor spørges der oftere. Et præcist ur kræver en tjeneste uden for GitHub.
- **Når FPL ikke har bekræftet en runde:** kampe, der er færdigspillet, tæller med i prognosen, selv om bonuspointene er foreløbige. I travle uger kommer bekræftelsen ellers for tæt på næste deadline. Efterkontrollen venter stadig på de endelige tal.
- **Besked:** en sag pr. runde i det private lager, som GitHub sender som mail. Den kommer, når rådet er klar (tidligst 36 timer før deadline), hvis rådet ændrer sig, og efter den sidste planlagte kørsel før deadline. Resultatet skrives samme sted, når runden er færdig. Kan autopiloten ikke køre, kommer der også en besked.
- **Hukommelse:** udgivelsen `tilstand` i det private lager. Hver kørsel begynder med at hente den og slutter med at gemme en ny. De tre nyeste beholdes, og alle odds og alle tællende prognoser gemmes hele sæsonen.
- **Appen** henter selv det nyeste, når den åbnes, og sender dine valg (odds til eller fra, gemt hold) den anden vej. Et valg, autopiloten ikke har set endnu, bliver aldrig overskrevet.
- **Pris:** gratis inden for GitHubs månedlige kvote til private lagre. Uden betalingskort stopper kørslerne, hvis kvoten bliver brugt; der kommer ingen regning.

## Opsætning

Det private lager indeholder kun `cloud/autopilot.yml` som `.github/workflows/autopilot.yml` og disse indstillinger:

| Navn | Slags | Indhold |
|---|---|---|
| `ODDS_API_KEY` | hemmelighed | nøglen til The Odds API, sat af ejeren selv |
| `KODELAGER` | variabel | det offentlige lager, `ejer/navn` |
| `PROJEKTMAPPE` | variabel | projektmappens fulde sti på Mac'en; gemte prognoser peger på deres data med den |

På Mac'en står lagerets navn i `data/processed/cloud.json` (`{"repo": "ejer/navn"}`). Så længe filen er der, lader `make autopilot` arbejdet blive på GitHub. Fjernes den, er alt som før.

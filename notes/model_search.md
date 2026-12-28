# Modeljagten: kan prognosen blive bedre med de data, vi har?

28. december 2026. Afsnittet "Regler" er skrevet og gemt, før den første idé er målt.

## Spørgsmålet

Ejeren har bedt om, at modeller bliver prøvet, indtil der ikke er mere at hente i de data, vi har. Det gælder også udsvingene fra uge til uge og de sjældne store runder (halerne).

## Nye oplysninger, som ingen model har brugt

FPL's egen side er gemt fra timerne før hver deadline siden 2022/23. v5 brugte kun skadesstatus. Filerne har også:

- hvem der står først til straffe, frispark og hjørner
- FPL's egen forventning til næste runde
- køb og salg i ugen op til deadline
- ejerskab og prisændringer lige før deadline

Appen kan hente det samme gratis.

## Regler

**Sæsonerne.** Der ledes på 2023/24 og 2024/25. Hver sæson bliver forudsagt af modeller, der er lært uden den. Anden halvdel af 2022/23 er en ekstra kontrol. 2025/26 må bruges til at lære af, men ingen idé må måles på den. 2025/26 og denne sæson bruges først til sidst, en gang, på en færdig og låst model.

**Målet.** CRPS er fejlen på hele pointfordelingen, lavere er bedre. Den måles for alle spillere og for faste spillere. Ved siden af vises fejlen på de forventede point (RMSE), hvor godt chancen for mindst 10 point passer (Brier), og hvor tit 80 %-intervallet rammer.

**Hvornår kommer en idé med?** Når CRPS for alle spillere er lavere i begge sæsoner, hele 95 %-intervallet er under 0, og hverken RMSE eller Brier for 10 point bliver dårligere.

**Hvad skal prøves?** Mindst disse syv familier:

1. de nye oplysninger i spilletid, mål og assists
2. andre måder at lære spilletid på
3. andre måder at lære mål, assists og bonus på
4. modeller, der gætter hele pointfordelingen direkte
5. andre modeller for holdenes mål
6. udsving og haler: skævere fordelinger, bredde pr. spiller og efterjustering
7. sammenhæng mellem spillere på samme hold, målt på et helt holds point

**Hvornår stoppes der?** Når alle syv familier er prøvet, og en sidste runde med kombinationer af det bedste giver under 0,1 % lavere CRPS.

**Den afgørende test.** Den færdige model låses og måles en gang mod v5 og v4 på 2025/26 og på denne sæson fra GW4. Den består, hvis alle fem krav holder:

- CRPS for alle spillere i næste runde er lavere end v5's; på 2025/26 skal hele 95 %-intervallet være under 0
- CRPS for faste spillere i næste runde er ikke højere end v5's
- CRPS for alle spillere 1–3 runder frem er ikke højere end v5's
- RMSE for faste spillere er ikke højere end v5's
- 80 %-intervallet for faste spillere rammer mellem 70 % og 92 %

**Transferspillet** køres på alle tre hele sæsoner og vises, uanset hvad det siger. Kun en model, der består og mindst er lige så god som v4 i transferspillet, bliver foreslået til rådene. Ellers kører den med på prøve ligesom v5.

**De låste modeller** (baseline, v3, v4 og v5, med og uden odds) ændres ikke. De bliver bedømt efter GW20 og GW21 som aftalt i [protokollen](evaluation_protocol.md).

Forbehold: Mange idéer på de samme to sæsoner giver altid nogle falske fund. Derfor skal tallene fra jagten tages med et gran salt, og kun den afgørende test tæller. 2025/26 har før afgjort v3, v4 og v5 og er derfor ikke helt frisk.

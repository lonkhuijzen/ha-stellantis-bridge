# Stellantis Bridge 0.1.1

Alleen-lezen Home Assistant-integratie voor **Jeep 2.0 (SSDP EU)** en
**MyOpel (PSA Nederland)**. Per configuratie kies je één voertuig. De VIN bepaalt
de identiteit van apparaat en entiteiten. Beide accounts kunnen tegelijk actief zijn.

## Home Assistant Marketplace

Voor Home Assistant 2026.12.3 of nieuwer. De Marketplace kan alleen openbare
GitHub-repositories ophalen. Zolang deze repository privé is, werkt toevoegen
via een link niet. Opname in de centrale catalogus is een aparte stap.

Zodra de repository openbaar is:

1. Open **Instellingen → Marketplace → Toevoegen via link** en koppel GitHub indien nodig.
2. Voer `lonkhuijzen/ha-stellantis-bridge` in en kies **Toevoegen**. Kies als type **Integratie** als de Marketplace daarom vraagt.
3. Open **Stellantis Bridge**, installeer de integratie en volg de melding over herstarten.

## Configuratie

1. Open **Instellingen → Apparaten & diensten → Integratie toevoegen → Stellantis Bridge**.
2. Kies **Jeep 2.0**. Vul e-mailadres en wachtwoord in. Kies de Jeep en het interval.
   De integratie bewaart de SSDP-sessie, zonder wachtwoord, PIN of SMS-registratie.
3. Voeg Stellantis Bridge opnieuw toe voor **MyOpel**. Neem de OAuth-waarden
   `CLIENT` en `SECRET` uit je eigen `psa_scripts/psa.py` over. Open de getoonde
   aanmeldlink op je desktop. Plak na het aanmelden de volledige terugkeer-URL
   `mymopsdk://oauth2redirect/nl?code=…&state=…` in het formulier.
   Als de browser geen handler heeft, staat de URL van de laatste omleiding in
   de ontwikkelaarstools onder Netwerk, bij de Location-header van de redirect
   (schakel log bewaren vóór het aanmelden in). Selecteer de Opel en het interval.
   Gebruik per aanmelding een nieuwe link. Kopieer geen tokens uit een andere installatie.

Home Assistant bewaart sessietokens en de PSA-appgegevens in de configuratie-entry.
Bescherm de configuratiemap en back-ups. De tracker kan locatiegeschiedenis opbouwen.
De API-clients vernieuwen tokens. Bij een verlopen of geweigerde sessie is opnieuw
aanmelden via Home Assistant nodig. Standaard wordt de Jeep elke 300 seconden en
de Opel elke 60 seconden uitgelezen. Polling leest de laatste cloudstatus en wekt de auto niet.

## Gegevensmodel

- De twee adapters geven de oorspronkelijke telemetrie ongewijzigd aan `normalize`.
  `Snapshot.raw` bevat in het geheugen de laatste volledige bronrespons. De integratie
  publiceert geen HTTP-links of volledige JSON als entiteit.
- Sensoren voor energie, bereik, accugegevens, laadstatus, laadinstellingen, onderhoud,
  banden, openingen, klimaatprogramma’s, beweging en omgeving verschijnen bij ontvangst.
  De GPS-tracker gebruikt GeoJSON-lengtegraad gevolgd door breedtegraad.
  Booleanwaarden zoals aangesloten, in beweging en daglicht zijn binaire sensoren.
  Ontbrekende velden worden niet naar nul omgerekend. Nieuwe velden uit de mapping
  worden ook tijdens bedrijf toegevoegd. Bij wegvallen wordt de entiteit onbeschikbaar.
- `energies` gaat per energietype voor op `energy`. Ook `preconditionning` en
  `occurence` worden herkend. Bij dubbele representaties blijft de originele respons
  intact. Nieuwe, nog onbekende bronvelden hebben geen automatische HA-entiteit.
- Tijdstempels staan op het bijbehorende veld of de betreffende sectie. Een oude
  meting kan naast nieuwe gegevens staan. Er is geen afgeleide laadstatus,
  accucapaciteit of voorspelling van het laadeinde. `chargingRate` en
  `chargingSpeed` zijn afzonderlijk. `battery.voltage`, `load.capacity`,
  `load.residual` en `health.capacity` hebben geen afgedwongen eenheid.
- Deze versie bevat geen MQTT, rittenhistorie of afstandsbediening.

## Broncode en tests

Home Assistant installeert `py-stellantis-ssdp==0.3.5` als externe dependency.
De map `custom_components/stellantis_bridge/stellantis_psa/` bevat de broncode
van py-stellantis-psa 0.1.0 (commit `107de95093c2de1ff24eb1f68791984f7e2e36bb`).
De Marketplace installeert die map direct mee. De integratie hoeft geen andere
GitHub-repository te lezen. Werk bij een wijziging van de PSA-client de kopie
en de commitreferentie samen bij.

Tests met Python 3.14 in een virtuele omgeving vanuit deze repository:

```sh
python -m pip install py-stellantis-ssdp==0.3.5 homeassistant==2026.12.3 aiogithubapi==26.0.0 pytest pytest-asyncio
python -m pytest -q
```

De tests draaien in HA Core met gesimuleerde Stellantis-antwoorden, zonder
live aanmelding of toegang tot een echt voertuig.

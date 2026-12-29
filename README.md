# Stellantis Bridge 0.3.8

De Bridge migreert de volgende sleutels bij het laden. Controleer vaste ID’s in automatiseringen en dashboards. De achterklepwijziging geldt alleen voor de Compass.

| Oud | Nieuw |
|---|---|
| door_hood_door_status | hood_status |
| door_driver_status | driver_door_status |
| door_passenger_status | passenger_door_status |
| door_rear_left_status | rear_left_door_status |
| door_rear_right_status | rear_right_door_status |
| window_rear_window_status | rear_window_status |
| high_voltage_battery_health_capacity | high_voltage_battery_capacity_retention |
| air_conditioning | climate_control |
| door_rear_window_status | tailgate_status |


Bij de Jeep Compass heet de sensor voor `doorsState.RearWindow` nu **Status achterklep**.
Deze interpretatie is nog niet fysiek bevestigd. De sensor voor
`windowsState.RearWindow` blijft **Status achterruit**.

Beide voertuigen tonen de sensor **Tijdstip uitgesteld laden**.
De Jeep gebruikt `schedule.unitary.start` en de Opel `nextDelayedTime`.
Bij het laden van de integratie wordt de bestaande sensor met achtervoegsel
`_charging_schedule_start` gemigreerd naar `_charging_delayed_time`.
Pas eventuele verwijzingen naar de oude sensor-ID in YAML en dashboards aan.
De instelbare tijdentiteit behoudt haar eigen ID.

## Starttijd uitgesteld laden

Wijzig het tijdstip per auto met **Starttijd uitgesteld laden**. Het tijdveld
(`time`, achtervoegsel `_delayed_charging_start`) toont de laatste tijd uit
de voertuigtelemetrie. Voorbeeld: `PT0S` wordt 00:00 en `PT23H30M` wordt 23:30.
Gebruik hele minuten. De instelling gebruikt de bestaande autorisatie.

De Jeep ontvangt alleen het tijdstip. De Opel ontvangt via MQTT het uur en
de minuten samen met de laadmodus. Bij actief laden vraagt de Bridge direct
laden aan, anders uitgesteld laden. Dat kan uitgesteld laden activeren.
Bij onbekende status wordt geen tijd verstuurd. De Bridge controleert na de
opdracht de tijd opnieuw. De weergegeven waarde kan achterlopen.


## Laden

De schakelaar **Laden** (Engels **Charging**, ID eindigt op `_charging`)
gebruikt de bestaande autorisatie per voertuig. De stand volgt de laatst
ontvangen laadstatus. Alleen `InProgress` en `Charging` geven aan dat de auto laadt.

**Aan** vraagt direct laden aan. **Uit** schakelt de Jeep naar
`immediate: false` en de Opel naar `delayed`. De Opel krijgt het bestaande
starttijdstip uit de actuele telemetrie mee. Ontbreekt dit tijdstip of is het
ongeldig, dan stuurt de Bridge geen Opel-laadcommando. De Jeep ontvangt geen
nieuwe starttijd. Laden kan automatisch hervatten. De schakelaar geeft geen
permanente laadblokkering en bedient de laadpaal niet.


## Voertuig wekken

De knop **Voertuig wekken** (Engels **Wake up**, entiteits-ID eindigt op
`_wake_up`) gebruikt de bestaande autorisatie van de schakelaar voor klimaatregeling.
Roep de knop in een automatisering aan met `button.press`. De Jeep krijgt
een SSDP Wakeup en de Opel een MQTT-statusverzoek via `/VehCharge/state`.
Na bevestiging haalt Home Assistant de telemetrie op en controleert die
15 seconden later opnieuw. De cloud kan nog oude gegevens teruggeven.
De knop verandert de laadstand en de klimaatregeling niet. Reguliere
polling blijft passief. Een time-out leidt niet tot een tweede wekcommando.

## Klimaatmeldingen

Bij een geweigerde Jeep-klimaatopdracht toont Home Assistant de actie en de
SSDP-foutcode uit `failureCause`. De Bridge ververst de telemetrie zonder
de opdracht opnieuw te versturen.

De platformsensor toont voor MyOpel de gebruikte API-koppeling (PSA) en voor Jeep het veld `sdp` uit SPACE.

## Klimaatregeling aan en uit

Kopieer bij handmatige installatie de map `custom_components/stellantis_bridge`
uit deze versie naar de gelijknamige map onder de configuratiemap. Herstart
Home Assistant. De bestaande voertuigen blijven geregistreerd.

Kies onder **Instellingen → Apparaten & diensten → Stellantis Bridge** per
voertuig **Configureren** (tandwiel). De schakelaar **Klimaatregeling** met achtervoegsel
`climate_control` blijft tot activering niet beschikbaar.

- **Jeep** gebruikt een bestaand SSDP Remote-kanaal. Kies **SMS**, voer de
  sms-code en de pincode uit de voertuigapp in.
- **Opel** gebruikt rechtstreeks MQTT via TLS naar `mwa.mpsa.com:8885`.
  Er is geen lokale broker nodig. Kies **SMS** voor een nieuwe registratie.
  SMS telt mogelijk mee voor de apparaatlimiet.
- **Bestaande Opel-registratie** uit het lokale script 06 kan als alternatief
  worden overgenomen. Kopieer alleen `opel_otp.json` naar de hoofdmap met
  `configuration.yaml`, kies **opel_otp.json** en voer de MyOpel-pincode in.
  Verwijder daarna het tijdelijke bestand. Laat de Bridge als enige deze
  registratie gebruiken omdat de synchronisatieteller verandert bij OTP-gebruik.

Home Assistant bewaart bij activering de pincode en de authenticatiegegevens
lokaal in de configuratie-entry voor automatische vernieuwing. Bescherm de
configuratiemap en back-ups. **Off / Uit** in het configuratieformulier wist de
lokale autorisatie. Dit trekt de registratie bij Stellantis niet in.

De schakelaar bedient de klimaatregeling direct. De stand volgt de laatst
opgehaalde voertuigstatus en kan achterlopen. De Bridge vraagt na een opdracht
de status opnieuw op. Bij de Opel stuurt de Bridge de actuele weekprogramma’s
mee en weigert hij de opdracht als de programmalijst ontbreekt of niet kan
worden vertaald. Bij de Jeep wordt alleen de directe actie doorgegeven.
Een timeout betekent dat de uitkomst onbekend is.

## Diagnostiek

De export bevat onder `entity_ids` alle geregistreerde entiteits-ID’s van deze
configuratie, inclusief uitgeschakelde entiteiten. Elk veld onder `normalized`
bevat ook de bijbehorende `entity_id`, of `null` als die ontbreekt.
Controleer zelfgekozen namen op persoonsgegevens voordat je een export deelt.

## Accusensoren

Capaciteit en restenergie worden vanaf 0.2.9 weergegeven in kWh. Het attribuut
`raw_wh` bevat de bronwaarde in Wh. Voor MyOpel staat de lokale correctie
van capaciteit en restenergie standaard aan, ook bij bestaande installaties.
De schakelaar `high_voltage_battery_correction` wisselt direct tussen factor
1,343 en 1. De keuze blijft per voertuig bewaard. Jeep gebruikt altijd factor 1.

Versie 0.2.8 migreert de technische ID’s naar `high_voltage_battery_*` en
`12v_battery_*`. De oude `service_battery_voltage` wordt `12v_battery_level` (%)
en `service_battery_residual` wordt `12v_battery_voltage` (V).
Beide gezondheidswaarden van de hoogspanningsaccu zijn percentages.

## Entiteits-ID’s

Versie 0.2.7 gebruikt Engelse veldnamen voor alle entiteits-ID’s. De zichtbare
namen volgen de taal van Home Assistant. Bij het laden worden bestaande
registraties per voertuig hernoemd. Verwijzingen naar oude ID’s in eigen
YAML of automatiseringen kunnen aanpassing vereisen.

## Voertuiggegevens en afbeelding

Bestaande Jeep-gebruikers kiezen bij de configuratie van Stellantis Bridge één keer
**Opnieuw configureren** en melden zich aan met hetzelfde Jeep-account. De integratie
gebruikt de inloggegevens ook voor Jeep SPACE en bewaart alleen de SSDP-sessie en
de geselecteerde voertuiggegevens. SPACE wordt alleen tijdens het aanmelden bevraagd.
MyOpel haalt bij het laden de afbeelding, servicerechten en laatste koppeling op
met de bestaande PSA-sessie. De voertuigafbeelding wordt op aanvraag opgehaald.

De diagnostische sensoren tonen de beschikbare aandrijving, koppeling, aansluiting
en het platform. De aantallen functies (Jeep) en diensten (Opel) hebben een attribuut
`codes`. Dit zijn verschillende soorten codes. Ontbrekende catalogusgegevens blokkeren
de telemetrie niet. Bij een storing kunnen eerder opgehaalde gegevens zichtbaar blijven.


Home Assistant-integratie voor **Jeep 2.0 (SSDP EU)** en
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
   De integratie bewaart bij aanmelding de SSDP-sessie zonder accountwachtwoord.
3. Voeg Stellantis Bridge opnieuw toe voor **MyOpel**. De PSA-library selecteert het Nederlandse
   MyOpel-profiel automatisch. Plak een nieuwe, eenmalige OAuth-code voor
   MyOpel Nederland. Hiervoor kun je de [Stellantis OAuth Helper](https://stelloauth.tollet.me/)
   gebruiken. Dit is een externe dienst. De integratie roept die dienst zelf niet aan.
   De code wordt rechtstreeks bij de MyOpel-tokenserver ingewisseld.
   Als alternatief kun je de aanmeldlink van MyOpel in het formulier gebruiken
   en de volledige terugkeer-URL van diezelfde sessie plakken. Bij een volledige
   URL controleert de library ook de redirect en de OAuth-state.
   Kies daarna het voertuig en het interval.

Home Assistant bewaart de persoonlijke sessietokens in de configuratie-entry.
De gedeelde MyOpel-appgegevens zitten in de meegeleverde PSA-library.
Bij het laden van oude MyOpel-configuraties verwijdert de integratie de twee
oude invoervelden uit de actieve entry en behoudt ze de sessie en voertuigkeuze.
Bescherm de configuratiemap en back-ups. De tracker kan locatiegeschiedenis opbouwen.
De API-clients vernieuwen tokens. Bij een verlopen of geweigerde sessie is opnieuw
aanmelden via Home Assistant nodig. Standaard wordt de Jeep elke 300 seconden en
de Opel elke 60 seconden uitgelezen. Polling leest de laatste cloudstatus en wekt de auto niet.

## Genormaliseerde waarden

De laadstatus gebruikt `InProgress`, `Finished` en `Delayed` voor respectievelijk
`Charging`, `Completed` en `Deferred`. Contact gebruikt `Stop` voor `Off`.
Aandrijving gebruikt `Electric` voor `BEV`. Bij omzetting blijft de bronwaarde
in `raw_value` staan. De vergrendelingsstatus toont de achterportieren eerst.
Het attribuut `states` bewaart de oorspronkelijke volgorde.

Een ingevuld enkelvoudig schema telt als één programma. Ook uitgeschakelde
programma’s tellen mee. Een lege lijst betekent nul programma’s en geen actief
programma. Bij ontbrekende schemagegevens blijft de status onbekend.
Een starttijd op zichzelf bewijst geen actief programma.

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
- Rittenhistorie is niet opgenomen.

## Dankwoord

Dank aan [@blind-oracle](https://github.com/blind-oracle) voor het ontwikkelen en onderhouden van py-stellantis-ssdp en hass-uconnect, en aan [@andreadegiovine](https://github.com/andreadegiovine) voor homeassistant-stellantis-vehicles.

Ook dank aan iedereen die aan deze drie projecten bijdraagt. Jullie werk heeft de ontwikkeling van Stellantis Bridge mogelijk gemaakt.

## Broncode en tests

Home Assistant installeert `py-stellantis-ssdp==0.3.5` als externe dependency.
De map `custom_components/stellantis_bridge/stellantis_psa/` bevat de broncode
van py-stellantis-psa 0.1.1 (commit `d96f4197b7558c934d85b68fabfa7003536bfe19`).
De Marketplace installeert die map direct mee. De integratie hoeft geen andere
GitHub-repository te lezen. Werk bij een wijziging van de PSA-client de kopie
en de commitreferentie samen bij.

Tests met Python 3.14 in een virtuele omgeving vanuit deze repository:

```sh
python -m pip install py-stellantis-ssdp==0.3.5 py-uconnect==1.0.6 paho-mqtt==2.1.0 homeassistant==2026.12.3 aiogithubapi==26.0.0 pytest pytest-asyncio
python -m pytest -q
```

De tests draaien in HA Core met gesimuleerde Stellantis-antwoorden, zonder
live aanmelding of toegang tot een echt voertuig.

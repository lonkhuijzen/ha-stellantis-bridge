# Stellantis Bridge

[English](README.md) | [Nederlands](README.nl.md)

Home Assistant-integratie voor **Jeep 2.0 (SSDP EU)** en **MyOpel (PSA Nederland)**, met één genormaliseerd voertuigdatamodel en een geïntegreerde Lovelace-voertuigkaart. Meerdere voertuigen en beide accounts kunnen tegelijkertijd worden gebruikt.

Dit project is ontstaan vanuit mijn persoonlijke behoefte om mijn twee auto's, een Jeep Compass en een Opel Corsa Electric, op een uniforme manier weer te geven in Home Assistant op basis van één voertuigdatamodel, ondanks de verschillende onderliggende API's.

## Functionaliteit

| Functie | Jeep (SSDP) | Opel (PSA) |
|---|---|---|
| Voertuigtelemetrie en GPS | Ja | Ja |
| Voertuigafbeelding en metadata | Ja | Ja |
| Accu, bereik en laadstatus | Ja | Ja |
| Direct en uitgesteld laden | Ja | Ja |
| Starttijd uitgesteld laden | Ja | Ja |
| Directe klimaatregeling | Ja | Ja |
| Klimaatprogramma's bekijken en wijzigen | Ja | Ja |
| Voertuig wekken | Ja | Ja |
| Centrale vergrendeling bedienen | Ja | — |
| Lichten en claxon activeren | Ja | — |
| Onderhoudsinformatie | Indien beschikbaar | Indien beschikbaar |

De beschikbare sensoren zijn afhankelijk van de telemetrie en uitrusting van het voertuig. Rittenhistorie is niet opgenomen.

## Geïntegreerde Lovelace-kaart

<img width="803" height="909" alt="image" src="https://github.com/user-attachments/assets/31ed27a3-92fd-49f5-8be0-9307ec7d7a5e" />

De **Stellantis Vehicle Card** wordt automatisch geregistreerd door de integratie. Een afzonderlijke frontendinstallatie of handmatige resourceconfiguratie is niet nodig.

Voeg de kaart toe via de dashboardeditor en selecteer het voertuig. De kaart ontdekt de bijbehorende entiteiten automatisch en toont uitsluitend beschikbare functies.

YAML-configuratie:

```yaml
type: custom:stellantis-bridge-vehicle-card
device: <Home Assistant device ID>
```

### Weergave

- Voertuignaam, aandrijving en voertuigafbeelding.
- Accupercentage en elektrisch bereik, brandstofniveau en brandstofbereik indien beschikbaar.
- Laadsnelheid tijdens actief laden.
- Actuele laad- en klimaatstatus met directe schakelaars.
- Locatie op een geïntegreerde Home Assistant-kaart.
- Kilometerstand, buiten- en accutemperatuur, resterende energie en onderhoudsinformatie indien beschikbaar.
- Klikbare sensorwaarden voor de standaard Home Assistant-entiteitsdetails.

### Bediening

De wekknop staat rechtsboven. De onderste bedieningsknoppen openen afzonderlijke panelen voor Slot, Lichten, Claxon, Laadschema en Klimaatschema, afhankelijk van de voertuigondersteuning.

- **Slot:** actuele status en een contextafhankelijke knop Vergrendelen of Ontgrendelen.

  <img width="362" height="165" alt="image" src="https://github.com/user-attachments/assets/4b6c4a69-0403-4adf-9bb9-d48f04c591eb" />


- **Lichten en Claxon:** afzonderlijke activeringsknoppen; het openen van het paneel verstuurt geen commando.

  <img width="362" height="165" alt="image" src="https://github.com/user-attachments/assets/4d275bb6-dec7-4e5c-972d-4deef1698f19" />
  <img width="362" height="165" alt="image" src="https://github.com/user-attachments/assets/18e8af02-e04c-41fe-83bd-0f58e2dc2f1f" />



- **Laadschema:** starttijd aanpassen en opslaan.

  <img width="362" height="165" alt="image" src="https://github.com/user-attachments/assets/7ccf2b9c-a696-46e1-aa6e-f5a7602e0ff9" />

- **Klimaatschema:** programma's in- en uitschakelen, tijden en weekdagen wijzigen, programma's toevoegen (maximaal vier) of bij PSA verwijderen. Wijzigingen worden pas bij Opslaan verstuurd.

  <img width="362" height="359" alt="image" src="https://github.com/user-attachments/assets/81fcfd0c-4c2c-4f87-a607-c399019be265" />

- Acties tonen een laadindicator en tijdelijke succes- of foutfeedback zonder wijziging van de knopafmetingen.

Toevoegen is bevestigd voor SSDP; verwijderen is bevestigd voor PSA. De prullenbak is uitsluitend beschikbaar bij PSA. SSDP-programma's kunnen worden gedeactiveerd.

## Backend en gegevensmodel

De PSA-implementatie is gebaseerd op de code en protocolkennis uit [homeassistant-stellantis-vehicles](https://github.com/andreadegiovine/homeassistant-stellantis-vehicles) en aangepast aan het uniforme voertuigdatamodel en de architectuur van Stellantis Bridge.

De integratie gebruikt py-stellantis-ssdp voor Jeep en een meegeleverde PSA-client voor Opel. Jeep SPACE levert aanvullende voertuigmetadata; Opel gebruikt de PSA-voertuiggegevens en servicerechten. Opel-onderhoudsinformatie wordt ook via de afzonderlijke maintenance-link opgehaald.

Beide adapters leveren hun oorspronkelijke telemetrie aan hetzelfde normalisatiemodel. De VIN bepaalt de identiteit van apparaat en entiteiten. Entiteiten worden dynamisch aangemaakt wanneer ondersteunde bronvelden beschikbaar komen. Ontbrekende waarden worden niet naar nul omgerekend.

Het gegevensmodel omvat:

- Hoogspanningsaccu: laadpercentage, capaciteit, restenergie, temperatuur en beschikbare gezondheidswaarden.
- 12V-accu: niveau en spanning indien beschikbaar.
- Elektrisch en brandstofbereik, brandstofniveau, laadstatus, laadmodus, laadkabel, laadsnelheid en laadschema.
- Klimaatstatus en programma's.
- Kilometerstand, snelheid, contactstatus, beweging, daglicht en omgevingstemperatuur.
- Portieren, ramen, achterklep, motorkap, vergrendeling en bandengegevens indien beschikbaar.
- Onderhoudsafstand en dagen tot onderhoud.
- GPS, voertuigafbeelding, platform, aandrijving, koppeling en ondersteunde functies of diensten.

Technische entiteits-ID's zijn Engelstalig; zichtbare namen volgen de taal van Home Assistant. Bronwaarden en tijdstempels blijven waar van toepassing beschikbaar als attributen. De volledige bronrespons blijft beschikbaar in diagnostiek.

Laadstatussen worden genormaliseerd naar onder andere `InProgress`, `Finished` en `Delayed`. Reguliere polling leest de laatst bekende cloudstatus en wekt de auto niet.

### Accucorrectie

Capaciteit en restenergie worden weergegeven in kWh; `raw_wh` bewaart de bronwaarde in Wh. MyOpel heeft een lokale, per voertuig opgeslagen correctieschakelaar die wisselt tussen factor 1,343 en 1. Jeep gebruikt factor 1.

## Remote bediening

Remote bediening vereist afzonderlijke autorisatie per voertuig via **Instellingen → Apparaten & diensten → Stellantis Bridge → Configureren**.

- Jeep gebruikt het SSDP Remote-kanaal met SMS-registratie en de pincode van de voertuigapp.
- Opel gebruikt MQTT via TLS naar `mwa.mpsa.com:8885`, zonder lokale MQTT-broker. Registratie kan via SMS of een bestaande compatibele `opel_otp.json`-registratie. Verwijder het tijdelijke bestand na import en gebruik de registratie niet tegelijkertijd vanuit andere clients.

### Laden

De schakelaar `switch.<vehicle>_charging` vraagt direct laden aan wanneer deze wordt ingeschakeld. Uitschakelen selecteert uitgesteld laden. Dit is geen permanente laadblokkering en bedient de laadpaal niet. De actuele laadstatus is afzonderlijk beschikbaar.

De uitgestelde starttijd staat als attribuut `delayed_charging_start` op de schakelaar en kan worden gewijzigd via:

```yaml
action: stellantis_bridge.set_delayed_charging_start
data:
  entity_id: switch.jeep_compass_charging
  start: "23:00"
```

Bij Opel wordt de laadmodus samen met de starttijd verstuurd. De cloudstatus kan achterlopen.

### Klimaatregeling

De schakelaar `switch.<vehicle>_climate_control` bedient de directe klimaatregeling. De sensor `sensor.<vehicle>_climate_control_status` toont de status.

De sensor `sensor.<vehicle>_climate_control_schedule` bevat de programma's in het attribuut `programs`. Elk programma heeft een slotnummer, actieve status, starttijd en weekdagen. De sensorwaarde geeft het aantal programma's aan.

```yaml
action: stellantis_bridge.set_climate_control_schedule
data:
  entity_id: sensor.jeep_compass_climate_control_schedule
  programs:
    - slot: 1
      enabled: true
      start: "07:15"
      days: [Mon, Tue, Thu]
    - slot: 2
      enabled: false
      start: "08:15"
      days: [Wed, Fri]
```

De service accepteert maximaal vier unieke slots. Bij PSA mag de lijst leeg zijn; bij SSDP moeten bestaande slots behouden blijven. Bij PSA worden ontbrekende slots als lege programma's gecodeerd; bij SSDP wordt de lijst rechtstreeks verstuurd. De directe klimaatinstelling blijft bij het wijzigen van programma's behouden. SSDP weigert het verwijderen van bestaande slots; PSA ondersteunt verwijdering.

### Overige acties

- `button.<vehicle>_wake_up`: SSDP Wakeup of PSA-statusverzoek, gevolgd door telemetrieverversing.
- `lock.<vehicle>_doors`: centrale vergrendeling via de standaard Home Assistant lock-acties (SSDP).
- `button.<vehicle>_lights` en `button.<vehicle>_horn`: tijdelijke activering via `button.press` (SSDP).

Remote opdrachten worden per voertuig geserialiseerd. Een timeout betekent dat de uitkomst onbekend is; een opdracht wordt niet automatisch opnieuw verstuurd.

## Installatie

Kopieer bij handmatige installatie de map `custom_components/stellantis_bridge` naar de gelijknamige map onder de Home Assistant-configuratiemap en herstart Home Assistant.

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
Bescherm de configuratiemap en back-ups. De tracker kan locatiegeschiedenis opbouwen.
De API-clients vernieuwen tokens. Bij een verlopen of geweigerde sessie is opnieuw
aanmelden via Home Assistant nodig. Standaard wordt de Jeep elke 300 seconden en
de Opel elke 60 seconden uitgelezen. Polling leest de laatste cloudstatus en wekt de auto niet.


## Diagnostiek en privacy

De diagnostiekexport bevat brontelemetrie, genormaliseerde gegevens en geregistreerde entiteits-ID's, inclusief uitgeschakelde entiteiten. Controleer voertuiggegevens, locaties en zelfgekozen namen voordat je diagnostiek deelt.

Sessietokens en remote-autorisatiegegevens worden lokaal in de configuratie-entry opgeslagen. Bescherm de configuratiemap en back-ups. Het uitschakelen van remote-autorisatie verwijdert de lokale autorisatie, maar trekt de registratie bij Stellantis niet in.

## Dankwoord

Dank aan [@blind-oracle](https://github.com/blind-oracle) voor het ontwikkelen en onderhouden van py-stellantis-ssdp en hass-uconnect, en aan [@andreadegiovine](https://github.com/andreadegiovine) voor homeassistant-stellantis-vehicles.

Ook dank aan iedereen die aan deze drie projecten bijdraagt. Jullie werk heeft de ontwikkeling van Stellantis Bridge mogelijk gemaakt.


## Broncode en tests

De SSDP-client is een externe dependency. De PSA-client is opgenomen in `custom_components/stellantis_bridge/stellantis_psa/`. De frontend staat in `custom_components/stellantis_bridge/frontend/` en wordt met de integratie geïnstalleerd.

De tests gebruiken gesimuleerde Stellantis-antwoorden, zonder live aanmelding of toegang tot een echt voertuig.


## QuickCard

Compacte voertuigkaart met automatische voertuigafbeelding, laadstatus, accupercentage en optionele externe laadpaalgegevens. Selecteer het voertuig en de laadpaalentiteiten in de visuele editor. Laadpaalwaarden worden op nul gezet wanneer de status van de aangesloten-voertuigsensor niet overeenkomt met de ingestelde laadtagnaam.

```yaml
type: custom:stellantis-bridge-quick-card
device: YOUR_DEVICE_ID
connected_vehicle: sensor.connected_vehicle
charging_tag_name: Opel
charging_power: sensor.charging_power
session_energy: sensor.session_energy
charging_current: sensor.charging_current
navigation_path: /lovelace/auto
```

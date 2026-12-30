# Stellantis Bridge

[English](README.md) | [Nederlands](README.nl.md)

Home Assistant integration for **Jeep 2.0 (SSDP EU)** and **MyOpel (PSA Netherlands)**, with a unified vehicle data model and an integrated Lovelace vehicle card. Multiple vehicles and both accounts can be used simultaneously.

This project grew out of a personal need to display my two cars, a Jeep Compass and an Opel Corsa Electric, consistently in Home Assistant using a single vehicle data model, despite their different underlying APIs.

## Features

| Feature | Jeep (SSDP) | Opel (PSA) |
|---|---|---|
| Vehicle telemetry and GPS | Yes | Yes |
| Vehicle image and metadata | Yes | Yes |
| Battery, range and charging status | Yes | Yes |
| Immediate and deferred charging | Yes | Yes |
| Deferred charging start time | Yes | Yes |
| Direct climate control | Yes | Yes |
| View and edit climate programs | Yes | Yes |
| Vehicle wake-up | Yes | Yes |
| Central locking | Yes | — |
| Activate lights and horn | Yes | — |
| Maintenance information | When available | When available |

Available sensors depend on vehicle telemetry and equipment. Trip history is not included.

## Integrated Lovelace card

<img width="803" height="909" alt="image" src="https://github.com/user-attachments/assets/31ed27a3-92fd-49f5-8be0-9307ec7d7a5e" />

The **Stellantis Vehicle Card** is automatically registered by the integration. No separate frontend installation or manual resource configuration is required.

Add the card through the dashboard editor and select the vehicle. The card automatically discovers the associated entities and displays only available features.

YAML configuration:

```yaml
type: custom:stellantis-bridge-vehicle-card
device: <Home Assistant device ID>
```

### Display

- Vehicle name, powertrain and vehicle image.
- Battery percentage and electric range, fuel level and fuel range when available.
- Charging speed while actively charging.
- Current charging and climate status with direct switches.
- Location on an integrated Home Assistant map.
- Odometer, outside and battery temperatures, remaining energy and maintenance information when available.
- Clickable sensor values opening the standard Home Assistant entity details.

### Controls

The wake-up button is in the upper-right corner. The bottom controls open separate panels for Lock, Lights, Horn, Charging schedule and Climate schedule, depending on vehicle support.

- **Lock:** current status and a context-sensitive Lock or Unlock button.

  <img width="362" height="165" alt="image" src="https://github.com/user-attachments/assets/4b6c4a69-0403-4adf-9bb9-d48f04c591eb" />

- **Lights and Horn:** separate activation buttons; opening the panel does not send a command.

  <img width="362" height="165" alt="image" src="https://github.com/user-attachments/assets/4d275bb6-dec7-4e5c-972d-4deef1698f19" />
  <img width="362" height="165" alt="image" src="https://github.com/user-attachments/assets/18e8af02-e04c-41fe-83bd-0f58e2dc2f1f" />

- **Charging schedule:** edit and save the start time.

  <img width="362" height="165" alt="image" src="https://github.com/user-attachments/assets/7ccf2b9c-a696-46e1-aa6e-f5a7602e0ff9" />

- **Climate schedule:** enable or disable programs, edit times and weekdays, add programs (up to four), or remove programs on PSA. Changes are sent only when Save is pressed.

  <img width="362" height="359" alt="image" src="https://github.com/user-attachments/assets/81fcfd0c-4c2c-4f87-a607-c399019be265" />

- Actions display a loading indicator and temporary success or failure feedback without changing button dimensions.

Adding programs has been confirmed for SSDP; deleting programs has been confirmed for PSA. The delete button is available only for PSA. SSDP programs can be disabled.

## Backend and data model

The PSA implementation is based on the code and protocol knowledge from [homeassistant-stellantis-vehicles](https://github.com/andreadegiovine/homeassistant-stellantis-vehicles) and adapted to the unified vehicle data model and architecture of Stellantis Bridge.

The integration uses py-stellantis-ssdp for Jeep and a bundled PSA client for Opel. Jeep SPACE provides additional vehicle metadata; Opel uses PSA vehicle data and service rights. Opel maintenance information is also retrieved through the separate maintenance link.

Both adapters provide their original telemetry to the same normalization model. The VIN determines device and entity identity. Entities are created dynamically when supported source fields become available. Missing values are not converted to zero.

The data model includes:

- High-voltage battery: state of charge, capacity, remaining energy, temperature and available health metrics.
- 12V battery: level and voltage when available.
- Electric and fuel range, fuel level, charging status, charging mode, charging cable, charging speed and charging schedule.
- Climate status and programs.
- Odometer, speed, ignition status, movement, daylight and ambient temperature.
- Doors, windows, tailgate, bonnet, locking and tire data when available.
- Distance and days until maintenance.
- GPS, vehicle image, platform, powertrain, association and supported features or services.

Technical entity IDs are in English; display names follow the Home Assistant language. Source values and timestamps remain available as attributes where applicable. The complete source response remains available in diagnostics.

Charging statuses are normalized to values including `InProgress`, `Finished` and `Delayed`. Regular polling reads the last known cloud status and does not wake the vehicle.

### Battery correction

Capacity and remaining energy are displayed in kWh; `raw_wh` preserves the source value in Wh. MyOpel has a local, per-vehicle correction switch that toggles between a factor of 1.343 and 1. Jeep uses a factor of 1.

## Remote controls

Remote controls require separate authorization for each vehicle through **Settings → Devices & services → Stellantis Bridge → Configure**.

- Jeep uses the SSDP Remote channel with SMS registration and the vehicle app PIN.
- Opel uses MQTT over TLS to `mwa.mpsa.com:8885`, without a local MQTT broker. Registration is possible through SMS or an existing compatible `opel_otp.json` registration. Remove the temporary file after importing it and do not use the registration simultaneously from other clients.

### Charging

The `switch.<vehicle>_charging` switch requests immediate charging when turned on. Turning it off selects deferred charging. This is not a permanent charging lockout and does not control the charging station. The current charging status is available separately.

The deferred start time is available as the `delayed_charging_start` attribute on the switch and can be changed through:

```yaml
action: stellantis_bridge.set_delayed_charging_start
data:
  entity_id: switch.jeep_compass_charging
  start: "23:00"
```

For Opel, the charging mode is sent together with the start time. Cloud status may lag behind.

### Climate control

The `switch.<vehicle>_climate_control` switch controls direct climate operation. The `sensor.<vehicle>_climate_control_status` sensor displays the status.

The `sensor.<vehicle>_climate_control_schedule` sensor contains the programs in its `programs` attribute. Each program has a slot number, enabled status, start time and weekdays. The sensor value indicates the number of programs.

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

The service accepts up to four unique slots. For PSA, the list may be empty; for SSDP, existing slots must be retained. PSA encodes omitted slots as empty programs; SSDP sends the list directly. The direct climate setting is preserved when editing programs. SSDP rejects deletion of existing slots; PSA supports deletion.

### Other actions

- `button.<vehicle>_wake_up`: SSDP Wakeup or PSA status request, followed by a telemetry refresh.
- `lock.<vehicle>_doors`: central locking through standard Home Assistant lock actions (SSDP).
- `button.<vehicle>_lights` and `button.<vehicle>_horn`: temporary activation through `button.press` (SSDP).

Remote commands are serialized per vehicle. A timeout means the outcome is unknown; commands are not automatically retried.

## Installation

For manual installation, copy the `custom_components/stellantis_bridge` directory to the corresponding directory under the Home Assistant configuration directory and restart Home Assistant.

## Home Assistant Marketplace

For Home Assistant 2026.12.3 or later. The Marketplace can only retrieve public GitHub repositories. Adding by link will not work while this repository is private. Inclusion in the central catalog is a separate step.

Once the repository is public:

1. Open **Settings → Marketplace → Add via link** and connect GitHub if required.
2. Enter `lonkhuijzen/ha-stellantis-bridge` and select **Add**. Choose **Integration** as the type if prompted.
3. Open **Stellantis Bridge**, install the integration and follow the restart prompt.

## Configuration

1. Open **Settings → Devices & services → Add integration → Stellantis Bridge**.
2. Select **Jeep 2.0**. Enter your email address and password. Select the Jeep and polling interval.
   The integration stores the SSDP session without the account password.
3. Add Stellantis Bridge again for **MyOpel**. The PSA library automatically selects the Dutch MyOpel profile. Paste a new, single-use OAuth code for MyOpel Netherlands. You can use the [Stellantis OAuth Helper](https://stelloauth.tollet.me/) for this. This is an external service. The integration does not call that service itself.
   The code is exchanged directly with the MyOpel token server.
   Alternatively, use the MyOpel login link in the form and paste the full callback URL from the same session. When a full URL is supplied, the library also validates the redirect and OAuth state.
   Then select the vehicle and polling interval.

Home Assistant stores personal session tokens in the configuration entry.
Shared MyOpel app credentials are included in the bundled PSA library.
Protect the configuration directory and backups. The tracker may accumulate location history.
The API clients refresh tokens. If a session expires or is rejected, signing in again through Home Assistant is required. By default, the Jeep is polled every 300 seconds and the Opel every 60 seconds. Polling reads the latest cloud status and does not wake the vehicle.

## Diagnostics and privacy

The diagnostics export includes source telemetry, normalized data and registered entity IDs, including disabled entities. Check vehicle data, locations and custom names before sharing diagnostics.

Session tokens and remote authorization data are stored locally in the configuration entry. Protect the configuration directory and backups. Disabling remote authorization removes the local authorization but does not revoke registration with Stellantis.

## Acknowledgements

Thanks to [@blind-oracle](https://github.com/blind-oracle) for developing and maintaining py-stellantis-ssdp and hass-uconnect, and to [@andreadegiovine](https://github.com/andreadegiovine) for homeassistant-stellantis-vehicles.

Thanks also to everyone contributing to these three projects. Your work has made the development of Stellantis Bridge possible.

## Source code and tests

The SSDP client is an external dependency. The PSA client is included in `custom_components/stellantis_bridge/stellantis_psa/`. The frontend is located in `custom_components/stellantis_bridge/frontend/` and is installed with the integration.

The tests use simulated Stellantis responses, without live authentication or access to a real vehicle.


## Quick Card

Compact vehicle card with automatic vehicle image, charging status, state of charge and optional external charger metrics. Select the vehicle and charger entities in the visual editor. Charger metrics are set to zero when the connected vehicle sensor state does not match the configured charging tag name.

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

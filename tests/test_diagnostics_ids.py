"""Registry IDs in the export and charging settings for both vehicle APIs."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from custom_components.stellantis_bridge import diagnostics, DOMAIN
from custom_components.stellantis_bridge.model import Field, Snapshot, normalize


@pytest.mark.parametrize("backend", ["ssdp", "psa"])
@pytest.mark.parametrize("speed", [0, 27])
def test_configured_charging_speed(backend, speed):
    charging = {"settings": {"chargingSpeed": speed}, "chargingSpeed": 12}
    car = {"energies": [{"type": "Electric", "extension": {"electric": {"charging": charging}}}]}
    fields = normalize(backend, {"vehicle": car} if backend == "ssdp" else car).fields
    configured = fields["charging_settings_speed"]
    assert (configured.value, configured.unit, configured.device_class) == (speed, "km/h", "speed")
    assert fields["charging_speed"].value == 12


@pytest.mark.asyncio
async def test_registered_ids_and_redaction():
    car = SimpleNamespace(vin="testvin", brand="Opel", family="", vehicle_type="Electric")
    snapshot = Snapshot({"vin": car.vin}, {
        "location": Field("Location", (52, 5), {}, platform="device_tracker"),
        "speed": Field("Speed", 0, {}),
        "missing": Field("Missing", 1, {}),
    })
    entry = SimpleNamespace(entry_id="entry", runtime_data=SimpleNamespace(
        car=car, backend="psa", data=snapshot
    ))
    def registered(entity_id, key):
        return SimpleNamespace(entity_id=entity_id, domain=entity_id.split(".")[0],
                               platform=DOMAIN, unique_id=f"testvin_{key}")

    items = [registered("sensor.custom_name", "speed"),
             registered("device_tracker.car", "location"),
             registered("image.car", "vehicle_image"),
             registered("switch.correction", "high_voltage_battery_correction")]
    with patch.object(diagnostics.er, "async_get") as registry, patch.object(
        diagnostics.er, "async_entries_for_config_entry", return_value=items
    ) as entries:
        result = await diagnostics.async_get_device_diagnostics(None, entry, None)
        entries.assert_called_once_with(registry.return_value, entry.entry_id)
    assert result["entity_ids"] == sorted(item.entity_id for item in items)
    fields = result["normalized"]
    assert fields["speed"]["entity_id"] == "sensor.custom_name"
    assert fields["missing"]["entity_id"] is None
    assert fields["location"]["entity_id"] == "device_tracker.car"
    assert fields["location"]["value"] == "**REDACTED**"
    assert car.vin not in str(result)

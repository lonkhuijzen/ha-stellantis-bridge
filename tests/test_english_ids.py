"""Exercise Home Assistant's registry with localized object IDs."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, device_registry as dr, area_registry as ar
from custom_components.stellantis_bridge import _migrate_english_ids, DOMAIN
from custom_components.stellantis_bridge.entity import CarEntity
from custom_components.stellantis_bridge.image import VehicleImage


@pytest.mark.asyncio
@pytest.mark.parametrize("old_capacity", ["battery_health_capacity", "high_voltage_battery_health_capacity"])
async def test_english_ids(tmp_path, old_capacity):
    hass = HomeAssistant(str(tmp_path))
    hass.config_entries = MagicMock()
    hass.config_entries.async_wait_initialized = AsyncMock()
    dr.async_setup(hass)
    for module in (ar, dr, er):
        await module.async_load(hass, load_empty=True)
    registry = er.async_get(hass)
    entry = SimpleNamespace(entry_id="entry", domain=DOMAIN, pref_disable_new_entities=False, disabled_by=None)
    hass.config_entries.async_get_entry.return_value = entry
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, "car")}, name="Jeep Compass")
    renamed = {'service_battery_voltage': '12v_battery_level', 'service_battery_residual': '12v_battery_voltage', 'battery_state_of_charge': 'high_voltage_battery_state_of_charge', 'battery_capacity': 'high_voltage_battery_capacity', 'battery_residual_energy': 'high_voltage_battery_residual_energy', old_capacity: 'high_voltage_battery_capacity_retention', 'battery_health_resistance': 'high_voltage_battery_health_resistance', 'battery_temperature': 'high_voltage_battery_temperature'}
    renamed["charging_schedule_start"] = "charging_delayed_time"
    renamed.update({
        "door_hood_door_status": "hood_status",
        "door_driver_status": "driver_door_status",
        "door_passenger_status": "passenger_door_status",
        "door_rear_left_status": "rear_left_door_status",
        "door_rear_right_status": "rear_right_door_status",
        "window_rear_window_status": "rear_window_status",
        "door_rear_window_status": "tailgate_status",
        "air_conditioning": "climate_control",
    })
    cases = [('switch' if old == 'air_conditioning' else 'sensor', old, old) for old in renamed] + [
        ("sensor", "odometer", "kilometerstand"),
        ("binary_sensor", "charging_cable", "laadkabel"),
        ("device_tracker", "location", "locatie"),
        ("image", "vehicle_image", "voertuig"),
    ]
    for domain, key, dutch in cases:
        registry.async_get_or_create(domain, DOMAIN, "car_" + key,
            device_id=device.id, object_id_base=dutch, config_entry=entry, has_entity_name=True)
    for _ in range(2):
        _migrate_english_ids(hass, entry, "car", compass=True)
        for domain, key, dutch in cases:
            if key in renamed:
                assert registry.async_get_entity_id(domain, DOMAIN, "car_" + key) is None
                key = renamed[key]
            base = (VehicleImage.suggested_object_id.fget(None) if domain == "image"
                    else CarEntity.suggested_object_id.fget(SimpleNamespace(key=key)))
            assert registry.async_get_entity_id(domain, DOMAIN, "car_" + key) == f"{domain}.jeep_compass_{base}"
            assert registry.async_get(f"{domain}.jeep_compass_{dutch}") is None


def test_climate_control_identifier():
    from custom_components.stellantis_bridge.switch import AirConditioning

    coordinator = MagicMock()
    coordinator.car.vin = "car"
    switch = AirConditioning(coordinator)
    assert switch.unique_id == "car_climate_control"
    assert switch.suggested_object_id == switch.translation_key == "climate_control"

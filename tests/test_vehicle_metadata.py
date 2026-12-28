"""VIN isolation, catalogue fallback and retained vehicle identity."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.stellantis_bridge import VehicleCoordinator
from custom_components.stellantis_bridge.metadata import (
    MEDIA, OPEL, jeep_metadata, jeep_profile, opel_profile, picture,
)


def test_opel():
    url = f"https://{OPEL}/V3DImage.ashx?view=001"
    vehicles = [{"vin": "car", "pictures": [url], "motorization": "Electric"}]
    rights = {"vin": "car", "services": {"unit": [{"code": "NAO01"}]}}
    links = [
        {"vehicle": "other", "car_association_status": "Wrong", "modify_timestamp": "2027"},
        {"vehicle": "car", "car_association_status": "Validated", "modify_timestamp": "2026",
         "notification_url": "private", "validated_checks": ["car_keys"]},
        {"vehicle": "car", "car_association_status": "Old", "modify_timestamp": "2024"},
    ]
    assert opel_profile(vehicles, rights, links, "car") == {
        "visual": url, "motorization": "Electric", "association_method": "car_keys",
        "association_status": "Validated", "supported_services": ["NAO01"],
    }
    assert opel_profile(vehicles, rights, links, "missing") == {}
    assert picture(f"https://{OPEL}.example.org/image", OPEL) is None


def test_jeep():
    url = f"https://{MEDIA}/car.png"
    detail = {
        "vehicleInfo": {"vin": "car", "visual": url, "shortLabel": "Compass"},
        "featureCodes": [
            {"code": "CHARGE_STATUS", "status": "enable", "config": {"engine": "PHEV"}},
            {"code": "OTHER", "status": "disable"},
        ],
    }
    meta = jeep_profile(detail, {}, "car")
    assert jeep_profile(detail, {}, "other") == {}
    assert meta["visual"] == url
    snapshot = SimpleNamespace(fields={})
    coordinator = SimpleNamespace(backend="ssdp", metadata=meta, car=SimpleNamespace(vehicle_type="Hybrid"))
    VehicleCoordinator.add_metadata(coordinator, snapshot)
    assert snapshot.fields["motorization"].value == "PHEV"
    assert snapshot.fields["supported_features"].attributes == {"codes": ["CHARGE_STATUS"]}
    assert "visual" not in snapshot.fields


@pytest.mark.asyncio
async def test_space_unavailable():
    with patch("custom_components.stellantis_bridge.metadata._space",
               AsyncMock(side_effect=TimeoutError)):
        assert await jeep_metadata(None, "name", "password", ["car"]) == {}


@pytest.mark.parametrize("old, suffix", [
    ("charging_rate", "laadtempo"), ("charging_rate", "charging_rate"),
    ("charging_speed", "laadsnelheid"), ("charging_speed", "laadtempo"),
    ("charging_speed", "charging_speed"), ("charging_speed", "charging_speed_2"),
])
def test_charging_rate_migration(old, suffix):
    from custom_components.stellantis_bridge import _remove_legacy_entities, er

    entity = SimpleNamespace(platform="stellantis_bridge", unique_id="car_" + old,
                             entity_id="sensor.corsa_" + suffix)
    entry = SimpleNamespace(entry_id="entry")
    hass = SimpleNamespace(states=SimpleNamespace(async_available=lambda _: True))
    with patch.object(er, "async_get") as get, patch.object(
        er, "async_entries_for_config_entry", return_value=[entity]
    ):
        registry = get.return_value
        registry.async_get_entity_id.return_value = None
        registry.async_get.return_value = None
        _remove_legacy_entities(hass, entry, "car")
        if suffix == "charging_speed":
            registry.async_update_entity.assert_not_called()
        else:
            extra = {"new_unique_id": "car_charging_speed"} if old == "charging_rate" else {}
            registry.async_update_entity.assert_called_once_with(
                entity.entity_id, new_entity_id="sensor.corsa_charging_speed", **extra
            )
        registry.async_remove.assert_not_called()


def test_remove_duplicate_rate():
    from custom_components.stellantis_bridge import _remove_legacy_entities, er

    old = SimpleNamespace(platform="stellantis_bridge", unique_id="car_charging_rate",
                          entity_id="sensor.corsa_laadtempo")
    entry = SimpleNamespace(entry_id="entry")
    with patch.object(er, "async_get") as get, patch.object(
        er, "async_entries_for_config_entry", return_value=[old]
    ):
        registry = get.return_value
        registry.async_get_entity_id.return_value = "sensor.corsa_charging_speed"
        registry.async_get.return_value.config_entry_id = entry.entry_id
        _remove_legacy_entities(None, entry, "car")
        registry.async_remove.assert_called_once_with(old.entity_id)
        registry.async_update_entity.assert_not_called()


@pytest.mark.parametrize("backend, metadata, expected", [
    ("psa", {}, "PSA"),
    ("ssdp", {"platform": "SSDP"}, "SSDP"),
])
def test_platform(backend, metadata, expected):
    snapshot = SimpleNamespace(fields={})
    coordinator = SimpleNamespace(backend=backend, metadata=metadata,
                                  car=SimpleNamespace(vehicle_type=None))
    VehicleCoordinator.add_metadata(coordinator, snapshot)
    assert snapshot.fields["platform"].value == expected

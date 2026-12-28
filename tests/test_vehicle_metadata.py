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
    coordinator = SimpleNamespace(metadata=meta, car=SimpleNamespace(vehicle_type="Hybrid"))
    VehicleCoordinator.add_metadata(coordinator, snapshot)
    assert snapshot.fields["motorization"].value == "PHEV"
    assert snapshot.fields["supported_features"].attributes == {"codes": ["CHARGE_STATUS"]}
    assert "visual" not in snapshot.fields


@pytest.mark.asyncio
async def test_space_unavailable():
    with patch("custom_components.stellantis_bridge.metadata._space",
               AsyncMock(side_effect=TimeoutError)):
        assert await jeep_metadata(None, "name", "password", ["car"]) == {}


def test_charging_rate_migration():
    from custom_components.stellantis_bridge import _remove_legacy_entities, er

    entity = SimpleNamespace(platform="stellantis_bridge", unique_id="car_charging_rate",
                             entity_id="sensor.corsa_laadtempo")
    entry = SimpleNamespace(entry_id="entry")
    with patch.object(er, "async_get") as get, patch.object(
        er, "async_entries_for_config_entry", return_value=[entity]
    ):
        registry = get.return_value
        registry.async_get_entity_id.return_value = None
        _remove_legacy_entities(None, entry, "car")
        registry.async_update_entity.assert_called_once_with(
            entity.entity_id, new_unique_id="car_charging_speed"
        )
        registry.async_remove.assert_not_called()

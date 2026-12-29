"""Check rendered state labels without changing API state values."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.helpers import translation
from custom_components.stellantis_bridge.entity import TRANSLATED_KEYS

ROOT = Path(__file__).parents[1] / "custom_components" / "stellantis_bridge"


def test_status_translations():
    en = json.loads((ROOT / "translations/en.json").read_text())
    nl = json.loads((ROOT / "translations/nl.json").read_text())
    assert en["entity"]["sensor"] == json.loads((ROOT / "strings.json").read_text())["entity"]["sensor"]
    for key, sensor in en["entity"]["sensor"].items():
        if "state" in sensor:
            assert key in TRANSLATED_KEYS
            assert sensor["state"].keys() == nl["entity"]["sensor"][key]["state"].keys()
    cache = translation.recursive_flatten("component.stellantis_bridge.", nl)
    hass = SimpleNamespace(config=SimpleNamespace(language="nl"))
    with patch.object(translation, "async_get_cached_translations", return_value=cache):
        for key, state, expected in (
            ("door_driver_status", "Closed", "Gesloten"),
            ("window_rear_window_status", "Closed", "Gesloten"),
            ("door_lock_status", "RearDoorsLocked, Locked", "Achterportieren en auto vergrendeld"),
            ("charging_status", "InProgress", "Bezig met laden"),
            ("charging_status", "Disconnected", "Niet aangesloten"),
            ("association_status", "Validated", "Gevalideerd"),
            ("charging_status", "FutureState", "FutureState"),
        ):
            assert translation.async_translate_state(
                hass, state, "sensor", "stellantis_bridge", key, None
            ) == expected


def test_compass_tailgate_label_only():
    from unittest.mock import MagicMock
    from custom_components.stellantis_bridge.entity import CarEntity
    from custom_components.stellantis_bridge.model import Field

    co = MagicMock()
    co.metadata = {}
    co.car = SimpleNamespace(vin="test", brand="Jeep", label="Jeep", family="J4U")
    co.backend = "ssdp"
    field = Field("Opening", "Closed", {})
    key = "door_rear_window_status"
    door = CarEntity(co, key, field)
    window = CarEntity(co, "window_rear_window_status", field)
    nl = json.loads((ROOT / "translations/nl.json").read_text())["entity"]["sensor"]
    assert nl[door.translation_key]["name"] == "Status achterklep"
    assert nl[window.translation_key]["name"] == "Status achterruit"
    assert door.unique_id == "test_" + key and door.suggested_object_id == key
    assert window.unique_id == "test_window_rear_window_status"
    co.backend = "psa"
    assert CarEntity(co, key, field).translation_key == key
    co.backend = "ssdp"
    co.car.family = "Other"
    assert CarEntity(co, key, field).translation_key == key
    co.metadata = {"model": "Compass"}
    assert CarEntity(co, key, field).translation_key == "jeep_tailgate_status"

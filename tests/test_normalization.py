from types import SimpleNamespace

import pytest

from custom_components.stellantis_bridge import VehicleCoordinator
from custom_components.stellantis_bridge.model import normalize


def snapshot(backend, charging, ignition="Off", locks=None):
    car = {"energy": [{"type": "Electric", "charging": charging}],
           "ignition": {"type": ignition}, "doorsState": {"lockedState": locks}}
    return normalize(backend, {"vehicle": car} if backend == "ssdp" else car)


@pytest.mark.parametrize("backend", ["psa", "ssdp"])
@pytest.mark.parametrize("source,expected", [
    ("Charging", "InProgress"), ("Completed", "Finished"), ("Deferred", "Delayed"),
    ("InProgress", "InProgress"), ("Finished", "Finished"), ("Delayed", "Delayed"),
    ("FutureStatus", "FutureStatus"),
])
def test_state_aliases(backend, source, expected):
    charging = {"status": source}
    fields = snapshot(backend, charging).fields
    assert fields["charging_status"].value == expected
    assert charging["status"] == source
    if source != expected:
        assert fields["charging_status"].attributes["raw_value"] == source
    assert fields["ignition"].value == "Stop"
    assert fields["ignition"].attributes["raw_value"] == "Off"


@pytest.mark.parametrize("vehicle_type,expected", [
    ("BEV","Electric"), ("Electric","Electric"), ("PHEV","PHEV"), ("Hybrid","Hybrid")
])
def test_drive_alias(vehicle_type, expected):
    co = SimpleNamespace(backend="psa", metadata={}, car=SimpleNamespace(vehicle_type=vehicle_type))
    snap = snapshot("psa", {})
    VehicleCoordinator.add_metadata(co, snap)
    assert snap.fields["motorization"].value == expected


def test_lock_order():
    for locks in [["Locked", "RearDoorsLocked"], ["RearDoorsLocked", "Locked"]]:
        field = snapshot("ssdp", {}, locks=locks).fields["door_lock_status"]
        assert field.value == "RearDoorsLocked, Locked"
        assert field.attributes["states"] == locks


@pytest.mark.parametrize("schedule,count,enabled", [
    ({"unitary":{"enabled":True,"start":"PT0S"}}, 1, True),
    ({"unitary":{"enabled":False}}, 1, False),
    ([], 0, False),
    ([{"enabled":False},{"enabled":True}], 2, True),
    ([{"enabled":False},{"start":"PT7H"}], 2, None),
    (None, None, None),
])
def test_programs(schedule, count, enabled):
    fields = snapshot("psa", {"schedule":schedule, "nextDelayedTime":"PT0S"}).fields
    for key, expected in (("charging_schedule_count",count), ("charging_schedule_enabled",enabled)):
        if expected is None:
            assert key not in fields
        else:
            assert fields[key].value == expected
    assert fields["charging_delayed_time"].value == "00:00"

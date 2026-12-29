"""Anonymized examples of the two source shapes."""

import pytest

from custom_components.stellantis_bridge.model import normalize


def test_ssdp():
    timestamp = "2026-01-02T03:04:05.001Z"
    electric = {
        "battery": {
            "load": {"residual": 13160},
            "health": {"capacity": 97, "resistance": 100},
            "temperature": {"average": 23},
        },
        "charging": {
            "plugged": True,
            "status": "InProgress",
            "remainingTime": "PT2H10M",
            "chargingSpeed": 12,
            "chargingMode": "No",
            "schedule": {"unitary": {"start": "PT0S", "enabled": True}},
            "settings": {
                "chargeLimit": "High",
                "chargingSpeed": 12,
                "chargingMode": "No",
            },
        },
    }
    raw = {
        "updatedAt": timestamp,
        "createdAt": timestamp,
        "vehicle": {
            "energies": [
                {"type": "Fuel", "level": 100, "autonomy": 849},
                {
                    "type": "Electric",
                    "level": 67,
                    "autonomy": 48,
                    "extension": {"electric": electric},
                },
            ],
            "battery": {"voltage": 99, "residual": 15.2},
            "doorsState": {
                "opening": [{"identifier": "RearWindow", "state": "Closed"}],
                "lockedState": ["RearDoorsLocked", "Locked"],
            },
            "windowsState": {
                "opening": [{"identifier": "RearWindow", "state": "Closed"}]
            },
            "powerTrain": {"gmpStatus": "NotRunning"},
            "wipingBlades": {"active": False},
            "maintenance": {
                "daysBeforeMaintenance": 313,
                "mileageBeforeMaintenance": 20740,
            },
            "tyreState": {"states": [{"id": "FrontLeft", "status": "Normal"}]},
            "preconditioning": {
                "airConditioning": {
                    "programs": [
                        {
                            "slot": 1,
                            "start": "PT7H15M",
                            "enabled": False,
                            "occurrence": {"day": ["Mon"]},
                        }
                    ]
                }
            },
            "location": {
                "geometry": {"coordinates": [5, 52]},
                "properties": {"fixStatus": "3D"},
            },
        },
        "environment": {"luminosity": {"day": False}},
        "privacy": {"state": "None"},
    }
    snap = normalize("ssdp", raw)
    assert snap.raw is raw
    f = snap.fields
    assert f["preconditioning_program_1_start"].value == "07:15"
    assert "charging_schedule_start" not in f
    assert f["charging_delayed_time"].value == "00:00"
    assert f["charging_remaining_time"].value == 130
    assert f["charging_remaining_time"].unit == "min"
    assert f["charging_remaining_time"].device_class == "duration"
    assert f["high_voltage_battery_state_of_charge"].value == 67 and f["fuel_range"].value == 849
    assert f["charging_speed"].unit == "km/h"
    assert f["charging_speed"].value == 12 and "charging_rate" not in f
    assert f["high_voltage_battery_capacity_retention"].value == 97 and "high_voltage_battery_capacity" not in f
    assert f["high_voltage_battery_temperature"].value == 23 and f["high_voltage_battery_residual_energy"].value == 13.16
    assert f["high_voltage_battery_residual_energy"].attributes["raw_wh"] == 13160
    assert f["high_voltage_battery_residual_energy"].unit == "kWh"
    assert f["12v_battery_voltage"].value == 15.2 and f["12v_battery_voltage"].unit == "V"
    assert f["12v_battery_level"].value == 99 and f["12v_battery_level"].unit == "%"
    assert f["high_voltage_battery_capacity_retention"].unit == "%"
    assert f["high_voltage_battery_health_resistance"].unit == "%"
    assert f["rear_window_status"].value == f["door_rear_window_status"].value == "Closed"
    assert f["door_lock_status"].attributes["states"] == ["RearDoorsLocked", "Locked"]
    assert f["daylight"].value is False and f["privacy_mode"].value == "None"
    assert f["preconditioning_program_1_enabled"].attributes["days"] == ["Mon"]
    assert f["charging_schedule_enabled"].value is True and f["charge_limit"].value == "High"
    assert f["location"].value == (52, 5) and f["tire_front_left_status"].value == "Normal"
    assert f["telemetry_updated"].value.microsecond == 1000
    assert "createdAt" not in f["location"].attributes


def test_psa():
    legacy = {
        "type": "Electric",
        "level": 78,
        "battery": {"load": {"capacity": 36672, "residual": 24736}},
    }
    climate = {
        "airConditioning": {
            "status": "Disabled",
            "programs": [
                {
                    "slot": 1,
                    "start": "PT8H15M",
                    "enabled": True,
                    "recurrence": "Daily",
                    "occurence": {"day": ["Mon"]},
                }
            ],
        }
    }
    raw = {
        "lastPosition": {
            "geometry": {"coordinates": [5, 52, 0]},
            "properties": {"heading": 126, "signalQuality": 9},
        },
        "kinetic": {"createdAt": "2026-06-01T06:35:14Z", "speed": 0, "moving": False},
        "updatedAt": "2026-12-28T15:49:56Z",
        "energy": [legacy],
        "energies": [
            {
                "type": "Electric",
                "level": 78,
                "autonomy": 244,
                "extension": {
                    "electric": {
                        "battery": legacy["battery"],
                        "charging": {"chargingRate": 0, "schedule": [], "nextDelayedTime": "PT0S"},
                    }
                },
            }
        ],
        "preconditioning": climate,
        "preconditionning": climate,
        "alarm": {"status": {"activation": "Active"}},
        "environment": {"air": {"temp": 9}},
        "unknown": {"value": 3},
    }
    snap = normalize("psa", raw)
    f = snap.fields
    assert snap.raw["unknown"]["value"] == 3
    assert (
        f["high_voltage_battery_state_of_charge"].value == 78
        and f["high_voltage_battery_capacity"].value == 49.250496
        and f["high_voltage_battery_residual_energy"].value == 33.220448
    )
    for key in ("high_voltage_battery_capacity", "high_voltage_battery_residual_energy"):
        assert f[key].unit == "kWh" and f[key].device_class == "energy"
    assert "high_voltage_battery_capacity_retention" not in f and "charging_rate" not in f
    assert f["charging_speed"].unit == "km/h"
    assert f["charging_speed"].value == 0 and f["charging_schedule_count"].value == 0
    assert (
        f["location"].attributes["altitude"] == 0
        and f["location"].attributes["heading"] == 126
    )
    assert f["speed"].attributes["createdAt"] == raw["kinetic"]["createdAt"]
    assert f["preconditioning_program_1_start"].value == "08:15"
    assert f["charging_delayed_time"].value == "00:00"
    assert f["preconditioning_program_1_start"].attributes["days"] == ["Mon"]
    assert f["alarm_status"].value == "Active" and f["outside_temperature"].value == 9
    del raw["preconditioning"], raw["energies"]
    assert normalize("psa", raw).fields["preconditioning_program_1_enabled"].value
    assert normalize("psa", raw).fields["high_voltage_battery_capacity"].value == 49.250496


def test_missing_values():
    with pytest.raises(ValueError):
        normalize("ssdp", {"vehicle": {}})
    fields = normalize(
        "psa",
        {
            "kinetic": {"moving": False},
            "lastPosition": {"geometry": {"coordinates": [300, 200]}},
        },
    ).fields
    assert list(fields) == ["moving"]


def test_opel_correction_toggle():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from custom_components.stellantis_bridge import VehicleCoordinator
    from custom_components.stellantis_bridge.switch import BatteryCorrection

    raw = {"energy": [{"type": "Electric", "level": 78, "battery": {
        "load": {"capacity": 36672, "residual": 24736}}}]}
    c = object.__new__(VehicleCoordinator)
    c.config_entry = SimpleNamespace(options={})
    c.car = SimpleNamespace(vin="test", vehicle_type="Electric")
    c.backend = "psa"
    c.metadata = {}
    c.hass = Mock()
    c.hass.config_entries.async_update_entry.side_effect = lambda entry, options: setattr(entry, "options", options)
    c.async_update_listeners = Mock()
    c.data = normalize("psa", raw)
    switch = BatteryCorrection(c)
    assert switch.is_on
    for enabled in (False, True, True):
        c.set_battery_correction(enabled)
        assert switch.is_on is enabled
        f = c.data.fields
        assert f["high_voltage_battery_capacity"].value == (49.250496 if enabled else 36.672)
        assert f["high_voltage_battery_residual_energy"].value == (33.220448 if enabled else 24.736)
        assert f["high_voltage_battery_capacity"].attributes["raw_wh"] == 36672
        assert f["high_voltage_battery_state_of_charge"].value == 78


@pytest.mark.parametrize("backend", ["psa", "ssdp"])
def test_only_high_voltage_soc_is_a_battery_sensor(backend):
    vehicle = {"battery": {"voltage": 80, "residual": 12.26},
               "energies": [{"type": "Electric", "level": 95}]}
    raw = {"vehicle": vehicle} if backend == "ssdp" else vehicle
    fields = normalize(backend, raw).fields
    assert [k for k, f in fields.items() if f.device_class == "battery"] == [
        "high_voltage_battery_state_of_charge"
    ]
    assert fields["12v_battery_level"].value == 80
    assert fields["12v_battery_level"].unit == "%"


@pytest.mark.parametrize("value", [0.0, -2.5, 1.8])
def test_ssdp_acceleration(value):
    raw = {"vehicle": {"kinetic": {"acceleration": value}}}
    field = normalize("ssdp", raw).fields["acceleration"]
    assert field.value == value
    assert field.unit == "m/s²"


def test_normalized_delayed_charge_time():
    charging = {"schedule": {"unitary": {"start": "PT23H30M", "enabled": True}},
                "nextDelayedTime": "PT8H15M"}
    car = {"energy": [{"type": "Electric", "charging": charging}]}
    for backend, raw, expected in (("ssdp", {"vehicle": car}, "23:30"), ("psa", car, "08:15")):
        fields = normalize(backend, raw).fields
        assert fields["charging_delayed_time"].value == expected
        assert "charging_schedule_start" not in fields
        assert fields["charging_schedule_enabled"].value is True

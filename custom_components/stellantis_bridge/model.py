"""Lossless source snapshot plus canonical, timestamped entity values."""

import math
import re
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Field:
    name: str
    value: object
    attributes: dict
    unit: str | None = None
    device_class: str | None = None
    platform: str = "sensor"


@dataclass(frozen=True)
class Snapshot:
    raw: dict
    fields: dict[str, Field]


def obj(v):
    return v if isinstance(v, dict) else {}


def rows(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def stamp(*parts):
    return {
        k: p[k]
        for p in parts
        for k in ("createdAt", "updatedAt")
        if isinstance(p.get(k), str)
    }


def slug(s):
    return re.sub("[^a-z0-9]+", "_", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(s)).lower()).strip("_")


def _seconds(value):
    """Parse Stellantis ISO durations without applying timezone offsets."""
    if not isinstance(value, str):
        return None
    match = re.fullmatch(
        r"P(?:(\d{1,5})D)?T(?:(\d{1,6})H)?(?:(\d{1,6})M)?(?:(\d{1,6}(?:\.\d+)?)S)?",
        value, re.IGNORECASE,
    )
    if not match or not any(match.groups()[1:]):
        return None
    days, hours, minutes, seconds = match.groups("0")
    return ((int(days) * 24 + int(hours)) * 60 + int(minutes)) * 60 + float(seconds)


def _clock(value):
    seconds = _seconds(value)
    if seconds is None or seconds >= 86400:
        return value
    hours, minutes = divmod(int(seconds // 60), 60)
    return f"{hours:02d}:{minutes:02d}"


_ALIASES = {
    "charging_status": {"Charging": "InProgress", "Completed": "Finished", "Deferred": "Delayed"},
    "ignition": {"Off": "Stop"},
    "motorization": {"BEV": "Electric"},
}


def canonical_value(key, value):
    if not isinstance(value, str):
        return value
    return _ALIASES.get(key, {}).get(value, value)


def schedule_summary(schedule):
    """Count configured programs, including disabled ones. Missing is unknown."""
    if isinstance(schedule, list):
        programs = schedule
    elif isinstance(schedule, dict) and isinstance(schedule.get("unitary"), dict):
        programs = [schedule["unitary"]]
    else:
        return None, None
    if any(not isinstance(p, dict) or not p for p in programs):
        return None, None
    flags = [p.get("enabled") for p in programs]
    enabled = True if any(flag is True for flag in flags) else (
        False if all(flag is False for flag in flags) else None
    )
    return len(programs), enabled


CLIMATE_CONTROL = "climate_control"
CAPACITY_RETENTION = "high_voltage_battery_capacity_retention"
OPENINGS = {
    ("doorsState", "hood_door"): ("hood_status", "Hood status"),
    ("doorsState", "driver"): ("driver_door_status", "Driver door status"),
    ("doorsState", "passenger"): ("passenger_door_status", "Passenger door status"),
    ("doorsState", "rear_left"): ("rear_left_door_status", "Rear left door status"),
    ("doorsState", "rear_right"): ("rear_right_door_status", "Rear right door status"),
    ("windowsState", "rear_window"): ("rear_window_status", "Rear window status"),
}
COMPASS_TAILGATE = ("tailgate_status", "Tailgate status")


def is_compass(backend, family, model):
    return backend == "ssdp" and (
        (family or "").upper() == "J4U" or "compass" in f"{family} {model}".lower()
    )


def normalize(backend, raw, *, correction=True, compass=False):
    root = obj(raw)
    car = obj(root.get("vehicle")) if backend == "ssdp" else root
    if not any(k not in {"_links", "createdAt", "updatedAt"} for k in car):
        raise ValueError("Empty telemetry")
    fields = {}

    def add(key, name, value, attrs=None, unit=None, dc=None, platform="sensor"):
        if value is None or value == "" or isinstance(value, (list, dict)):
            return
        if isinstance(value, float) and not math.isfinite(value):
            return
        if type(value) is bool:
            platform = "binary_sensor"
        if dc == "timestamp":
            try:
                value = datetime.fromisoformat(value)
                if value.tzinfo is None:
                    return
            except TypeError, ValueError:
                return
        fields[key] = Field(name, value, attrs or {}, unit, dc, platform)

    def read(part, attr, key, name, unit=None, dc=None, parent=None):
        raw_value = part.get(attr)
        value = canonical_value(key, raw_value)
        attrs = stamp(parent or {}, part)
        if value != raw_value:
            attrs["raw_value"] = raw_value
        add(key, name, value, attrs, unit, dc)

    read(root, "updatedAt", "telemetry_updated", "Telemetry updated", dc="timestamp")
    read(root, "createdAt", "telemetry_created", "Telemetry created", dc="timestamp")
    read(obj(root.get("privacy")), "state", "privacy_mode", "Privacy mode")
    env = obj(root.get("environment"))
    read(obj(env.get("luminosity")), "day", "daylight", "Daylight")
    read(
        obj(env.get("air")),
        "temp",
        "outside_temperature",
        "Outside temperature",
        "°C",
        "temperature",
    )
    read(obj(car.get("ignition")), "type", "ignition", "Ignition")
    read(obj(car.get("service")), "type", "service_type", "Service type")
    read(
        obj(car.get("odometer")),
        "mileage",
        "odometer",
        "Odometer",
        "km",
        "distance",
    )
    motion = obj(car.get("kinetic"))
    read(motion, "moving", "moving", "Moving", dc="moving")
    read(motion, "speed", "speed", "Speed", "km/h", "speed")
    read(motion, "acceleration", "acceleration", "Acceleration", "m/s²")
    read(obj(obj(car.get("alarm")).get("status")), "activation", "alarm_status", "Alarm status")
    read(obj(car.get("powerTrain")), "gmpStatus", "powertrain_status", "Powertrain status")
    read(obj(car.get("wipingBlades")), "active", "wipers", "Wipers")
    aux = obj(car.get("battery"))
    read(aux, "voltage", "12v_battery_level", "12V battery level", "%")
    read(aux, "residual", "12v_battery_voltage", "12V battery voltage", "V", "voltage")
    maintenance = obj(car.get("maintenance"))
    read(
        maintenance,
        "daysBeforeMaintenance",
        "days_to_service",
        "Days to service",
        "d",
    )
    read(
        maintenance,
        "mileageBeforeMaintenance",
        "distance_to_service",
        "Distance to service",
        "km",
        "distance",
    )
    pos = obj(car.get("location") or car.get("lastPosition"))
    geometry = obj(pos.get("geometry"))
    coords = geometry.get("coordinates")
    if (
        isinstance(coords, list)
        and len(coords) >= 2
        and all(type(n) in (float, int) for n in coords[:2])
        and -180 <= coords[0] <= 180
        and -90 <= coords[1] <= 90
    ):
        attrs = {
            k: v
            for k, v in obj(pos.get("properties")).items()
            if k
            in (
                "createdAt",
                "updatedAt",
                "type",
                "fixStatus",
                "heading",
                "signalQuality",
            )
        }
        if len(coords) > 2:
            attrs["altitude"] = coords[2]
        add(
            "location",
            "Location",
            (coords[1], coords[0]),
            attrs,
            platform="device_tracker",
        )

    for group, prefix, title in [
        ("doorsState", "door", "Door"),
        ("windowsState", "window", "Window"),
    ]:
        section = obj(car.get(group))
        locks = section.get("lockedState", section.get("lockedStates"))
        if isinstance(locks, list) and locks:
            add(
                prefix + "_lock_status",
                f"{title} lock status",
                ", ".join(sorted(map(str, locks), key=lambda s: (not s.startswith("RearDoors"), s))),
                {**stamp(section), "states": locks},
            )
        for item in rows(section.get("opening")):
            ident = item.get("identifier")
            if ident:
                source = (group, slug(ident))
                if backend == "ssdp" and compass and source == ("doorsState", "rear_window"):
                    key, name = COMPASS_TAILGATE
                elif source in OPENINGS:
                    key, name = OPENINGS[source]
                else:
                    key = f"{prefix}_{source[1]}_status"
                    name = f"{source[1].replace('_', ' ').capitalize()} {title.lower()} status"
                add(key, name, item.get("state"), stamp(section, item))
    tyres = obj(car.get("tyreState"))
    for tyre in rows(tyres.get("states")):
        if ident := tyre.get("id"):
            add(
                "tire_" + slug(ident) + "_status",
                f"{slug(ident).replace(chr(95), chr(32)).capitalize()} tire status",
                tyre.get("status"),
                stamp(tyres, tyre),
            )

    climate = obj(car.get("preconditioning") or car.get("preconditionning"))
    air = obj(climate.get("airConditioning"))
    read(air, "status", "preconditioning_status", "Preconditioning status", parent=climate)
    for program in rows(air.get("programs")):
        slot = program.get("slot")
        if slot is None:
            continue
        days = obj(program.get("occurrence") or program.get("occurence")).get("day")
        attrs = {
            **stamp(climate, air, program),
            "slot": slot,
            "days": days,
            "recurrence": program.get("recurrence"),
        }
        add(
            f"preconditioning_program_{slot}_start",
            f"Preconditioning program {slot} start",
            _clock(program.get("start")),
            attrs,
        )
        add(
            f"preconditioning_program_{slot}_enabled",
            f"Preconditioning program {slot} enabled",
            program.get("enabled"),
            attrs,
        )

    legacy = {str(e.get("type")).lower(): e for e in rows(car.get("energy"))}
    current = {str(e.get("type")).lower(): e for e in rows(car.get("energies"))}
    for kind in sorted(current.keys() | legacy.keys()):
        old = legacy.get(kind, {})
        energy = {**old, **current.get(kind, {})}
        label = {"electric": "Electric", "fuel": "Fuel"}.get(kind, kind)
        meta = {
            **stamp(energy),
            "type": energy.get("type"),
            "subType": energy.get("subType"),
        }
        add(
            "high_voltage_battery_state_of_charge" if kind == "electric" else slug(kind) + "_level",
            "High-voltage battery charge" if kind == "electric" else label + " level",
            energy.get("level"),
            meta,
            "%",
            "battery" if kind == "electric" else None,
        )
        add(
            slug(kind) + "_range",
            label + " range",
            energy.get("autonomy"),
            meta,
            "km",
            "distance",
        )
        if kind != "electric":
            continue
        ext = obj(obj(energy.get("extension")).get("electric"))
        battery = obj(ext.get("battery"))
        backup = obj(old.get("battery"))
        load = {**obj(backup.get("load")), **obj(battery.get("load"))}
        for attr, key, name in (
            ("capacity", "high_voltage_battery_capacity", "High-voltage battery capacity"),
            ("residual", "high_voltage_battery_residual_energy", "High-voltage battery residual energy"),
        ):
            wh = load.get(attr)
            if type(wh) in (int, float):
                factor = 1.343 if backend == "psa" and correction else 1
                attrs = {**stamp(energy, load), "raw_wh": wh, "correction_factor": factor}
                add(key, name, round(wh * factor / 1000, 6), attrs, "kWh", "energy")
        for part, attr, key, name, unit, dc in [
            (
                "health",
                "capacity",
                CAPACITY_RETENTION,
                "High-voltage battery capacity retention",
                "%",
                None,
            ),
            (
                "health",
                "resistance",
                "high_voltage_battery_health_resistance",
                "High-voltage battery health resistance",
                "%",
                None,
            ),
            (
                "temperature",
                "average",
                "high_voltage_battery_temperature",
                "High-voltage battery temperature",
                "°C",
                "temperature",
            ),
        ]:
            section = {**obj(backup.get(part)), **obj(battery.get(part))}
            read(section, attr, key, name, unit, dc, energy)
        charging = {**obj(old.get("charging")), **obj(ext.get("charging"))}
        # Both APIs report kilometres of range added per hour. Zero is valid.
        speed_key = "chargingSpeed" if charging.get("chargingSpeed") is not None else "chargingRate"
        read(charging, speed_key, "charging_speed", "Charging speed", "km/h", "speed", energy)
        for attr, key, name in [
            ("plugged", "charging_cable", "Charging cable"),
            ("status", "charging_status", "Charging status"),
            ("chargingMode", "charging_mode", "Charging mode"),
        ]:
            read(
                charging,
                attr,
                key,
                name,
                dc="plug" if attr == "plugged" else None,
                parent=energy,
            )
        seconds = _seconds(charging.get("remainingTime"))
        if seconds is not None:
            add("charging_remaining_time", "Remaining charging time",
                round(seconds / 60, 3), stamp(energy, charging), "min", "duration")
        settings = obj(charging.get("settings"))
        read(settings, "chargingSpeed", "charging_settings_speed",
             "Configured charging speed", "km/h", "speed", energy)
        for attr, key, name in [
            ("chargeLimit", "charge_limit", "Charge limit"),
            ("chargingMode", "charging_settings_mode", "Configured charging mode"),
        ]:
            read(settings, attr, key, name, parent=energy)
        schedule = charging.get("schedule")
        unitary = obj(obj(schedule).get("unitary"))
        # Both backends expose the deferred start under the same entity key.
        scheduled = unitary.get("start")
        delayed = charging.get("nextDelayedTime")
        use_schedule = scheduled not in (None, "") and (
            backend == "ssdp" or delayed in (None, "")
        )
        add("charging_delayed_time", "Delayed charging time",
            _clock(scheduled if use_schedule else delayed),
            stamp(energy, unitary if use_schedule else charging))
        count, enabled = schedule_summary(schedule)
        attrs = stamp(energy, charging, obj(schedule), unitary)
        add("charging_schedule_enabled", "Charging schedule enabled", enabled, attrs)
        add("charging_schedule_count", "Charging schedule count", count,
            {**attrs, "schedule": schedule})
    if not fields:
        raise ValueError("No recognizable telemetry")
    return Snapshot(raw, fields)

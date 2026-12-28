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
    return re.sub("[^a-z0-9]+", "_", str(s).lower()).strip("_")


def normalize(backend, raw):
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
        add(key, name, part.get(attr), stamp(parent or {}, part), unit, dc)

    read(root, "updatedAt", "updated", "Telemetrie bijgewerkt", dc="timestamp")
    read(root, "createdAt", "created", "Telemetrie aangemaakt", dc="timestamp")
    read(obj(root.get("privacy")), "state", "privacy", "Privacy")
    env = obj(root.get("environment"))
    read(obj(env.get("luminosity")), "day", "daylight", "Daglicht")
    read(
        obj(env.get("air")),
        "temp",
        "outside_temperature",
        "Buitentemperatuur",
        "°C",
        "temperature",
    )
    read(obj(car.get("ignition")), "type", "ignition", "Contact")
    read(obj(car.get("service")), "type", "service", "Servicetype")
    read(
        obj(car.get("odometer")),
        "mileage",
        "odometer",
        "Kilometerstand",
        "km",
        "distance",
    )
    motion = obj(car.get("kinetic"))
    read(motion, "moving", "moving", "In beweging", dc="moving")
    read(motion, "speed", "speed", "Snelheid", "km/h", "speed")
    read(motion, "acceleration", "acceleration", "Versnelling")
    read(obj(obj(car.get("alarm")).get("status")), "activation", "alarm", "Alarmstatus")
    read(obj(car.get("powerTrain")), "gmpStatus", "powertrain", "Aandrijflijn")
    read(obj(car.get("wipingBlades")), "active", "wipers", "Ruitenwissers")
    aux = obj(car.get("battery"))
    read(aux, "voltage", "service_voltage", "Boordaccu voltage (bronwaarde)")
    read(aux, "residual", "service_residual", "Boordaccu residual (bronwaarde)")
    maintenance = obj(car.get("maintenance"))
    read(
        maintenance,
        "daysBeforeMaintenance",
        "maintenance_days",
        "Onderhoud over dagen",
        "d",
    )
    read(
        maintenance,
        "mileageBeforeMaintenance",
        "maintenance_km",
        "Onderhoud over afstand",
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
            "Locatie",
            (coords[1], coords[0]),
            attrs,
            platform="device_tracker",
        )

    for group, prefix, title in [
        ("doorsState", "door", "Opening"),
        ("windowsState", "window", "Raam"),
    ]:
        section = obj(car.get(group))
        locks = section.get("lockedState", section.get("lockedStates"))
        if isinstance(locks, list) and locks:
            add(
                prefix + "_locks",
                "Vergrendeling",
                ", ".join(map(str, locks)),
                {**stamp(section), "states": locks},
            )
        for item in rows(section.get("opening")):
            ident = item.get("identifier")
            if ident:
                add(
                    prefix + "_" + slug(ident),
                    f"{title} {ident}",
                    item.get("state"),
                    stamp(section, item),
                )
    tyres = obj(car.get("tyreState"))
    for tyre in rows(tyres.get("states")):
        if ident := tyre.get("id"):
            add(
                "tyre_" + slug(ident),
                f"Band {ident}",
                tyre.get("status"),
                stamp(tyres, tyre),
            )

    climate = obj(car.get("preconditioning") or car.get("preconditionning"))
    air = obj(climate.get("airConditioning"))
    read(air, "status", "climate", "Voorconditionering", parent=climate)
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
            f"program_{slot}_start",
            f"Klimaatprogramma {slot} start",
            program.get("start"),
            attrs,
        )
        add(
            f"program_{slot}_enabled",
            f"Klimaatprogramma {slot} actief",
            program.get("enabled"),
            attrs,
        )

    legacy = {str(e.get("type")).lower(): e for e in rows(car.get("energy"))}
    current = {str(e.get("type")).lower(): e for e in rows(car.get("energies"))}
    for kind in sorted(current.keys() | legacy.keys()):
        old = legacy.get(kind, {})
        energy = {**old, **current.get(kind, {})}
        label = {"electric": "Elektrisch", "fuel": "Brandstof"}.get(kind, kind)
        meta = {
            **stamp(energy),
            "type": energy.get("type"),
            "subType": energy.get("subType"),
        }
        add(
            slug(kind) + "_level",
            label + " niveau",
            energy.get("level"),
            meta,
            "%",
            "battery" if kind == "electric" else None,
        )
        add(
            slug(kind) + "_range",
            label + " bereik",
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
        for part, attr, key, name, unit, dc in [
            (
                "load",
                "capacity",
                "load_capacity",
                "Tractieaccu load.capacity",
                None,
                None,
            ),
            (
                "load",
                "residual",
                "load_residual",
                "Tractieaccu load.residual",
                None,
                None,
            ),
            (
                "health",
                "capacity",
                "health_capacity",
                "Accugezondheid capaciteit",
                None,
                None,
            ),
            (
                "health",
                "resistance",
                "health_resistance",
                "Accugezondheid weerstand",
                None,
                None,
            ),
            (
                "temperature",
                "average",
                "battery_temperature",
                "Accutemperatuur",
                "°C",
                "temperature",
            ),
        ]:
            section = {**obj(backup.get(part)), **obj(battery.get(part))}
            read(section, attr, key, name, unit, dc, energy)
        charging = {**obj(old.get("charging")), **obj(ext.get("charging"))}
        for attr, key, name in [
            ("plugged", "plugged", "Laadkabel aangesloten"),
            ("status", "charging_status", "Laadstatus"),
            ("chargingSpeed", "charging_speed", "Laadsnelheid (chargingSpeed)"),
            ("chargingRate", "charging_rate", "Laadtempo (chargingRate)"),
            ("chargingMode", "charging_mode", "Laadmodus"),
            ("nextDelayedTime", "delayed", "Uitgesteld laden"),
            ("remainingTime", "remaining_time", "Resterende laadtijd"),
        ]:
            read(
                charging,
                attr,
                key,
                name,
                dc="plug" if attr == "plugged" else None,
                parent=energy,
            )
        settings = obj(charging.get("settings"))
        for attr, key, name in [
            ("chargeLimit", "charge_limit", "Laadlimiet"),
            ("chargingSpeed", "setting_speed", "Ingestelde laadsnelheid"),
            ("chargingMode", "setting_mode", "Ingestelde laadmodus"),
        ]:
            read(settings, attr, key, name, parent=energy)
        schedule = charging.get("schedule")
        unitary = obj(obj(schedule).get("unitary"))
        read(unitary, "start", "schedule_start", "Start laadplanning", parent=energy)
        read(
            unitary, "enabled", "schedule_enabled", "Laadplanning actief", parent=energy
        )
        if isinstance(schedule, list):
            add(
                "schedule_count",
                "Aantal laadprogramma’s",
                len(schedule),
                {**stamp(energy), "schedule": schedule},
            )
    if not fields:
        raise ValueError("No recognizable telemetry")
    return Snapshot(raw, fields)

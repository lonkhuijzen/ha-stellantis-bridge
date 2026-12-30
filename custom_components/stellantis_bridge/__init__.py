"""Stellantis Bridge."""

import asyncio
import hashlib
import logging
import re
from pathlib import Path
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.frontend import add_extra_js_url
from datetime import time, timedelta
from dataclasses import asdict, replace

from attr import evolve
from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
import voluptuous as vol
from homeassistant.helpers import config_validation as cv
from .remote import RemoteError, set_raw_climate_schedule, set_climate_control_schedule, set_vehicle_remote, set_charging_time
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .backends import API_ERRORS, AUTH_ERRORS, BACKENDS, Car
from .const import BATTERY_CORRECTION, DOMAIN
from .metadata import opel_metadata
from .model import (
    CAPACITY_RETENTION, CLIMATE_CONTROL, COMPASS_TAILGATE, OPENINGS,
    Field, canonical_value, is_compass, normalize,
)

PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR, Platform.DEVICE_TRACKER, Platform.IMAGE, Platform.SWITCH, Platform.BUTTON, Platform.LOCK)


class VehicleCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=entry.data["interval"]),
        )
        self.remote_lock = asyncio.Lock()
        self.car = Car(**entry.data["car"])
        self.backend = entry.data["backend"]
        self.metadata = dict(entry.data.get("space" if self.backend == "ssdp" else "profile", {}))

        self.compass = is_compass(self.backend, self.car.family, self.metadata.get("model"))

        @callback
        def persist(state):
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, "state": state.to_dict()}
            )

        try:
            self.api = BACKENDS[self.backend](
                async_get_clientsession(hass), entry.data, persist
            )
        except (ValueError, KeyError, *AUTH_ERRORS):
            raise ConfigEntryAuthFailed("Invalid session") from None

    @property
    def battery_correction(self):
        return self.backend == "psa" and self.config_entry.options.get(BATTERY_CORRECTION, True)

    @callback
    def set_battery_correction(self, enabled):
        entry = self.config_entry
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, BATTERY_CORRECTION: enabled}
        )
        self.data = normalize(self.backend, self.data.raw, correction=self.battery_correction)
        self.add_metadata(self.data)
        self.async_update_listeners()

    def add_metadata(self, snapshot):
        fields = {**self.metadata}
        if self.backend == "psa":
            fields["platform"] = "PSA"
        if self.car.vehicle_type:
            fields.setdefault("motorization", self.car.vehicle_type)
        for key in ("motorization", "platform", "charging_connector", "association_method",
                    "association_level", "association_status", "supported_services",
                    "supported_features"):
            value = fields.get(key)
            if value is None:
                continue
            original = value
            value = canonical_value(key, original)
            attributes = {"raw_value": original} if original != value else {}
            if isinstance(value, list):
                attributes["codes"] = value
                value = len(value)
            snapshot.fields[key] = Field(key, value, attributes)

    async def _async_update_data(self):
        try:
            raw = await self.api.telemetry(self.car)
            snapshot = normalize(self.backend, raw, correction=self.battery_correction, compass=self.compass)
            vehicle_type = self.car.vehicle_type
            if self.backend == "ssdp" and self.metadata.get("motorization"):
                vehicle_type = self.metadata["motorization"]
            elif self.backend == "ssdp":
                vehicle = raw.get("vehicle", {})
                types = {str(e.get("type", "")).lower()
                         for key in ("energies", "energy")
                         for e in (vehicle.get(key) or []) if isinstance(e, dict)}
                if "electric" in types:
                    vehicle_type = "Hybrid" if "fuel" in types else "Electric"
                elif "fuel" in types:
                    vehicle_type = "Thermic"
            elif self.metadata.get("motorization"):
                vehicle_type = self.metadata["motorization"]
            if vehicle_type != self.car.vehicle_type:
                self.car = replace(self.car, vehicle_type=vehicle_type)
                entry = self.config_entry
                self.hass.config_entries.async_update_entry(
                    entry, data={**entry.data, "car": asdict(self.car)}
                )
            self.add_metadata(snapshot)
            return snapshot
        except AUTH_ERRORS:
            raise ConfigEntryAuthFailed("Login required") from None
        except (*API_ERRORS, ValueError, TypeError, KeyError):
            raise UpdateFailed("Telemetry unavailable") from None


# Exact legacy identifiers replaced in 0.2.0. Never infer obsolescence
# from missing telemetry: fields may appear only during charging.
_LEGACY_KEYS = frozenset({
    "updated", "created", "privacy", "service", "alarm", "powertrain",
    "service_voltage", "service_residual", "maintenance_days",
    "maintenance_km", "climate", "load_capacity", "load_residual",
    "health_capacity", "health_resistance", "plugged", "delayed",
    "remaining_time", "setting_speed", "setting_mode", "schedule_start",
    "schedule_enabled", "schedule_count", "electric_level",
    "door_locks", "window_locks",
})


def _remove_legacy_entities(hass, entry, vin):
    registry = er.async_get(hass)
    prefix = f"{vin}_"
    entries = er.async_entries_for_config_entry(registry, entry.entry_id)
    # Remove obsolete duplicates first so their object IDs can be reused.
    for entity in sorted(entries, key=lambda e: e.unique_id != prefix + "charging_rate"):
        if entity.platform != DOMAIN or not entity.unique_id.startswith(prefix):
            continue
        key = entity.unique_id[len(prefix):]
        if entity.entity_id.startswith("time.") and key == "delayed_charging_start":
            registry.async_remove(entity.entity_id)
            continue
        if entity.entity_id.startswith("button.") and key in ("lock_doors", "unlock_doors", "lights_on", "lights_off", "horn_on", "horn_off"):
            registry.async_remove(entity.entity_id)
            continue
        if key in ("charging_rate", "charging_speed") and entity.entity_id.startswith("sensor."):
            target = prefix + "charging_speed"
            changes = {}
            if key == "charging_rate":
                existing = registry.async_get_entity_id("sensor", DOMAIN, target)
                if existing:
                    if registry.async_get(existing).config_entry_id == entry.entry_id:
                        registry.async_remove(entity.entity_id)
                    continue
                changes["new_unique_id"] = target
            # Also correct entries already migrated by 0.2.5.
            desired = re.sub(
                r"_(?:laadtempo|laadsnelheid|charging_rate|charging_speed)(?:_\d+)?$",
                "_charging_speed", entity.entity_id,
            )
            if desired != entity.entity_id and registry.async_get(desired) is None:
                if hass.states.async_available(desired):
                    changes["new_entity_id"] = desired
            if changes:
                registry.async_update_entity(entity.entity_id, **changes)
            continue
        if (
            key in _LEGACY_KEYS
            or key.startswith("tyre_")
            or re.fullmatch(r"program_\d+_(start|enabled)", key)
            or re.fullmatch(r"preconditioning_program_\d+_(start|enabled)", key)
            or (key.startswith(("door_", "window_")) and not key.endswith("_status"))
        ):
            registry.async_remove(entity.entity_id)


# Migrate by the original measurement, not by the misleading API field name.
_SENSOR_RENAMES = {
    "preconditioning_status": "climate_control_status",
    "preconditioning_schedule": "climate_control_schedule",
    "charging_schedule_start": "charging_delayed_time",
    "service_battery_voltage": "12v_battery_level",
    "service_battery_residual": "12v_battery_voltage",
    "battery_state_of_charge": "high_voltage_battery_state_of_charge",
    "battery_capacity": "high_voltage_battery_capacity",
    "battery_residual_energy": "high_voltage_battery_residual_energy",
    "battery_health_capacity": CAPACITY_RETENTION,
    "high_voltage_battery_health_capacity": CAPACITY_RETENTION,
    **{f"{'door' if group == 'doorsState' else 'window'}_{source}_status": target
       for (group, source), (target, _) in OPENINGS.items()},
    "battery_health_resistance": "high_voltage_battery_health_resistance",
    "battery_temperature": "high_voltage_battery_temperature"
}


def _migrate_english_ids(hass, entry, vin, *, compass=False):
    """Regenerate IDs from stable English keys, including inactive entities."""
    registry = er.async_get(hass)
    prefix = f"{vin}_"
    for item in list(er.async_entries_for_config_entry(registry, entry.entry_id)):
        if item.platform != DOMAIN or not item.unique_id.startswith(prefix):
            continue
        key = item.unique_id[len(prefix):]
        changes = {}
        new_key = None
        if item.domain == "sensor":
            new_key = _SENSOR_RENAMES.get(key)
            if compass and key == "door_rear_window_status":
                new_key = COMPASS_TAILGATE[0]
        elif item.domain == "switch" and key == "air_conditioning":
            new_key = CLIMATE_CONTROL
        if new_key:
            key = new_key
            target = prefix + key
            existing = registry.async_get_entity_id(item.domain, DOMAIN, target)
            if existing:
                if registry.async_get(existing).config_entry_id == entry.entry_id:
                    registry.async_remove(item.entity_id)
                continue
            changes["new_unique_id"] = target
        if item.domain == "image" and key == "vehicle_image":
            key = "vehicle"
        if not re.fullmatch(r"[a-z0-9_]+", key):
            continue
        if not changes and (item.entity_id.endswith("_" + key) or item.entity_id == f"{item.domain}.{key}"):
            continue
        # HA derives the vehicle prefix from the device, including user renames.
        english = evolve(item, object_id_base=key, suggested_object_id=None,
                         has_entity_name=True)
        desired = registry.async_regenerate_entity_id(english, name=None)
        if desired != item.entity_id:
            changes["new_entity_id"] = desired
        if changes:
            registry.async_update_entity(item.entity_id, **changes)


async def async_setup(hass, config):
    card_path = Path(__file__).parent / "frontend" / "stellantis-vehicle-card.js"
    card_bytes = await hass.async_add_executor_job(card_path.read_bytes)
    card_hash = hashlib.sha256(card_bytes).hexdigest()[:16]
    card_url = f"/stellantis_bridge/{card_hash}/stellantis-vehicle-card.js"
    await hass.http.async_register_static_paths([
        StaticPathConfig(card_url, str(card_path), False)
    ])
    add_extra_js_url(hass, card_url)
    async def write_schedule(call):
        registry = er.async_get(hass)
        entity = registry.async_get(call.data["entity_id"])
        if entity is None or entity.platform != DOMAIN or entity.translation_key != "climate_control_schedule":
            raise HomeAssistantError("Select a Stellantis climate schedule sensor")
        entry = hass.config_entries.async_get_entry(entity.config_entry_id)
        co = getattr(entry, "runtime_data", None)
        if co is None or not co.config_entry.data.get("remote_pin") or not co.last_update_success:
            raise HomeAssistantError("Vehicle remote unavailable")
        async with co.remote_lock:
            try:
                if call.service == "test_raw_climate_schedule":
                    await set_raw_climate_schedule(co, call.data["programs"])
                else:
                    await set_climate_control_schedule(co, call.data["programs"])
            except RemoteError as err:
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError("Climate schedule command failed or unconfirmed") from None
            await co.async_refresh()
            hass.loop.call_later(15, lambda: hass.async_create_task(co.async_request_refresh()))

    hass.services.async_register(DOMAIN, "set_climate_control_schedule", write_schedule,
        schema=vol.Schema({vol.Required("entity_id"): cv.entity_id,
                           vol.Required("programs"): list}))
    hass.services.async_register(DOMAIN, "test_raw_climate_schedule", write_schedule,
        schema=vol.Schema({vol.Required("entity_id"): cv.entity_id,
                           vol.Required("programs"): list}))
    async def write_charging_time(call):
        entity = er.async_get(hass).async_get(call.data["entity_id"])
        if entity is None or entity.platform != DOMAIN or not entity.entity_id.startswith("switch.") or entity.translation_key != "charging":
            raise HomeAssistantError("Select a Stellantis charging switch")
        entry = hass.config_entries.async_get_entry(entity.config_entry_id)
        co = getattr(entry, "runtime_data", None)
        if co is None or not co.config_entry.data.get("remote_pin") or not co.last_update_success:
            raise HomeAssistantError("Vehicle remote unavailable")
        try:
            value = time.fromisoformat(call.data["start"])
            if value.second or value.microsecond or value.tzinfo is not None:
                raise ValueError
        except ValueError:
            raise HomeAssistantError("Use a vehicle clock time in whole minutes") from None
        async with co.remote_lock:
            try:
                await set_charging_time(co, value)
            except RemoteError as err:
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError("Charging time change unconfirmed") from None
            await co.async_refresh()
            hass.loop.call_later(15, lambda: hass.async_create_task(co.async_request_refresh()))

    hass.services.async_register(DOMAIN, "set_delayed_charging_start", write_charging_time,
        schema=vol.Schema({vol.Required("entity_id"): cv.entity_id,
                           vol.Required("start"): cv.string}))

    async def vehicle_remote(call):
        entity = er.async_get(hass).async_get(call.data["entity_id"])
        if entity is None or entity.platform != DOMAIN:
            raise HomeAssistantError("Select a Stellantis vehicle entity")
        entry = hass.config_entries.async_get_entry(entity.config_entry_id)
        co = getattr(entry, "runtime_data", None)
        if co is None or co.backend != "ssdp" or not co.config_entry.data.get("remote_pin") or not co.last_update_success:
            raise HomeAssistantError("SSDP vehicle remote unavailable")
        async with co.remote_lock:
            try:
                await set_vehicle_remote(co, call.service.removeprefix("set_"), call.data["enabled"])
            except RemoteError as err:
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError("Vehicle command failed or unconfirmed") from None
            await co.async_refresh()
            hass.loop.call_later(15, lambda: hass.async_create_task(co.async_request_refresh()))

    for action in ("locking", "lights", "horn"):
        hass.services.async_register(DOMAIN, "set_" + action, vehicle_remote,
            schema=vol.Schema({vol.Required("entity_id"): cv.entity_id,
                               vol.Required("enabled"): cv.boolean}))
    return True


async def async_setup_entry(hass, entry):
    # Entries from 0.1.0/0.1.1 stored these app fields alongside personal tokens.
    if entry.data["backend"] == "psa" and {"client_id", "client_secret"}.intersection(
        entry.data
    ):
        data = dict(entry.data)
        data.pop("client_id", None)
        data.pop("client_secret", None)
        hass.config_entries.async_update_entry(entry, data=data)
    coordinator = VehicleCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    if coordinator.backend == "psa":
        try:
            profile = await opel_metadata(
                async_get_clientsession(hass), coordinator.api.api, entry
            )
            coordinator.metadata = {**entry.data.get("profile", {}), **profile}
            if coordinator.metadata != entry.data.get("profile", {}):
                hass.config_entries.async_update_entry(
                    entry, data={**entry.data, "profile": coordinator.metadata}
                )
            coordinator.add_metadata(coordinator.data)
        except Exception as err:
            logging.getLogger(__name__).warning("Opel metadata unavailable (%s)", type(err).__name__)
    _remove_legacy_entities(hass, entry, coordinator.car.vin)
    _migrate_english_ids(hass, entry, coordinator.car.vin, compass=coordinator.compass)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

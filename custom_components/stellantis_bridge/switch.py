"""Climate, charging and battery correction."""
from contextlib import suppress
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .model import CLIMATE_CONTROL
from .remote import command, RemoteError, set_charging

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import BATTERY_CORRECTION, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([AirConditioning(entry.runtime_data), Charging(entry.runtime_data)])
    if entry.data["backend"] == "psa":
        async_add_entities([BatteryCorrection(entry.runtime_data)])


class BatteryCorrection(SwitchEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = BATTERY_CORRECTION

    @property
    def suggested_object_id(self):
        return BATTERY_CORRECTION

    def __init__(self, coordinator):
        self.coordinator = coordinator
        vin = coordinator.car.vin
        self._attr_unique_id = f"{vin}_{BATTERY_CORRECTION}"
        self._attr_device_info = {"identifiers": {(DOMAIN, vin)}}

    @property
    def is_on(self):
        return self.coordinator.battery_correction

    async def async_turn_on(self, **kwargs):
        self.coordinator.set_battery_correction(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        self.coordinator.set_battery_correction(False)
        self.async_write_ha_state()


class RemoteSwitch(CoordinatorEntity, SwitchEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator):
        super().__init__(coordinator)
        vin = coordinator.car.vin
        self._attr_unique_id = f"{vin}_{self._key}"
        self._attr_device_info = {"identifiers": {(DOMAIN, vin)}}
        self._lock = coordinator.remote_lock

    @property
    def suggested_object_id(self):
        return self._key

    @property
    def available(self):
        return super().available and bool(self.coordinator.config_entry.data.get("remote_pin"))

    async def _set(self, enabled):
        if not self.available or self._lock.locked():
            raise HomeAssistantError(f"{self._label} unavailable or busy")
        async with self._lock:
            try:
                await self._send(self.coordinator, enabled)
            except RemoteError as err:
                if self.coordinator.backend == "ssdp" or self._key == "charging":
                    # Preserve the command error if telemetry is also unavailable.
                    with suppress(Exception):
                        await self.coordinator.async_refresh()
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError(f"{self._label} command failed or unconfirmed") from None
            await self.coordinator.async_refresh()
            if self.is_on is not enabled:
                self.async_on_remove(self.hass.loop.call_later(
                    15, lambda: self.hass.async_create_task(
                        self.coordinator.async_request_refresh())).cancel)

    async def async_turn_on(self, **kwargs):
        await self._set(True)

    async def async_turn_off(self, **kwargs):
        await self._set(False)


class AirConditioning(RemoteSwitch):
    _key = CLIMATE_CONTROL
    _attr_translation_key = _key
    _attr_icon = "mdi:air-conditioner"
    _label = "Climate"
    _send = staticmethod(command)

    @property
    def is_on(self):
        field = self.coordinator.data.fields.get("climate_control_status")
        value = str(field.value).lower() if field else ""
        if value in ("enabled", "active", "inprogress", "running", "activated"):
            return True
        if value in ("disabled", "inactive", "stopped", "finished", "scheduled", "deactivated"):
            return False
        return None


class Charging(RemoteSwitch):
    _key = "charging"
    _attr_translation_key = _key
    _attr_icon = "mdi:ev-station"
    _label = "Charging"
    _send = staticmethod(set_charging)

    @property
    def extra_state_attributes(self):
        field = self.coordinator.data.fields.get("charging_delayed_time")
        return {"delayed_charging_start": field.value if field else None}

    @property
    def is_on(self):
        field = self.coordinator.data.fields.get("charging_status")
        status = str(field.value).lower() if field else ""
        if status in {"inprogress", "charging"}:
            return True
        if status in {"finished", "disconnected", "connected", "stopped", "paused",
                      "pending", "waiting", "delayed", "deferred", "scheduled",
                      "failure", "error", "notcharging", "completed", "interrupted"}:
            return False
        return None

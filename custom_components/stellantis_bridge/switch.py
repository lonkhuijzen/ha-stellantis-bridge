"""Climate control and battery correction."""
import asyncio
from contextlib import suppress
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .remote import command, RemoteError

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import BATTERY_CORRECTION, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([AirConditioning(entry.runtime_data)])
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


class AirConditioning(CoordinatorEntity, SwitchEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "air_conditioning"
    _attr_icon = "mdi:air-conditioner"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        vin = coordinator.car.vin
        self._attr_unique_id = f"{vin}_air_conditioning"
        self._attr_device_info = {"identifiers": {(DOMAIN, vin)}}
        self._lock = asyncio.Lock()

    @property
    def suggested_object_id(self):
        return "air_conditioning"

    @property
    def available(self):
        return super().available and bool(self.coordinator.config_entry.data.get("remote_pin"))

    @property
    def is_on(self):
        field = self.coordinator.data.fields.get("preconditioning_status")
        value = str(field.value).lower() if field else ""
        if value in ("enabled", "active", "inprogress", "running", "activated"):
            return True
        if value in ("disabled", "inactive", "stopped", "finished", "scheduled", "deactivated"):
            return False
        return None

    async def _set(self, enabled):
        if not self.available or self._lock.locked():
            raise HomeAssistantError("Air conditioning unavailable or busy")
        async with self._lock:
            try:
                await command(self.coordinator, enabled)
            except RemoteError as err:
                if self.coordinator.backend == "ssdp":
                    # Preserve the command error if telemetry is also unavailable.
                    with suppress(Exception):
                        await self.coordinator.async_refresh()
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError("Climate command failed or unconfirmed") from None
            await self.coordinator.async_refresh()
            if self.is_on is not enabled:
                self.async_on_remove(self.hass.loop.call_later(
                    15, lambda: self.hass.async_create_task(
                        self.coordinator.async_request_refresh())).cancel)

    async def async_turn_on(self, **kwargs):
        await self._set(True)

    async def async_turn_off(self, **kwargs):
        await self._set(False)

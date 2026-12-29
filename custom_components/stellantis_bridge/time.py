"""Vehicle-reported deferred charging start time."""

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .remote import RemoteError, set_charging_time


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ChargingStart(entry.runtime_data)])


class ChargingStart(CoordinatorEntity, TimeEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "delayed_charging_start"
    _attr_icon = "mdi:clock-start"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        vin = coordinator.car.vin
        self._attr_unique_id = f"{vin}_delayed_charging_start"
        self._attr_device_info = {"identifiers": {(DOMAIN, vin)}}
        self._cancel_refresh = None

    @property
    def suggested_object_id(self):
        return "delayed_charging_start"

    @property
    def available(self):
        return super().available and bool(self.coordinator.config_entry.data.get("remote_pin"))

    @property
    def native_value(self):
        key = "charging_schedule_start" if self.coordinator.backend == "ssdp" else "charging_delayed_time"
        field = self.coordinator.data.fields.get(key)
        try:
            return time.fromisoformat(field.value) if field else None
        except (ValueError, TypeError):
            return None

    async def async_set_value(self, value: time):
        co = self.coordinator
        if not self.available or co.remote_lock.locked():
            raise HomeAssistantError("Charging time unavailable or vehicle busy")
        async with co.remote_lock:
            try:
                await set_charging_time(co, value)
            except RemoteError as err:
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError("Charging time change unconfirmed") from None
            if self._cancel_refresh:
                self._cancel_refresh()
                self._cancel_refresh = None
            await co.async_refresh()
            if self.native_value != value:
                self._cancel_refresh = async_call_later(self.hass, 15, self._refresh)

    async def _refresh(self, _now):
        self._cancel_refresh = None
        await self.coordinator.async_request_refresh()

    async def async_will_remove_from_hass(self):
        if self._cancel_refresh:
            self._cancel_refresh()
        await super().async_will_remove_from_hass()

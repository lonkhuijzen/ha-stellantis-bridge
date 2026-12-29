"""One explicit vehicle wake-up per button press."""

from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .remote import RemoteError, wake_vehicle, set_vehicle_remote


async def async_setup_entry(hass, entry, async_add_entities):
    co = entry.runtime_data
    entities = [WakeUp(co)]
    if co.backend == "ssdp":
        entities.extend(RemoteButton(co, action, enabled)
                        for action in ("lights", "horn", "locking")
                        for enabled in (True, False))
    async_add_entities(entities)


class WakeUp(CoordinatorEntity, ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "wake_up"
    _attr_icon = "mdi:sleep-off"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        vin = coordinator.car.vin
        self._attr_unique_id = f"{vin}_wake_up"
        self._attr_device_info = {"identifiers": {(DOMAIN, vin)}}
        self._cancel_refresh = None

    @property
    def suggested_object_id(self):
        return "wake_up"

    @property
    def available(self):
        return super().available and bool(self.coordinator.config_entry.data.get("remote_pin"))

    async def async_press(self):
        co = self.coordinator
        if not self.available or co.remote_lock.locked():
            raise HomeAssistantError("Wake-up unavailable or vehicle busy")
        async with co.remote_lock:
            try:
                await wake_vehicle(co)
            except RemoteError as err:
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError("Wake-up failed or unconfirmed") from None

            if self._cancel_refresh:
                self._cancel_refresh()
            self._cancel_refresh = async_call_later(self.hass, 15, self._refresh)
            await co.async_refresh()

    async def _refresh(self, _now):
        self._cancel_refresh = None
        await self.coordinator.async_request_refresh()

    async def async_will_remove_from_hass(self):
        if self._cancel_refresh:
            self._cancel_refresh()
            self._cancel_refresh = None
        await super().async_will_remove_from_hass()


class RemoteButton(WakeUp):
    _attr_translation_key = None

    def __init__(self, coordinator, action, enabled):
        super().__init__(coordinator)
        self.action = action
        self.enabled = enabled
        key = ("lock_doors" if enabled else "unlock_doors") if action == "locking" else action + ("_on" if enabled else "_off")
        self.key = key
        self._attr_unique_id = f"{coordinator.car.vin}_{key}"
        self._attr_name = key.replace("_", " ").capitalize()
        self._attr_icon = {"locking": "mdi:lock" if enabled else "mdi:lock-open", "lights": "mdi:car-light-high", "horn": "mdi:bullhorn"}[action]

    @property
    def suggested_object_id(self):
        return self.key

    async def async_press(self):
        co = self.coordinator
        if not self.available or co.remote_lock.locked():
            raise HomeAssistantError("Vehicle remote unavailable or busy")
        async with co.remote_lock:
            try:
                await set_vehicle_remote(co, self.action, self.enabled)
            except RemoteError as err:
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError("Vehicle command failed or unconfirmed") from None
            if self._cancel_refresh:
                self._cancel_refresh()
            self._cancel_refresh = async_call_later(self.hass, 15, self._refresh)
            await co.async_refresh()

"""SSDP door locking."""
from homeassistant.components.lock import LockEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.event import async_call_later
from .const import DOMAIN
from .remote import RemoteError, set_vehicle_remote


async def async_setup_entry(hass, entry, async_add_entities):
    co = entry.runtime_data
    if co.backend == "ssdp":
        async_add_entities([Doors(co)])


class Doors(CoordinatorEntity, LockEntity):
    _attr_has_entity_name = True
    _attr_name = "Doors"

    def __init__(self, co):
        super().__init__(co)
        self._attr_unique_id = f"{co.car.vin}_doors"
        self._attr_device_info = {"identifiers": {(DOMAIN, co.car.vin)}}
        self._cancel_refresh = None

    @property
    def suggested_object_id(self):
        return "doors"

    @property
    def available(self):
        return super().available and bool(self.coordinator.config_entry.data.get("remote_pin"))

    @property
    def is_locked(self):
        field = self.coordinator.data.fields.get("door_lock_status")
        states = field.attributes.get("states", []) if field else []
        if "Unlocked" in states or "RearDoorsUnlocked" in states:
            return False
        if "Locked" in states:
            return True
        return None

    async def async_lock(self, **kwargs):
        await self._set(True)

    async def async_unlock(self, **kwargs):
        await self._set(False)

    async def _set(self, enabled):
        co = self.coordinator
        if not self.available or co.remote_lock.locked():
            raise HomeAssistantError("Door remote unavailable or busy")
        async with co.remote_lock:
            try:
                await set_vehicle_remote(co, "locking", enabled)
            except RemoteError as err:
                raise HomeAssistantError(str(err)) from None
            except Exception:
                raise HomeAssistantError("Door command failed or unconfirmed") from None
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

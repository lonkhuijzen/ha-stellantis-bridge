"""Per-vehicle Opel battery calibration. No commands are sent to the car."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import BATTERY_CORRECTION, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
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

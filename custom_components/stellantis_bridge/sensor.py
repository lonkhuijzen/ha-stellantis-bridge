from homeassistant.components.sensor import SensorEntity

from homeassistant.const import EntityCategory

from .entity import METADATA_KEYS, CarEntity, setup


async def async_setup_entry(hass, entry, async_add_entities):
    setup(entry, async_add_entities, "sensor", TelemetrySensor)


class TelemetrySensor(CarEntity, SensorEntity):
    def __init__(self, coordinator, key, field):
        super().__init__(coordinator, key, field)
        if key in METADATA_KEYS:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_native_unit_of_measurement = field.unit

    @property
    def native_value(self):
        return self.field.value if self.field else None

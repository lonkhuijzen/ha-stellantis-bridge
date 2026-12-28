from homeassistant.components.binary_sensor import BinarySensorEntity

from .entity import CarEntity, setup


async def async_setup_entry(hass, entry, async_add_entities):
    setup(entry, async_add_entities, "binary_sensor", TelemetryBinary)


class TelemetryBinary(CarEntity, BinarySensorEntity):
    @property
    def is_on(self):
        return self.field.value if self.field else None

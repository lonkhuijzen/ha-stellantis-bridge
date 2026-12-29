from homeassistant.components.device_tracker import TrackerEntity

from .entity import CarEntity, setup


async def async_setup_entry(hass, entry, async_add_entities):
    setup(entry, async_add_entities, "device_tracker", CarTracker)


class CarTracker(CarEntity, TrackerEntity):
    _attr_icon = "mdi:car"

    @property
    def latitude(self):
        return self.field.value[0] if self.field else None

    @property
    def longitude(self):
        return self.field.value[1] if self.field else None

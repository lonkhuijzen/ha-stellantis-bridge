"""Dynamic addition of fields, including those first seen during charging."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


def setup(entry, async_add_entities, platform, cls):
    coordinator = entry.runtime_data
    known = set()

    @callback
    def discover():
        additions = []
        for key, field in coordinator.data.fields.items():
            if field.platform == platform and key not in known:
                additions.append(cls(coordinator, key, field))
                known.add(key)
        if additions:
            async_add_entities(additions)

    entry.async_on_unload(coordinator.async_add_listener(discover))
    discover()


class CarEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, key, field):
        super().__init__(coordinator)
        self.key = key
        car = coordinator.car
        self._attr_unique_id = f"{car.vin}_{key}"
        self._attr_name = field.name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, car.vin)},
            name=car.label,
            manufacturer=car.brand,
            model=car.family or None,
        )
        if field.device_class:
            self._attr_device_class = field.device_class

    @property
    def field(self):
        return self.coordinator.data.fields.get(self.key)

    @property
    def available(self):
        return super().available and self.field is not None

    @property
    def extra_state_attributes(self):
        return self.field.attributes if self.field else None

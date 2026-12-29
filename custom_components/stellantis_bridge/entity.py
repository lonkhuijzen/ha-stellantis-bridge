"""Dynamic addition of fields, including those first seen during charging."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

METADATA_KEYS = ('motorization', 'platform', 'charging_connector', 'association_method', 'association_status', 'association_level', 'supported_services', 'supported_features')
TRANSLATED_KEYS = [*METADATA_KEYS, "jeep_tailgate_status", "door_rear_window_status", "window_rear_window_status", "telemetry_updated","telemetry_created","privacy_mode","daylight","outside_temperature","ignition","service_type","odometer","moving","speed","acceleration","alarm_status","powertrain_status","wipers","12v_battery_level","12v_battery_voltage","days_to_service","distance_to_service","preconditioning_status","high_voltage_battery_capacity","high_voltage_battery_residual_energy","high_voltage_battery_health_capacity","high_voltage_battery_health_resistance","high_voltage_battery_temperature","charging_cable","charging_status","charging_speed","charging_mode","charging_delayed_time","charging_remaining_time","charge_limit","charging_settings_speed","charging_settings_mode","charging_schedule_enabled","charging_schedule_count","high_voltage_battery_state_of_charge","electric_range","fuel_level","fuel_range","door_lock_status","window_lock_status","door_driver_status","window_driver_status","tire_driver_status","door_passenger_status","window_passenger_status","tire_passenger_status","door_rear_left_status","window_rear_left_status","tire_rear_left_status","door_rear_right_status","window_rear_right_status","tire_rear_right_status","door_front_left_status","window_front_left_status","tire_front_left_status","door_front_right_status","window_front_right_status","tire_front_right_status","door_hood_door_status","window_hood_door_status","tire_hood_door_status","door_trunk_status","window_trunk_status","tire_trunk_status","door_trunk_door_status","window_trunk_door_status","tire_trunk_door_status","door_rear_status","window_rear_status","tire_rear_status","door_roof_status","window_roof_status","tire_roof_status","door_sunroof_status","window_sunroof_status","tire_sunroof_status","door_liftgate_status","window_liftgate_status","tire_liftgate_status","preconditioning_program_0_start","preconditioning_program_0_enabled","preconditioning_program_1_start","preconditioning_program_1_enabled","preconditioning_program_2_start","preconditioning_program_2_enabled","preconditioning_program_3_start","preconditioning_program_3_enabled","preconditioning_program_4_start","preconditioning_program_4_enabled","preconditioning_program_5_start","preconditioning_program_5_enabled","preconditioning_program_6_start","preconditioning_program_6_enabled","preconditioning_program_7_start","preconditioning_program_7_enabled","preconditioning_program_8_start","preconditioning_program_8_enabled","preconditioning_program_9_start","preconditioning_program_9_enabled","preconditioning_program_10_start","preconditioning_program_10_enabled","location"]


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

    @property
    def suggested_object_id(self):
        """Keep the registry ID independent of the display language."""
        return self.key

    def __init__(self, coordinator, key, field):
        super().__init__(coordinator)
        self.key = key
        car = coordinator.car
        self._attr_unique_id = f"{car.vin}_{key}"
        self._attr_translation_key = key
        # Compass MY2026 reports RearWindow in both opening groups.
        # Interpret only the door entry as the tailgate, keeping its registry ID.
        if key == "door_rear_window_status" and coordinator.backend == "ssdp":
            model = str(coordinator.metadata.get("model") or "").lower()
            if car.family.upper() == "J4U" or "compass" in model or "compass" in car.family.lower():
                self._attr_translation_key = "jeep_tailgate_status"
        if key not in TRANSLATED_KEYS:
            self._attr_name = field.name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, car.vin)},
            name=car.label,
            manufacturer=car.brand,
            model=coordinator.metadata.get("model") or car.family or None,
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

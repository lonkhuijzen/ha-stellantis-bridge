"""Export the latest vehicle snapshot without account credentials or GPS coordinates."""

from dataclasses import asdict

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

REDACT = {
    "vin", "vehicleId", "customerId", "customer_id", "remote_id",
    "email", "password", "access_token", "refresh_token", "id_token",
    "accessToken", "refreshToken", "idToken", "token", "authorization",
    "Authorization", "client_secret", "clientSecret", "oauth_code",
    "pin", "pin_code", "sms_code", "_links",
    "coordinates", "latitude", "longitude", "lat", "lon", "lng",
}


async def async_get_config_entry_diagnostics(hass, entry):
    """Return the latest cached snapshot for this vehicle."""
    coordinator = entry.runtime_data
    snapshot = coordinator.data
    registry = er.async_get(hass)
    entities = [
        item for item in er.async_entries_for_config_entry(registry, entry.entry_id)
        if item.platform == DOMAIN
    ]
    # Use registry IDs even when the user has renamed or disabled an entity.
    by_key = {(item.domain, item.unique_id): item.entity_id for item in entities}
    return async_redact_data(
        {
            "backend": coordinator.backend,
            "vehicle": {
                "brand": coordinator.car.brand,
                "family": coordinator.car.family,
                "type": coordinator.car.vehicle_type,
            },
            "raw": snapshot.raw,
            "entity_ids": sorted(item.entity_id for item in entities),
            "normalized": {
                key: {
                    **asdict(field),
                    "entity_id": by_key.get((field.platform, f"{coordinator.car.vin}_{key}")),
                    "value": "**REDACTED**" if key == "location" else field.value,
                }
                for key, field in snapshot.fields.items()
            },
        },
        REDACT,
    )


async def async_get_device_diagnostics(hass, entry, device):
    """Return diagnostics for the vehicle represented by this entry."""
    return await async_get_config_entry_diagnostics(hass, entry)

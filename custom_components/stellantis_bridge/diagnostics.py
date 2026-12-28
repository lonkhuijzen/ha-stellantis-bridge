"""Export the latest vehicle snapshot without account credentials or GPS coordinates."""

from dataclasses import asdict

from homeassistant.components.diagnostics import async_redact_data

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
    return async_redact_data(
        {
            "backend": coordinator.backend,
            "vehicle": {
                "brand": coordinator.car.brand,
                "family": coordinator.car.family,
                "type": coordinator.car.vehicle_type,
            },
            "raw": snapshot.raw,
            "normalized": {
                key: (
                    {**asdict(field), "value": "**REDACTED**"}
                    if key == "location"
                    else asdict(field)
                )
                for key, field in snapshot.fields.items()
            },
        },
        REDACT,
    )


async def async_get_device_diagnostics(hass, entry, device):
    """Return diagnostics for the vehicle represented by this entry."""
    return await async_get_config_entry_diagnostics(hass, entry)

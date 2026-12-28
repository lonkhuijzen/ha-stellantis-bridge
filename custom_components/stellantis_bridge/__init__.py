"""Stellantis Bridge."""

import logging
from datetime import timedelta

from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .backends import API_ERRORS, AUTH_ERRORS, BACKENDS, Car
from .const import DOMAIN
from .model import normalize

PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR, Platform.DEVICE_TRACKER)


class VehicleCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=entry.data["interval"]),
        )
        self.car = Car(**entry.data["car"])
        self.backend = entry.data["backend"]

        @callback
        def persist(state):
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, "state": state.to_dict()}
            )

        try:
            self.api = BACKENDS[self.backend](
                async_get_clientsession(hass), entry.data, persist
            )
        except (ValueError, KeyError, *AUTH_ERRORS):
            raise ConfigEntryAuthFailed("Invalid session") from None

    async def _async_update_data(self):
        try:
            raw = await self.api.telemetry(self.car)
            return normalize(self.backend, raw)
        except AUTH_ERRORS:
            raise ConfigEntryAuthFailed("Login required") from None
        except (*API_ERRORS, ValueError, TypeError, KeyError):
            raise UpdateFailed("Telemetry unavailable") from None


async def async_setup_entry(hass, entry):
    # Entries from 0.1.0/0.1.1 stored these app fields alongside personal tokens.
    if entry.data["backend"] == "psa" and {"client_id", "client_secret"}.intersection(
        entry.data
    ):
        data = dict(entry.data)
        data.pop("client_id", None)
        data.pop("client_secret", None)
        hass.config_entries.async_update_entry(entry, data=data)
    coordinator = VehicleCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

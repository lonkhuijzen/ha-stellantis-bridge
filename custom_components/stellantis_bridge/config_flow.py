"""Authorize one car per entry. Never persist passwords or callback URLs."""

from dataclasses import asdict

import aiohttp

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .backends import API_ERRORS, AUTH_ERRORS, BACKENDS, Jeep, Opel
from .const import DOMAIN, INTERVALS
from .metadata import jeep_metadata

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class StellantisFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    _reauth = None
    _space = None

    async def async_step_reconfigure(self, user_input=None):
        self._reauth = self._get_reconfigure_entry()
        self.data = {"backend": self._reauth.data["backend"]}
        return await self._credentials()


    async def async_step_user(self, user_input=None):
        if user_input is None:
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required("backend"): vol.In(
                            {"ssdp": "Jeep 2.0 (SSDP EU)", "psa": "MyOpel (PSA NL)"}
                        )
                    }
                ),
            )
        self.data = {"backend": user_input["backend"]}
        return await self._credentials()

    async def async_step_reauth(self, entry_data):
        self._reauth = self._get_reauth_entry()
        self.data = {"backend": entry_data["backend"]}
        return await self._credentials()

    async def _credentials(self):
        if self.data["backend"] == "ssdp":
            return await self.async_step_ssdp()
        self._opel = Opel(async_get_clientsession(self.hass), self.data)
        self._login = self._opel.api.login_request()
        return await self.async_step_oauth_mode()

    async def async_step_oauth_mode(self, user_input=None):
        if user_input is not None:
            if user_input["manual"]:
                return await self.async_step_callback()
            return await self.async_step_oauth_remote()
        return self.async_show_form(
            step_id="oauth_mode",
            data_schema=vol.Schema({vol.Required("manual", default=False): bool}),
        )

    async def async_step_oauth_remote(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                session = async_get_clientsession(self.hass)
                self._login = self._opel.api.login_request()
                async with session.post(
                    user_input["code_url"],
                    json={"url": self._login.url, "email": user_input["email"],
                          "password": user_input["password"]},
                    timeout=aiohttp.ClientTimeout(total=300),
                ) as response:
                    response.raise_for_status()
                    result = await response.json()
                state = await self._opel.api.exchange_input(self._login, result["code"])
                self.data["state"] = state.to_dict()
                return await self._discover()
            except AUTH_ERRORS:
                errors["base"] = "invalid_auth"
            except (aiohttp.ClientError, TimeoutError, ValueError, KeyError):
                errors["base"] = "cannot_connect"
            except API_ERRORS:
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="oauth_remote",
            data_schema=vol.Schema({
                vol.Required("email"): str,
                vol.Required("password"): SECRET,
                vol.Required("code_url", default="https://homeassistant-stellantis-vehicles-worker.onrender.com"): str,
            }),
            errors=errors,
        )

    async def async_step_ssdp(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                self.data["state"] = await Jeep.login(
                    user_input["email"].strip(), user_input["password"]
                )
                return await self._discover(user_input)
            except AUTH_ERRORS:
                errors["base"] = "invalid_auth"
            except API_ERRORS:
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="ssdp",
            data_schema=vol.Schema(
                {vol.Required("email"): str, vol.Required("password"): SECRET}
            ),
            errors=errors,
        )

    async def async_step_callback(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                state = await self._opel.api.exchange_input(
                    self._login, user_input["oauth_code"]
                )
                self.data["state"] = state.to_dict()
                return await self._discover()
            except AUTH_ERRORS:
                errors["base"] = "invalid_auth"
            except API_ERRORS:
                errors["base"] = "cannot_connect"
            self._login = self._opel.api.login_request()
        return self.async_show_form(
            step_id="callback",
            data_schema=vol.Schema({vol.Required("oauth_code"): SECRET}),
            description_placeholders={"url": self._login.url},
            errors=errors,
        )

    async def _discover(self, credentials=None):
        def save(state):
            self.data["state"] = state.to_dict()

        api = BACKENDS[self.data["backend"]](
            async_get_clientsession(self.hass), self.data, save
        )
        self.cars = {car.vin: car for car in await api.vehicles()}
        if not self.cars:
            return self.async_abort(reason="no_vehicles")
        if credentials:
            self._space = await jeep_metadata(
                async_get_clientsession(self.hass), credentials["email"].strip(),
                credentials["password"], self.cars,
            )
        if self._reauth:
            vin = self._reauth.data["car"]["vin"]
            if vin not in self.cars:
                return self.async_abort(reason="wrong_account")
            if self.source == "reconfigure" and self._space is not None and not self._space.get(vin):
                return self.async_abort(reason="space_unavailable")
            return await self._finish(vin, self._reauth.data["interval"])
        return await self.async_step_vehicle()

    async def async_step_vehicle(self, user_input=None):
        if user_input is not None:
            return await self._finish(user_input["vin"], int(user_input["interval"]))
        return self.async_show_form(
            step_id="vehicle",
            data_schema=vol.Schema(
                {
                    vol.Required("vin", default=next(iter(self.cars))): vol.In(
                        {v: c.label for v, c in self.cars.items()}
                    ),
                    vol.Required(
                        "interval", default=INTERVALS[self.data["backend"]]
                    ): vol.All(vol.Coerce(int), vol.Range(min=60, max=86400)),
                }
            ),
        )

    async def _finish(self, vin, interval):
        car = self.cars[vin]
        if self._space is not None:
            previous = self._reauth.data.get("space", {}) if self._reauth else {}
            self.data["space"] = {**previous, **self._space.get(vin, {})}
        self.data.update(car=asdict(car), interval=interval)
        await self.async_set_unique_id(vin)
        if self._reauth:
            self._abort_if_unique_id_mismatch()
            return self.async_update_reload_and_abort(
                self._reauth, data=self.data,
                reason="reconfigure_successful" if self.source == "reconfigure" else "reauth_successful",
            )
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=car.label, data=self.data)

"""Integration test against real HA Core, with simulated Stellantis network responses."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest
from homeassistant import bootstrap, config_entries, loader
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from stellantis_ssdp import Token

from custom_components.stellantis_bridge.backends import API, Client
from custom_components.stellantis_bridge.const import DOMAIN


@pytest.mark.asyncio
async def test_platforms(tmp_path, monkeypatch):
    hass = HomeAssistant(str(tmp_path))
    loader.async_setup(hass)
    hass.config.skip_pip = True
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    assert await bootstrap.async_load_base_functionality(hass)
    monkeypatch.setattr(
        "homeassistant.helpers.aiohttp_client._async_get_or_create_resolver",
        lambda hass: None,
    )
    await hass.async_start()
    try:

        async def run(backend):
            vin = "TEST" + backend

            async def submit(data):
                return await hass.config_entries.flow.async_configure(
                    result["flow_id"], data
                )

            result = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": "user"}
            )
            assert result["step_id"] == "user"
            result = await submit({"backend": backend})
            if backend == "ssdp":
                assert result["step_id"] == "ssdp"
                result = await submit(
                    {"email": "example@example.invalid", "password": "testing"}
                )
            else:
                assert result["step_id"] == "callback"
                assert set(result["data_schema"].schema) == {"oauth_code"}
                result = await submit(
                    {"oauth_code": "mymopsdk://oauth2redirect/nl?code=fake&state=wrong"}
                )
                assert result["errors"] == {"base": "invalid_auth"}
                result = await submit({"oauth_code": "one-time-example"})
            assert result["step_id"] == "vehicle", result
            result = await submit({"vin": vin, "interval": 300})
            assert result["type"] == "create_entry", result
            entry = result["result"]
            await hass.async_block_till_done()
            assert entry.state == config_entries.ConfigEntryState.LOADED
            assert "password" not in entry.data and "oauth_code" not in entry.data

            def entity(domain, key):
                name = er.async_get(hass).async_get_entity_id(
                    domain, DOMAIN, vin + "_" + key
                )
                assert name, key
                return hass.states.get(name)

            assert entity("sensor", "electric_level").state == "67"
            assert entity("binary_sensor", "moving").state == "off"
            assert entity("binary_sensor", "plugged").state == "on"
            assert (
                entity("sensor", "speed").attributes["createdAt"]
                == "2026-03-01T10:00:00Z"
            )
            assert entity("sensor", "maintenance_days").state == "313"
            assert entity("sensor", "battery_temperature").state not in (
                "unknown",
                "unavailable",
            )
            assert entity("device_tracker", "location").attributes["latitude"] == 52.0
            electric["charging"]["remainingTime"] = "PT2H10M"
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done()
            assert entity("sensor", "remaining_time").state == "PT2H10M"
            del electric["charging"]["remainingTime"]
            await entry.runtime_data.async_refresh()
            assert entity("sensor", "remaining_time").state == "unavailable"
            if backend == "psa":
                assert (
                    "client_id" not in entry.data and "client_secret" not in entry.data
                )
                previous = dict(entry.data)
                hass.config_entries.async_update_entry(
                    entry,
                    data={**previous, "client_id": "legacy", "client_secret": "legacy"},
                )
            assert await hass.config_entries.async_reload(entry.entry_id)
            if backend == "psa":
                assert dict(entry.data) == previous
            await hass.async_block_till_done()
            assert entity("sensor", "electric_level").state == "67"
            if backend == "psa":
                result = await hass.config_entries.flow.async_init(
                    DOMAIN,
                    context={
                        "source": "reauth",
                        "entry_id": entry.entry_id,
                        "unique_id": entry.unique_id,
                    },
                    data=entry.data,
                )
                assert result["step_id"] == "callback"
                state = parse_qs(
                    urlsplit(result["description_placeholders"]["url"]).query
                )["state"][0]
                result = await submit(
                    {
                        "oauth_code": "mymopsdk://oauth2redirect/nl?code=second&state="
                        + state
                    }
                )
                assert result["reason"] == "reauth_successful"
                await hass.async_block_till_done()
                assert entry.state == config_entries.ConfigEntryState.LOADED
                assert not {"client_id", "client_secret"}.intersection(entry.data)
            assert await hass.config_entries.async_unload(entry.entry_id)

        electric = {
            "charging": {"plugged": True},
            "battery": {"temperature": {"average": 23}},
        }
        pos = {"geometry": {"coordinates": [5.0, 52.0]}}
        common = {
            "kinetic": {
                "moving": False,
                "speed": 0.0,
                "createdAt": "2026-03-01T10:00:00Z",
            },
            "battery": {"voltage": 71.5},
            "odometer": {"mileage": 22001.3},
            "maintenance": {
                "daysBeforeMaintenance": 313,
                "mileageBeforeMaintenance": 20740,
            },
            "energies": [
                {"type": "Electric", "level": 67, "extension": {"electric": electric}}
            ],
        }
        token = Token("example", datetime.now(UTC) + timedelta(hours=1), "mock")
        with (
            patch(
                "custom_components.stellantis_bridge.backends.password_login",
                return_value=token,
            ),
            patch.object(API, "list_vehicles", return_value=[{"vin": "TESTssdp"}]),
            patch.object(
                API,
                "get_telemetry",
                return_value={"vehicle": {**common, "location": pos}},
            ),
        ):
            await run("ssdp")

        async def request(self, method, url, **kwargs):
            if method == "POST":
                assert url == "https://idpcvs.opel.com/am/oauth2/access_token"
                assert kwargs["data"]["code"] in ("one-time-example", "second")
                return {
                    "access_token": "fake",
                    "refresh_token": "fake",
                    "expires_in": 3600,
                }
            if url.endswith("/vehicles"):
                return {"_embedded": {"vehicles": [{"id": "id", "vin": "TESTpsa"}]}}
            assert url.endswith("/id/status")
            return {**common, "lastPosition": pos}

        with patch.object(Client, "_request", request):
            await run("psa")
    finally:
        await hass.async_stop(force=True)

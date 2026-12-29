import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.stellantis_bridge import remote
from custom_components.stellantis_bridge.switch import Charging


def make_switch(backend, status="InProgress", time="PT0S"):
    co = MagicMock()
    co.backend = backend
    co.car.vin = "car"
    co.remote_lock = asyncio.Lock()
    co.last_update_success = True
    co.config_entry.data = {"remote_pin": "1234"}
    co.data.fields = {"charging_status": SimpleNamespace(value=status)}
    co.async_refresh = AsyncMock()
    co.hass.async_add_executor_job = AsyncMock()
    co.api.telemetry = AsyncMock(return_value={
        "energy": [{"type": "Electric", "charging": {"nextDelayedTime": time}}]
    })
    api = co.api.api
    api.get_remote_channel_id = AsyncMock(return_value="channel")
    api.send_remote = AsyncMock(return_value={"remoteActionId": "id"})
    api.get_remote = AsyncMock(return_value={"status": "Success"})
    return Charging(co)


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.asyncio
async def test_jeep_charge(on):
    switch = make_switch("ssdp", "Charging" if on else "Paused")
    await (switch.async_turn_on() if on else switch.async_turn_off())
    co = switch.coordinator
    co.api.api.send_remote.assert_awaited_once()
    assert co.api.api.send_remote.await_args.args[2]["action"] == {
        "charging": {"charge": {"deferred": {"start": {"immediate": on}}}}
    }
    co.async_refresh.assert_awaited_once()


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("start,h,m", [("PT0S",0,0), ("PT23H30M",23,30)])
@pytest.mark.asyncio
async def test_opel_charge(on, start, h, m):
    switch = make_switch("psa", "InProgress" if on else "Delayed", start)
    co = switch.coordinator
    with patch.object(remote, "psa", AsyncMock(return_value=[dict(vehicle="car",customer="id")])), \
         patch.object(remote, "access_token", AsyncMock(return_value="token")):
        await (switch.async_turn_on() if on else switch.async_turn_off())
    co.hass.async_add_executor_job.assert_awaited_once_with(
        remote.publish, "car", "id", "token",
        {"type": "immediate" if on else "delayed", "program": {"hour":h,"minute":m}},
        "VehCharge")
    co.async_refresh.assert_awaited_once()


@pytest.mark.parametrize("time", [None, "PT25H", "bad", "PT10H61M", "PT20S"])
@pytest.mark.asyncio
async def test_missing_time(time):
    switch = make_switch("psa", time=time)
    with pytest.raises(HomeAssistantError, match="delayed start time"):
        await switch.async_turn_off()
    switch.coordinator.hass.async_add_executor_job.assert_not_called()


@pytest.mark.parametrize("status,expected", [("InProgress",True),("Charging",True),
    ("Connected",False),("Finished",False),("Deferred",False),("Unknown",None)])
def test_state(status, expected):
    switch = make_switch("ssdp",status)
    assert switch.unique_id == "car_charging"
    assert switch.is_on is expected

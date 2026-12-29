import asyncio
from datetime import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.stellantis_bridge import remote
from custom_components.stellantis_bridge.model import normalize
from custom_components.stellantis_bridge.time import ChargingStart


def make_entity(backend, status="Disconnected"):
    co = MagicMock()
    co.backend = backend
    co.car.vin = "car"
    co.remote_lock = asyncio.Lock()
    co.config_entry.data = {"remote_pin":"1234"}
    co.last_update_success = True
    co.async_refresh = AsyncMock()
    charging = {"status":status, "nextDelayedTime":"PT0S"}
    raw = {"energy":[{"type":"Electric","charging":charging}]}
    if backend == "ssdp":
        raw = {"vehicle":{"energies":[{"type":"Electric","extension":{
            "electric":{"charging":{"schedule":{"unitary":{"start":"PT0S"}}}}}}]}}
    co.data = normalize(backend, raw)
    co.api.telemetry = AsyncMock(return_value=raw)
    return ChargingStart(co)


@pytest.mark.asyncio
@pytest.mark.parametrize("clock,expected", [(time(0),"PT0S"),(time(23,30),"PT23H30M"),
                                              (time(7),"PT7H"),(time(0,5),"PT5M")])
async def test_jeep_clock(clock, expected):
    entity = make_entity("ssdp")
    assert entity.state == "00:00:00"
    with patch.object(remote,"_ssdp",AsyncMock()) as send, patch(
        "custom_components.stellantis_bridge.time.async_call_later"
    ):
        await entity.async_set_value(clock)
        send.assert_awaited_once()
        assert send.await_args.args[1].payload == {
            "charging":{"charge":{"deferred":{"start":{"startTime":expected}}}}}
    entity.coordinator.async_refresh.assert_awaited_once()
    assert entity.native_value == time(0)


@pytest.mark.asyncio
@pytest.mark.parametrize("status,mode",[("InProgress","immediate"),("Delayed","delayed"),
                                         ("Disconnected","delayed")])
async def test_opel_clock(status,mode):
    entity = make_entity("psa",status)
    assert entity.native_value == time(0)
    with patch.object(remote,"_opel",AsyncMock()) as send, patch(
        "custom_components.stellantis_bridge.time.async_call_later"
    ):
        await entity.async_set_value(time(23,30))
        send.assert_awaited_once_with(entity.coordinator,
            {"program":{"hour":23,"minute":30},"type":mode},"VehCharge")
    entity.coordinator.async_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_unknown_status_or_seconds():
    entity = make_entity("psa","Unknown")
    with patch.object(remote,"_opel",AsyncMock()) as send:
        for clock in (time(10,30),time(12,30,1)):
            with pytest.raises(HomeAssistantError):
                await entity.async_set_value(clock)
        send.assert_not_awaited()

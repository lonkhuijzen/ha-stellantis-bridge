import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from custom_components.stellantis_bridge import button, remote


def vehicle(backend):
    co = MagicMock()
    co.backend = backend
    co.remote_lock = asyncio.Lock()
    co.car.vin = "car"
    co.last_update_success = True
    co.config_entry.data = {"remote_pin": "1234"}
    co.async_refresh = AsyncMock()
    co.async_request_refresh = AsyncMock()
    co.api.api.get_remote_channel_id = AsyncMock(return_value="channel")
    co.api.api.send_remote = AsyncMock(return_value={"remoteActionId": "id"})
    co.api.api.get_remote = AsyncMock(return_value={"status": "Success"})
    return co


@pytest.mark.asyncio
async def test_jeep_wakeup():
    co = vehicle("ssdp")
    entity = button.WakeUp(co)
    assert entity.unique_id == "car_wake_up"
    with patch.object(button, "async_call_later") as later:
        await entity.async_press()
        assert later.call_args.args[1] == 15
        await later.call_args.args[2](None)
    co.api.api.send_remote.assert_awaited_once()
    assert co.api.api.send_remote.await_args.args[2]["action"] == {"wakeup": {"action": "Wakeup"}}
    co.async_refresh.assert_awaited_once()
    co.async_request_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_opel_wakeup():
    co = vehicle("psa")
    entity = button.WakeUp(co)
    client = MagicMock()
    client.subscribe.return_value = (0, 1)
    def start():
        ok = SimpleNamespace(is_failure=False)
        client.on_connect(client, None, None, ok, None)
        client.on_subscribe(client, None, 1, [ok], None)
    def send(topic, payload, qos):
        data = json.loads(payload)
        data["return_code"] = "0"
        client.on_message(client, None, SimpleNamespace(payload=json.dumps(data)))
        return MagicMock()
    client.loop_start.side_effect = start
    client.publish.side_effect = send
    co.hass.async_add_executor_job = AsyncMock(side_effect=lambda fn,*args: fn(*args))
    with (patch.object(remote, "psa", AsyncMock(return_value=[{"vehicle":"car","customer":"cid"}])),
          patch.object(remote, "access_token", AsyncMock(return_value="token")),
          patch.object(remote.mqtt, "Client", return_value=client),
          patch.object(button, "async_call_later")):
        await entity.async_press()
    client.publish.assert_called_once()
    topic, payload = client.publish.call_args.args
    assert topic == "psa/RemoteServices/from/cid/cid/VehCharge/state"
    assert json.loads(payload)["req_parameters"] == {"action":"state"}
    co.api.telemetry.assert_not_called()
    co.async_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_busy_or_unconfigured():
    co = vehicle("psa")
    entity = button.WakeUp(co)
    with patch.object(button, "wake_vehicle") as send:
        async with co.remote_lock:
            with pytest.raises(HomeAssistantError):
                await entity.async_press()
        co.config_entry.data.clear()
        assert not entity.available
        with pytest.raises(HomeAssistantError):
            await entity.async_press()
        send.assert_not_called()


@pytest.mark.asyncio
async def test_rejection():
    co = vehicle("ssdp")
    co.api.api.get_remote.return_value = {"status":"Failed","failureCause":"TestRefusal"}
    with pytest.raises(HomeAssistantError, match="TestRefusal"):
        await button.WakeUp(co).async_press()
    co.api.api.send_remote.assert_awaited_once()
    co.async_refresh.assert_not_called()

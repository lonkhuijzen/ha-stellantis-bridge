import asyncio
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from custom_components.stellantis_bridge import remote as r
from custom_components.stellantis_bridge.config_flow import import_opel, StellantisFlow
from custom_components.stellantis_bridge.switch import AirConditioning
from homeassistant.exceptions import HomeAssistantError

PROGRAMS = [
    dict(slot=i, start=t, enabled=True, recurrence="Daily", occurence=dict(day=days))
    for i, t, days in [(1,"PT8H15M",["Mon"]), (2,"PT8H25M",["Tue","Wed","Thu","Fri"])]
]


def coordinator(backend="psa"):
    co = MagicMock()
    co.remote_lock = asyncio.Lock()
    co.backend = backend
    co.car.vin = "car"
    co.config_entry.data = {"remote_pin":"1234"}
    co.last_update_success = True
    co.async_refresh = AsyncMock()
    co.api.telemetry = AsyncMock(return_value={"preconditioning":{"airConditioning":{"programs": PROGRAMS}}})
    co.hass.async_add_executor_job = AsyncMock()
    return co


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled", [True,False])
@pytest.mark.parametrize("backend", ["ssdp","psa"])
async def test_switch(backend,enabled):
    co = coordinator(backend)
    api = co.api.api
    api.get_remote_channel_id = AsyncMock(return_value="channel")
    api.send_remote = AsyncMock(return_value={"remoteActionId":"id"})
    api.get_remote = AsyncMock(return_value={"status":"Success"})
    co.data.fields = {"preconditioning_status": NS(value="Enabled" if enabled else "Disabled")}
    switch = AirConditioning(co)
    assert switch.available
    with patch.object(r, "psa", AsyncMock(return_value=[dict(vehicle="another",customer="bad"),
                      dict(vehicle="car",customer="cust")])),patch.object(r,"access_token",AsyncMock(return_value="token")):
        await (switch.async_turn_on() if enabled else switch.async_turn_off())
    co.async_refresh.assert_awaited_once()
    assert switch.is_on is enabled
    if backend == "ssdp":
        assert api.send_remote.await_args.args[2]["action"] == {"preconditioning":{"airConditioning":{"immediate":enabled}}}
        api.get_remote.assert_awaited_once_with("car","channel","id")
    else:
        func,vin,cid,access,params = co.hass.async_add_executor_job.await_args.args
        assert (func,vin,cid,access)==(r.publish,"car","cust","token")
        assert params["asap"] == ("activate" if enabled else "deactivate")
        assert params["programs"]["program1"] == dict(day=[1,0,0,0,0,0,0],hour=8,minute=15,on=1)
        assert params["programs"]["program2"] == dict(day=[0,1,1,1,1,0,0],hour=8,minute=25,on=1)
        assert params["programs"]["program3"]["on"] == 0


@pytest.mark.parametrize("code",["0","110"])
def test_mqtt(code):
    client = MagicMock()
    client.subscribe.return_value=(0,1)
    def start():
        ok = NS(is_failure=False)
        client.on_connect(client,None,None,ok,None)
        client.on_subscribe(client,None,1,[ok],None)
    client.loop_start.side_effect=start
    def send(topic,body,qos):
        assert topic == "psa/RemoteServices/from/cid/cust/ThermalPrecond"
        data = json.loads(body)
        for obj in [dict(correlation_id="other",return_code="999"),dict(vin="other",return_code="999"),
                    dict(process_code="900"),dict(process_code="901"),dict(process_code="903"),dict(return_code=code)]:
            msg = {"vin":"car","correlation_id":data["correlation_id"],**obj}
            client.on_message(client,None,NS(payload=json.dumps(msg)))
        return MagicMock()
    client.publish.side_effect=send
    with patch.object(r.mqtt,"Client",return_value=client):
        if code=="0":
            r.publish("car","cust","token",{})
        else:
            with pytest.raises(r.RemoteError,match=code):
                r.publish("car","cust","token",{})
    client.disconnect.assert_called_once()


@pytest.mark.asyncio
async def test_no_registration():
    co=coordinator()
    co.config_entry.data={}
    with pytest.raises(HomeAssistantError):
        await AirConditioning(co).async_turn_on()
    co.api.telemetry.assert_not_called()


@pytest.mark.parametrize("air",[{},{"programs":PROGRAMS*2},{"programs":[{**PROGRAMS[0],"start":"invalid"}]}])
def test_bad_schedule(air):
    with pytest.raises(r.RemoteError):
        r.programs(air)


def test_import(tmp_path):
    p=tmp_path/"opel_otp.json"
    p.write_text(json.dumps(dict(device_id="a",alea="b",id="id",sync="5",k0="0",k1="1",sid="sid",secval="secret")))
    s=import_opel(p)
    assert s.activated and s.serial=="a/_/b" and s.lastsync==5
    assert StellantisFlow.async_get_options_flow(None)


@pytest.mark.asyncio
async def test_refresh():
    co=coordinator()
    co.config_entry.data["mqtt_token"]={"refresh_token":"old"}
    with patch.object(r,"psa",AsyncMock(return_value=dict(access_token="fresh",expires_in=899))) as call:
        assert await r.access_token(co)=="fresh"
        assert call.await_args.args[-1]["refresh_token"]=="old"
        assert co.hass.config_entries.async_update_entry.call_args.kwargs["data"]["mqtt_token"]["refresh_token"]=="old"


@pytest.mark.asyncio
@pytest.mark.parametrize("backend", ["ssdp", "psa"])
async def test_options_sms(backend):
    co=coordinator(backend)
    entry=co.config_entry
    entry.runtime_data=co
    entry.options={"high_voltage_battery_correction":False}
    co.api.api.request_sms_code=AsyncMock()
    flow=StellantisFlow.async_get_options_flow(entry)
    flow.hass=co.hass
    flow.handler="test"
    co.hass.config_entries.async_get_known_entry.return_value=entry
    with patch.object(r,"psa",AsyncMock()) as psa,patch.object(r,"enroll",AsyncMock()) as enroll:
        assert (await flow.async_step_init())["step_id"]=="init"
        psa.assert_not_called()
        assert (await flow.async_step_init({"method":"sms"}))["step_id"]=="verify"
        if backend=="psa":
            psa.assert_awaited_once()
        else:
            co.api.api.request_sms_code.assert_awaited_once()
        result=await flow.async_step_verify({"pin":"0000","sms_code":"0123"})
        assert result["data"]==entry.options
        enroll.assert_awaited_once_with(co,"0000","0123")


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("refresh_fails", [True, False])
async def test_ssdp_rejected(enabled, refresh_fails):
    co = coordinator("ssdp")
    api = co.api.api
    api.get_remote_channel_id = AsyncMock(return_value="channel")
    api.send_remote = AsyncMock(return_value={"remoteActionId": "id"})
    api.get_remote = AsyncMock(return_value={
        "status": "Failed", "failureCause": "ExampleRejection", "vin": "private",
    })
    if refresh_fails:
        co.async_refresh.side_effect = TimeoutError()
    switch = AirConditioning(co)
    action = "start" if enabled else "stop"
    with pytest.raises(HomeAssistantError, match=f"{action} failed .*failureCause: ExampleRejection") as err:
        await (switch.async_turn_on() if enabled else switch.async_turn_off())
    assert "private" not in str(err.value)
    co.async_refresh.assert_awaited_once()
    api.send_remote.assert_awaited_once()

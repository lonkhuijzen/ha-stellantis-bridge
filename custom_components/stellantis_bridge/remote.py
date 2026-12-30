"""Remote authorization and commands. No MQTT broker required in HA."""

import asyncio
from datetime import datetime, timezone
import json
import re
import ssl
import threading
import time
from uuid import uuid4

import aiohttp
import paho.mqtt.client as mqtt
from stellantis_ssdp import JEEP_EU
from stellantis_ssdp.inwebo import SoftToken, SoftTokenState
from stellantis_ssdp.remote import charge_now, deferred_charge, preconditioning, remote_result, wakeup

from .stellantis_psa.profiles import MYOPEL_NL

TOKEN_PATH = "/connectedcar/v4/virtualkey/remoteaccess/token"
ASSOCIATIONS = "/applications/cvs/v4/mauv/car-associations"
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class RemoteError(Exception):
    """Only non-sensitive failure descriptions."""


def programs(air):
    """Translate a complete current schedule. Never silently drop a slot."""
    if not isinstance(air.get("programs"), list):
        raise RemoteError("No current climate schedule")
    result = {f"program{i}": dict(day=[0]*7, hour=34, minute=7, on=0)
              for i in range(1, 5)}
    seen = set()
    for p in air["programs"]:
        if p is None:
            continue
        slot = p["slot"]
        days = (p.get("occurence") or p.get("occurrence") or {})["day"]
        m = re.fullmatch(r"PT(?=\d)(?:(\d+)H)?(?:(\d+)M)?(?:0S)?", p["start"])
        if (type(slot) is not int or slot not in range(1, 5) or slot in seen
                or not m or p.get("recurrence") != "Daily"
                or not isinstance(days, list) or set(days) - set(DAYS)
                or not isinstance(p["enabled"], bool)):
            raise RemoteError("Unsupported climate schedule")
        h, minute = int(m[1] or 0), int(m[2] or 0)
        if h > 23 or minute > 59:
            raise RemoteError("Unsupported climate time")
        result[f"program{slot}"] = dict(day=[int(d in days) for d in DAYS],
                                        hour=h, minute=minute, on=int(p["enabled"]))
        seen.add(slot)
    return result


def publish(vin, customer, access, params, service="ThermalPrecond"):
    """One bounded Paho session in an executor. Never replay a command."""
    now = datetime.now(timezone.utc)
    corr = uuid4().hex + now.strftime("%Y%m%d%H%M%S%f")[:-3]
    payload = dict(access_token=access, customer_id=customer, correlation_id=corr,
                   req_date=now.strftime("%Y-%m-%dT%H:%M:%SZ"), vin=vin,
                   req_parameters=params)
    ready, done = threading.Event(), threading.Event()
    outcome = []

    def finish(code):
        if not done.is_set():
            outcome.append(str(code))
            done.set()
            ready.set()

    def connect(client, userdata, flags, reason, properties):
        if reason.is_failure:
            finish("connection refused")
        elif client.subscribe(f"psa/RemoteServices/to/cid/{customer}/#")[0]:
            finish("subscription failed")

    def subscribed(client, userdata, mid, codes, properties):
        if not codes or any(c.is_failure for c in codes):
            finish("subscription refused")
        else:
            ready.set()

    def message(client, userdata, msg):
        try:
            d = json.loads(msg.payload)
        except (ValueError, UnicodeError):
            return
        if not isinstance(d, dict) or d.get("correlation_id") != corr or d.get("vin") != vin:
            return
        if "return_code" in d:
            code = str(d["return_code"])
            if service == "ThermalPrecond" and code.isdecimal() and code != "0":
                # Only expose short textual reasons, never the MQTT message or IDs.
                reason = d.get("reason")
                if (isinstance(reason, str) and re.fullmatch(r"[a-zA-Z][a-zA-Z ._-]{0,119}", reason)
                        and not any(str(v).lower() in reason.lower()
                                    for v in (vin, customer, access, corr) if v)):
                    finish(f"{code} ({reason})")
                    return
            finish(code if code.isdecimal() else "rejected")

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311,
                    reconnect_on_failure=False)
    c.username_pw_set("IMA_OAUTH_ACCESS_TOKEN", access)
    c.tls_set_context(ssl.create_default_context())
    c.on_connect, c.on_subscribe, c.on_message = connect, subscribed, message
    c.on_disconnect = lambda *_: finish("disconnected")
    c.connect("mwa.mpsa.com", 8885, 120)
    try:
        c.loop_start()
        if not ready.wait(25):
            raise RemoteError("MQTT connection timeout")
        if not done.is_set():
            topic = f"psa/RemoteServices/from/cid/{customer}/{service}"
            c.publish(topic, json.dumps(payload), qos=0).wait_for_publish(10)
        if not done.wait(120):
            raise RemoteError("MQTT result unknown")
        if outcome[0] != "0":
            raise RemoteError("MQTT: " + outcome[0])
    finally:
        c.disconnect()
        c.loop_stop()


class Rejected(RemoteError):
    """PSA rejected the remote grant."""


async def psa(api, path, body=None):
    state = await api._session_state()
    headers = {"Authorization": "Bearer " + state.access_token,
               "x-introspect-realm": MYOPEL_NL.realm, "Accept": "application/hal+json",
               "User-Agent": "okhttp/4.8.0", "x-transaction-id": str(uuid4())}
    async with api._session.request(
        "GET" if body is None else "POST", "https://api.groupe-psa.com" + path,
        headers=headers, params={"client_id": api._id, "locale": MYOPEL_NL.locale},
        json=body, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=30)
    ) as response:
        if response.status in (400, 401, 403):
            raise Rejected(f"PSA HTTP {response.status}")
        if response.status not in (200, 202, 204):
            raise RemoteError(f"PSA HTTP {response.status}")
        if path.endswith("/smsCode"):
            return None
        return await response.json(content_type=None)


def save(co, **values):
    entry = co.config_entry
    co.hass.config_entries.async_update_entry(entry, data={**entry.data, **values})


def soft_token(api, state):
    return SoftToken(api._session, state, url=JEEP_EU.inwebo_url,
                     mac_id=JEEP_EU.inwebo_mac_id, timeout=aiohttp.ClientTimeout(total=30))


async def grant(co, pin, soft=None):
    api = co.api.api
    if soft is None:
        soft = soft_token(api, SoftTokenState.from_dict(co.config_entry.data["opel_soft"]))
    try:
        otp = await soft.generate_otp(pin)
    finally:
        save(co, opel_soft=soft.state.to_dict(), mqtt_token={})
    token = await psa(api, TOKEN_PATH, {"grant_type": "password", "password": otp})
    return store_token(co, token)


def store_token(co, token):
    if not token.get("access_token"):
        raise RemoteError("Missing MQTT token")
    save(co, mqtt_token={"access_token": token["access_token"],
                         "refresh_token": token.get("refresh_token"),
                         "expires": time.time() + int(token["expires_in"])})
    return token["access_token"]


async def access_token(co):
    data = co.config_entry.data
    token = data.get("mqtt_token", {})
    if token.get("expires", 0) > time.time() + 60:
        return token["access_token"]
    if token.get("refresh_token"):
        try:
            updated = await psa(co.api.api, TOKEN_PATH, {
                "grant_type": "refresh_token", "refresh_token": token["refresh_token"]})
        except Rejected:
            pass
        else:
            updated.setdefault("refresh_token", token["refresh_token"])
            return store_token(co, updated)
    return await grant(co, data["remote_pin"])


async def enroll(co, pin, code):
    api = co.api.api
    if co.backend == "ssdp":
        await api.enroll(code, pin)
    else:
        state = await api._session_state()
        soft = soft_token(api, SoftTokenState(device_id=state.access_token[:16]))
        await soft.activate(code, pin)
        await grant(co, pin, soft)
    save(co, remote_pin=pin)
    co.async_update_listeners()


async def _ssdp(co, cmd, action):
    api, vin = co.api.api, co.car.vin
    api.pin = co.config_entry.data["remote_pin"]
    channel = await api.get_remote_channel_id(vin)
    reply = await api.send_remote(vin, channel, cmd.body(vin, channel))
    rid = reply.get("remoteActionId")
    if not rid:
        raise RemoteError("No SSDP action ID")
    async with asyncio.timeout(120):
        while True:
            status = await api.get_remote(vin, channel, rid)
            result = remote_result(status, cmd.action)
            if result is True:
                return
            if result is False:
                cause = status.get("failureCause")
                if not isinstance(cause, str) or not re.fullmatch(r"[a-zA-Z0-9_.: -]{1,120}", cause) or vin in cause:
                    cause = "Unrecognized failure code"
                raise RemoteError(f"SSDP {action} failed (failureCause: {cause})")
            await asyncio.sleep(4)


async def _opel_climate(co):
    raw = await co.api.telemetry(co.car)
    climate = raw.get("preconditioning") or raw.get("preconditionning") or {}
    return climate.get("airConditioning") or {}


async def command(co, enabled):
    if co.backend == "ssdp":
        action = "climate start" if enabled else "climate stop"
        return await _ssdp(co, preconditioning(enabled), action)
    air = await _opel_climate(co)
    params = {"asap": "activate" if enabled else "deactivate", "programs": programs(air)}
    await _opel(co, params)


async def wake_vehicle(co):
    if co.backend == "ssdp":
        return await _ssdp(co, wakeup(), "wake-up")
    await _opel(co, {"action": "state"}, "VehCharge/state")


async def _opel(co, params, *service):
    api, vin = co.api.api, co.car.vin
    links = await psa(api, ASSOCIATIONS)
    ids = {x["customer"] for x in links if x.get("vehicle") == vin and x.get("customer")}
    if len(ids) != 1:
        raise RemoteError("No unique MyOpel customer for vehicle")
    access = await access_token(co)
    await co.hass.async_add_executor_job(publish, vin, ids.pop(), access, params, *service)


async def set_charging(co, enabled):
    """Select immediate or deferred charging without choosing a new start time."""
    if co.backend == "ssdp":
        action = "charge start" if enabled else "charge defer"
        return await _ssdp(co, charge_now(enabled), action)

    from .model import obj, rows

    raw = await co.api.telemetry(co.car)
    times = set()
    for source in ("energy", "energies"):
        for item in rows(raw.get(source)):
            if str(item.get("type")).lower() != "electric":
                continue
            electric = obj(obj(item.get("extension")).get("electric"))
            for parent in (item, electric):
                value = obj(parent.get("charging")).get("nextDelayedTime")
                if value is None:
                    continue
                match = re.fullmatch(r"PT(?=\d)(?:(\d{1,2})H)?(?:(\d{1,2})M)?(?:0S)?", str(value))
                if not match:
                    raise RemoteError("No valid MyOpel delayed start time")
                times.add(tuple(map(int, match.groups("0"))))
    if len(times) != 1:
        raise RemoteError("No unambiguous MyOpel delayed start time")
    hour, minute = times.pop()
    if hour > 23 or minute > 59:
        raise RemoteError("No valid MyOpel delayed start time")
    await _opel(co, {
        "program": {"hour": hour, "minute": minute},
        "type": "immediate" if enabled else "delayed",
    }, "VehCharge")


async def set_charging_time(co, value):
    """Update the vehicle clock time without sending a separate charge toggle."""
    if value.second or value.microsecond or value.tzinfo is not None:
        raise RemoteError("Use a vehicle clock time in whole minutes")
    hour, minute = value.hour, value.minute
    if co.backend == "ssdp":
        parts = (f"{hour}H" if hour else "") + (f"{minute}M" if minute else "")
        start = "PT" + (parts or "0S")
        return await _ssdp(co, deferred_charge(start), "set charging time")

    from .model import normalize

    raw = await co.api.telemetry(co.car)
    fields = normalize("psa", raw).fields
    field = fields.get("charging_status")
    status = str(field.value).lower() if field else ""
    if status in {"inprogress", "charging"}:
        mode = "immediate"
    elif status in {"finished", "disconnected", "connected", "stopped", "paused",
                    "pending", "waiting", "delayed", "deferred", "scheduled",
                    "notcharging", "completed", "interrupted"}:
        mode = "delayed"
    else:
        raise RemoteError("Cannot determine current MyOpel charging status")
    await _opel(co, {"program": {"hour": hour, "minute": minute}, "type": mode},
                "VehCharge")


class ClimateScheduleCommand:
    action = "scheduling"

    def __init__(self, items):
        self.items = items

    def body(self, vin, channel):
        return {"label": "scheduling", "action": {"preconditioning": {
            "airConditioning": {"programs": self.items}}}}


async def set_raw_climate_schedule(co, items):
    """Send explicitly supplied SSDP climate programs for diagnostics."""
    if co.backend != "ssdp":
        raise RemoteError("Raw climate schedule requires SSDP")
    await _ssdp(co, ClimateScheduleCommand(items), "climate schedule")


async def set_climate_control_schedule(co, items):
    """Write a complete normalized schedule without changing immediate climate."""
    field = co.data.fields.get("climate_control_schedule")
    current = field.attributes.get("programs") if field else None
    if not isinstance(current, list) or not isinstance(items, list):
        raise RemoteError("No complete climate schedule")
    seen = set()
    converted = []
    for item in items:
        if not isinstance(item, dict):
            raise RemoteError("Invalid climate program")
        slot, enabled, start, days = (item.get(k) for k in ("slot", "enabled", "start", "days"))
        if (type(slot) is not int or slot not in range(1, 5) or slot in seen or not isinstance(enabled, bool)
                or not isinstance(start, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", start)
                or not isinstance(days, list) or any(d not in DAYS for d in days)
                or len(set(days)) != len(days) or (enabled and not days)):
            raise RemoteError("Invalid climate program")
        seen.add(slot)
        h, m = map(int, start.split(":"))
        duration = "PT" + ((f"{h}H" if h else "") + (f"{m}M" if m else "") or "0S")
        converted.append({"slot": slot, "enabled": enabled, "start": duration,
                          "occurrence": {"day": days}})
    if co.backend == "ssdp" and not {p["slot"] for p in current}.issubset(seen):
        raise RemoteError("Deleting climate programs is not supported by SSDP")
    if items == current:
        return
    if co.backend == "ssdp":
        await _ssdp(co, ClimateScheduleCommand(converted), "climate schedule")
    elif co.backend == "psa":
        for item in converted:
            item["recurrence"] = "Daily"
            if item["start"] == "PT0S":
                item["start"] = "PT0H0M"
        # ThermalPrecond carries the immediate setting alongside the timers.
        # Read it from the car, independent of each timer's enabled flag.
        air = await _opel_climate(co)
        requested = programs({"programs": converted})
        if requested == programs(air):
            return
        if {p["slot"] for p in current} != {p["slot"] for p in air["programs"] if p is not None}:
            raise RemoteError("MyOpel climate slots changed, refresh the schedule")
        status = str(air.get("status")).lower()
        if status in ("enabled", "active", "inprogress", "running", "activated"):
            asap = "activate"
        elif status in ("disabled", "inactive", "stopped", "finished", "scheduled", "deactivated"):
            asap = "deactivate"
        else:
            raise RemoteError("Cannot determine current MyOpel climate status")
        await _opel(co, {"asap": asap, "programs": requested})
    else:
        raise RemoteError("Unsupported climate backend")


class VehicleRemoteCommand:
    def __init__(self, action, state, component=None):
        self.action = action
        self.state = state
        self.component = component

    def body(self, vin, channel):
        data = {"state": self.state}
        if self.component is not None:
            data["component"] = self.component
        return {"label": self.action, "action": {self.action: data}}


async def set_vehicle_remote(co, action, enabled):
    """Send an explicit SSDP vehicle command."""
    if co.backend != "ssdp":
        raise RemoteError("Unsupported remote backend")
    if action == "locking":
        cmd = VehicleRemoteCommand(action, "Locked" if enabled else "Unlocked", "Door")
    elif action in ("lights", "horn"):
        cmd = VehicleRemoteCommand(action, "Activated" if enabled else "Unactivated")
    else:
        raise RemoteError("Unsupported vehicle command")
    await _ssdp(co, cmd, action)

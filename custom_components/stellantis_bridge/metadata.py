"""Small, VIN-scoped subset of the vehicle catalogues. Never cache raw responses."""

import asyncio
import logging
from urllib.parse import quote, urlsplit

import aiohttp
from py_uconnect.auth import GIGYA_PARAMS, JWT_FIELDS, _exchange_token, _gigya
from py_uconnect.brands import JEEP_EU

from .stellantis_psa.profiles import MYOPEL_NL

_LOGGER = logging.getLogger(__name__)
PSA = "https://api.groupe-psa.com/applications/cvs/v4"
SPACE = "https://api-web.space.awsmpsa.com"
MEDIA = "media.space.awsmpsa.com"
OPEL = "visual3d-secure.opel-vauxhall.com"


def picture(url, host):
    if isinstance(url, str):
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.netloc == host:
            return url
    return None


def jeep_profile(detail, association, vin):
    info = detail.get("vehicleInfo") or {}
    result = {}
    if info.get("vin") == vin:
        result.update(
            model=info.get("shortLabel"),
            visual=picture(info.get("visual"), MEDIA),
            platform=info.get("sdp"),
            charging_connector=", ".join(
                p["name"] for p in info.get("plugTypes") or [] if p.get("name")
            ),
        )
        features = detail.get("featureCodes")
        if isinstance(features, list):
            enabled = [f for f in features if f.get("status") == "enable" and f.get("code")]
            result["supported_features"] = sorted({f["code"] for f in enabled})
            for f in enabled:
                engine = (f.get("config") or {}).get("engine")
                if f["code"] in ("VEHICLE_INFO", "CHARGE_STATUS") and engine:
                    result["motorization"] = engine
                    break
    car = association.get("success") or {}
    if car.get("vin") == vin:
        link = car.get("carAssociation") or {}
        result.update(
            model=result.get("model") or car.get("short_label"),
            visual=result.get("visual") or picture(car.get("visual"), MEDIA),
            association_status=link.get("car_association_status"),
            association_level=link.get("car_association_level"),
            association_method=", ".join(link.get("validated_checks") or []),
        )
        if not result.get("motorization") and "HYBRID" in (car.get("types") or []):
            result["motorization"] = "Hybrid"
    return {k: v for k, v in result.items() if v or v == []}


def opel_profile(vehicles, rights, associations, vin):
    result = {}
    for car in vehicles:
        if car.get("vin") == vin:
            for url in car.get("pictures") or []:
                if picture(url, OPEL):
                    result["visual"] = url
                    break
            if car.get("motorization"):
                result["motorization"] = car["motorization"]
            break
    if rights.get("vin") == vin and isinstance(rights.get("services"), dict):
        result["supported_services"] = sorted({
            item["code"] for services in rights["services"].values()
            for item in services if item.get("code")
        })
    links = [a for a in associations if a.get("vehicle") == vin]
    if links:
        latest = max(links, key=lambda a: a.get("modify_timestamp") or "")
        if latest.get("car_association_status"):
            result["association_status"] = latest["car_association_status"]
        if latest.get("validated_checks"):
            result["association_method"] = ", ".join(latest["validated_checks"])
    return result


async def _read(session, url, params, headers, expected=dict):
    try:
        async with session.get(url, params=params, headers=headers,
                               allow_redirects=False, timeout=aiohttp.ClientTimeout(total=8)) as response:
            if response.status == 200:
                data = await response.json(content_type=None)
                if isinstance(data, expected):
                    return data
            _LOGGER.debug("Optional catalogue response unusable (HTTP %s)", response.status)
    except (aiohttp.ClientError, TimeoutError, ValueError):
        _LOGGER.debug("Optional catalogue unavailable")
    return expected()


async def opel_metadata(session, api, entry):
    vin = entry.data["car"]["vin"]
    try:
        async with asyncio.timeout(10):
            vehicles = await api.list_vehicles()
    except Exception:
        _LOGGER.debug("Opel vehicle list unavailable")
        vehicles = []
    params = {"client_id": MYOPEL_NL.client_id, "locale": MYOPEL_NL.locale}
    headers = {
        "Authorization": "Bearer " + entry.data["state"]["access_token"],
        "x-introspect-realm": MYOPEL_NL.realm,
        "User-Agent": "okhttp/4.8.0",
    }
    rights, links = await asyncio.gather(
        _read(session, PSA + "/rights/vehicle/" + quote(vin, safe=""), params,
              {**headers, "Accept": "application/json"}),
        _read(session, PSA + "/mauv/car-associations", params,
              {**headers, "Accept": "application/hal+json", "x-transaction-id": "1234"}, list),
    )
    return opel_profile(vehicles, rights, links, vin)


async def jeep_metadata(session, email, password, vins):
    """Reuse the verified Gigya/Cognito exchange only during sign-in."""
    try:
        async with asyncio.timeout(30):
            return await _space(session, email, password, vins)
    except Exception as err:
        # The authentication library may embed sensitive URLs in exceptions.
        _LOGGER.warning("Jeep SPACE unavailable (%s)", type(err).__name__)
        return {}


async def _space(session, email, password, vins):
    timeout = aiohttp.ClientTimeout(total=8)
    cookies = {}
    key = JEEP_EU.login_api_key
    await _gigya(session, JEEP_EU, "GET", "accounts.webSdkBootstrap",
                 {"apiKey": key}, timeout, cookies)
    login = await _gigya(session, JEEP_EU, "POST", "accounts.login", {
        **GIGYA_PARAMS, "APIKey": key, "loginID": email, "password": password,
        "sessionExpiration": 300, "include": "profile,data,emails,subscriptions,preferences",
    }, timeout, cookies)
    jwt = await _gigya(session, JEEP_EU, "POST", "accounts.getJWT", {
        **GIGYA_PARAMS, "APIKey": key, "fields": JWT_FIELDS,
        "login_token": login["sessionInfo"]["login_token"],
    }, timeout, cookies)
    _, token = await _exchange_token(session, JEEP_EU, jwt["id_token"], timeout)
    headers = {"token": token, "type": "COGNITO", "Accept": "application/json",
               "Origin": "https://myuconnect.jeep.com", "Referer": "https://myuconnect.jeep.com/"}
    params = {"brand": "JE", "country": "NL", "language": "nl", "source": "APP", "os": "and"}

    async def fetch(vin):
        detail, link = await asyncio.gather(*(
            _read(session, SPACE + path + quote(vin, safe=""), params, headers)
            for path in ("/me/v3/vehicles/", "/car/v1/vehicle/")
        ))
        return vin, jeep_profile(detail, link, vin)

    return dict(await asyncio.gather(*(fetch(vin) for vin in vins)))

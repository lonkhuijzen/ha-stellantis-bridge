"""MyOpel NL OAuth and telemetry. The caller owns the aiohttp session."""

from __future__ import annotations

import asyncio
import base64
import math
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field, asdict
from urllib.parse import parse_qs, quote, urlencode, urlsplit

import aiohttp

AUTH = "https://idpcvs.opel.com/am/oauth2"
REDIRECT = "mymopsdk://oauth2redirect/nl"
VEHICLES = "https://api.groupe-psa.com/connectedcar/v4/user/vehicles"


class PSAError(Exception):
    """Connection or protocol error, with no response body or credentials."""


class AuthError(PSAError):
    """A fresh login is required."""


@dataclass(frozen=True)
class Login:
    url: str = field(repr=False)
    state: str = field(repr=False)

    def code(self, callback: str) -> str:
        value = callback.strip()
        try:
            url = urlsplit(value)
            query = parse_qs(url.query, keep_blank_values=True)
        except ValueError:
            raise AuthError("Invalid callback") from None
        codes = query.get("code", [])
        if (
            value.partition("?")[0] != REDIRECT
            or url.fragment
            or "error" in query
            or query.get("state") != [self.state]
            or len(codes) != 1
            or not codes[0]
        ):
            raise AuthError("Invalid callback")
        return codes[0]


@dataclass(frozen=True)
class SessionState:
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    expires_at: float

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> SessionState:
        try:
            state = cls(
                data["access_token"],
                data["refresh_token"],
                float(data.get("expires_at", 0)),
            )
            if not all(
                isinstance(s, str) and s
                for s in (state.access_token, state.refresh_token)
            ) or not math.isfinite(state.expires_at):
                raise ValueError
            return state
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            raise AuthError("Invalid stored session") from None


class Client:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        client_id: str,
        client_secret: str,
        state: SessionState | None = None,
        *,
        on_state_change: Callable[[SessionState], None] | None = None,
    ):
        self._session = session
        self._id = client_id.strip()
        self._secret = client_secret.strip()
        if not self._id or not self._secret:
            raise AuthError("Missing OAuth client credentials")
        self.state = state
        self._save = on_state_change
        self._lock = asyncio.Lock()

    def login_request(self) -> Login:
        state = secrets.token_urlsafe(24)
        params = dict(
            client_id=self._id,
            response_type="code",
            redirect_uri=REDIRECT,
            scope="openid profile email",
            locale="nl-NL",
            state=state,
        )
        return Login(AUTH + "/authorize?" + urlencode(params), state)

    async def exchange_callback(self, login: Login, callback: str) -> SessionState:
        code = login.code(callback)
        async with self._lock:
            return await self._exchange(
                dict(grant_type="authorization_code", code=code, redirect_uri=REDIRECT)
            )

    async def _request(self, method, url, **kwargs):
        try:
            async with self._session.request(
                method,
                url,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=30),
                **kwargs,
            ) as result:
                if result.status in (401, 403) or (
                    method == "POST" and result.status == 400
                ):
                    raise AuthError("Authorization rejected")
                if result.status != 200:
                    raise PSAError(f"PSA HTTP {result.status}")
                data = await result.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError):
            raise PSAError("PSA connection or decoding failure") from None
        if not isinstance(data, dict):
            raise PSAError("Expected a JSON object")
        return data

    async def _exchange(self, form: dict) -> SessionState:
        key = base64.b64encode(f"{self._id}:{self._secret}".encode()).decode()
        data = await self._request(
            "POST",
            AUTH + "/access_token",
            data=form,
            headers={"Authorization": "Basic " + key},
        )
        try:
            ttl = float(data.get("expires_in", 0))
            if not math.isfinite(ttl) or ttl < 0:
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            raise PSAError("Invalid expires_in") from None
        state = SessionState.from_dict(
            dict(
                access_token=data.get("access_token"),
                refresh_token=data.get("refresh_token") or form.get("refresh_token"),
                expires_at=time.time() + ttl,
            )
        )
        self.state = state
        if self._save:
            self._save(state)
        return state

    async def _session_state(self, rejected=None) -> SessionState:
        async with self._lock:
            state = self.state
            if not state:
                raise AuthError("Login required")
            if rejected is not None and state is not rejected:
                return state
            if state is rejected or time.time() + 60 >= state.expires_at:
                return await self._exchange(
                    dict(grant_type="refresh_token", refresh_token=state.refresh_token)
                )
            return state

    async def _get(self, url: str) -> dict:
        state = await self._session_state()
        for attempt in range(2):
            try:
                return await self._request(
                    "GET",
                    url,
                    params={"client_id": self._id, "locale": "nl-NL"},
                    headers={
                        "Authorization": "Bearer " + state.access_token,
                        "x-introspect-realm": "clientsB2COpel",
                        "Accept": "application/hal+json",
                        "User-Agent": "okhttp/4.8.0",
                    },
                )
            except AuthError:
                if attempt:
                    raise
                state = await self._session_state(state)
        raise AuthError("Login required")

    async def list_vehicles(self) -> list[dict]:
        raw = await self._get(VEHICLES)
        embedded = raw.get("_embedded")
        items = embedded.get("vehicles") if isinstance(embedded, dict) else None
        if not isinstance(items, list) or any(
            not isinstance(i, dict) or not i.get("vin") or not i.get("id")
            for i in items
        ):
            raise PSAError("Invalid vehicle list")
        return items

    async def get_telemetry(self, vehicle_id: str) -> dict:
        if not vehicle_id or vehicle_id in (".", ".."):
            raise PSAError("Invalid vehicle identifier")
        return await self._get(VEHICLES + "/" + quote(vehicle_id, safe="") + "/status")

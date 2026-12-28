"""Only the two API boundaries depend on the respective clients."""

from __future__ import annotations

from dataclasses import dataclass

from stellantis_ssdp import (
    API,
    JEEP_EU,
    AuthenticationError,
    SSDPError,
    State,
    password_login,
)

try:
    from .stellantis_psa import AuthError, Client, PSAError, SessionState
except ModuleNotFoundError as err:
    if err.name != __package__ + ".stellantis_psa":
        raise
    from stellantis_psa import AuthError, Client, PSAError, SessionState

AUTH_ERRORS = (AuthenticationError, AuthError)
API_ERRORS = (SSDPError, PSAError, TimeoutError)


@dataclass(frozen=True)
class Car:
    vin: str
    remote_id: str
    brand: str
    family: str

    @property
    def label(self):
        return f"{self.brand} {self.vin[-6:]}"


class Jeep:
    @staticmethod
    async def login(email, password):
        token = await password_login(JEEP_EU, email, password)
        return State(token=token).to_dict()

    def __init__(self, session, data, save=None):
        self.api = API(
            JEEP_EU,
            State.from_dict(data["state"]),
            session=session,
            on_state_change=save,
        )

    async def vehicles(self):
        return [
            Car(
                v["vin"],
                v["vin"],
                v.get("brandCode") or v.get("brand") or "Jeep",
                v.get("familyCode") or v.get("family") or "",
            )
            for v in await self.api.list_vehicles()
            if v.get("vin")
        ]

    async def telemetry(self, car):
        return await self.api.get_telemetry(car.remote_id)


class Opel:
    def __init__(self, session, data, save=None):
        state = SessionState.from_dict(data["state"]) if "state" in data else None
        self.api = Client(
            session,
            data["client_id"],
            data["client_secret"],
            state,
            on_state_change=save,
        )

    async def vehicles(self):
        return [
            Car(v["vin"], v["id"], v.get("brand") or "Opel", v.get("label") or "")
            for v in await self.api.list_vehicles()
        ]

    async def telemetry(self, car):
        return await self.api.get_telemetry(car.remote_id)


BACKENDS = {"ssdp": Jeep, "psa": Opel}

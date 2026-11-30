"""Provider abstractions for Geocoding, Maps, Garage Directory & Roadside Assistance."""

from __future__ import annotations

import hashlib
import hmac
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings
from app.core.rate_limit import rate_limiter


@dataclass(frozen=True)
class GeocodedPoint:
    latitude: float
    longitude: float
    display_label: str
    source: str


class GeocodingProvider(ABC):
    @abstractmethod
    async def geocode_postal_or_query(self, query: str) -> GeocodedPoint | None: ...


class UnavailableGeocodingProvider(GeocodingProvider):
    """Honest fallback when no external geocoding provider is configured."""

    async def geocode_postal_or_query(self, query: str) -> GeocodedPoint | None:  # noqa: ARG002
        return None


class NominatimGeocodingProvider(GeocodingProvider):
    """Bounded OpenStreetMap Nominatim geocoder (strict rate limit + User-Agent)."""

    def __init__(self, user_agent: str) -> None:
        self.user_agent = user_agent

    async def geocode_postal_or_query(self, query: str) -> GeocodedPoint | None:
        q = query.strip()[:120]
        if not q:
            return None
        # Respect Nominatim usage policy: bounded 1 req/sec global bucket & graceful outage fallback (P7-AUD-04)
        try:
            rate_limiter.check_and_consume("geocoding:nominatim", limit=1, window_seconds=1)
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={"q": q, "format": "jsonv2", "limit": 1, "countrycodes": "in"},
                    headers={"User-Agent": self.user_agent},
                )
                if resp.status_code != 200:
                    return None
                items = resp.json()
                if not isinstance(items, list) or not items:
                    return None
                first = items[0]
                return GeocodedPoint(
                    latitude=float(first["lat"]),
                    longitude=float(first["lon"]),
                    display_label=str(first.get("display_name") or q)[:200],
                    source="openstreetmap_nominatim",
                )
        except Exception:
            return None


def build_geocoding_provider(settings: Settings) -> GeocodingProvider:
    if settings.geocoding_provider_mode == "nominatim":
        return NominatimGeocodingProvider(settings.geocoding_user_agent)
    return UnavailableGeocodingProvider()


@dataclass(frozen=True)
class MapConfiguration:
    available: bool
    provider: str
    tile_url_template: str | None
    attribution: str | None


def get_map_configuration(settings: Settings) -> MapConfiguration:
    if settings.map_tile_provider_mode == "openstreetmap":
        return MapConfiguration(
            available=True,
            provider="openstreetmap",
            tile_url_template="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            attribution="© OpenStreetMap contributors",
        )
    return MapConfiguration(
        available=False,
        provider="unavailable",
        tile_url_template=None,
        attribution=None,
    )


@dataclass(frozen=True)
class RoadsideDispatchResult:
    dispatched: bool
    request_status: str
    provider_reference: str | None
    provider_name: str | None
    message: str


class RoadsideAssistanceProvider(ABC):
    @property
    @abstractmethod
    def mode(self) -> str: ...

    @property
    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def get_supported_services(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def submit_dispatch(
        self,
        *,
        public_reference: str,
        assistance_type: str,
        location_address: str,
    ) -> RoadsideDispatchResult: ...


class UnavailableRoadsideProvider(RoadsideAssistanceProvider):
    """Default honest provider when no external RSA dispatch partner is configured.

    Persists genuine customer requests in `pending_dispatch` so internal ops can act,
    without fabricating a driver, vehicle, or ETA.
    """

    @property
    def mode(self) -> str:
        return "unavailable"

    @property
    def available(self) -> bool:
        return False

    def get_supported_services(self) -> list[dict[str, Any]]:
        return [
            {
                "service_type": "towing",
                "display_name": "Vehicle Towing",
                "description": "Flatbed or wheel-lift towing to the nearest verified garage.",
                "live_dispatch_available": False,
            },
            {
                "service_type": "battery",
                "display_name": "Battery Assistance",
                "description": "Jump-start or battery inspection by a qualified technician.",
                "live_dispatch_available": False,
            },
            {
                "service_type": "minor_repair",
                "display_name": "Minor Roadside Repair",
                "description": "Flat tyre assistance or minor mechanical immobilization support.",
                "live_dispatch_available": False,
            },
        ]

    async def submit_dispatch(
        self,
        *,
        public_reference: str,  # noqa: ARG002
        assistance_type: str,  # noqa: ARG002
        location_address: str,  # noqa: ARG002
    ) -> RoadsideDispatchResult:
        return RoadsideDispatchResult(
            dispatched=False,
            request_status="pending_dispatch",
            provider_reference=None,
            provider_name=None,
            message="Request recorded and queued for operations review. Live roadside partner dispatch is not currently connected.",
        )


def build_roadside_provider(settings: Settings) -> RoadsideAssistanceProvider:
    # Live partner adapters are added here once contracted; default is honest unavailable.
    _ = settings
    return UnavailableRoadsideProvider()


def verify_provider_hmac(raw_body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())

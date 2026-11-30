"""OSRM Routing Service with bounded TTL caching and configuration guards."""

import time
from typing import TypeVar

from fastapi import status
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.modules.location.osrm_provider import OsrmProvider, validate_lon_lat
from app.modules.location.schemas import (
    NearestRoadResponse,
    RouteLookupResponse,
    RouteMatrixRequest,
    RouteMatrixResponse,
)
from app.modules.location.service import get_shared_location_http_client

T = TypeVar("T", bound=BaseModel)


class _OsrmTtlCache:
    def __init__(self, max_entries: int = 1000) -> None:
        self._max_entries = max_entries
        self._store: dict[str, tuple[BaseModel, float]] = {}

    def get(self, key: str, model_cls: type[T]) -> T | None:
        item = self._store.get(key)
        if item is None:
            return None
        val, expires_at = item
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None
        if isinstance(val, model_cls):
            return val.model_copy(update={"cached": True})
        return None

    def set(self, key: str, val: BaseModel, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        if len(self._store) >= self._max_entries:
            oldest = next(iter(self._store), None)
            if oldest is not None:
                self._store.pop(oldest, None)
        self._store[key] = (val.model_copy(update={"cached": False}), time.monotonic() + ttl_seconds)

    def clear(self) -> None:
        self._store.clear()


osrm_cache = _OsrmTtlCache()


class RoutingService:
    def __init__(self, *, provider: OsrmProvider | None = None) -> None:
        self.settings = get_settings()
        if provider is not None:
            self.provider = provider
        else:
            self.provider = OsrmProvider(
                base_url=self.settings.osrm_base_url,
                profile=self.settings.osrm_profile,
                protocol_version=self.settings.osrm_protocol_version,
                http_client=get_shared_location_http_client(),
                timeout_seconds=self.settings.osrm_timeout_seconds,
                max_rps=self.settings.osrm_max_requests_per_second,
            )

    def _ensure_enabled(self, flag: bool, feature_name: str) -> None:
        if not self.settings.osrm_enabled or not flag:
            raise AppError(
                "OSRM_DISABLED",
                f"OSRM {feature_name} service is currently disabled.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    async def get_route(
        self,
        *,
        origin_lon: float,
        origin_lat: float,
        dest_lon: float,
        dest_lat: float,
        alternatives: bool = False,
        steps: bool = False,
    ) -> RouteLookupResponse:
        self._ensure_enabled(self.settings.osrm_enable_route, "route")
        olon, olat = validate_lon_lat(origin_lon, origin_lat)
        dlon, dlat = validate_lon_lat(dest_lon, dest_lat)
        cache_key = f"route:{olon},{olat}:{dlon},{dlat}:{alternatives}:{steps}"
        cached = osrm_cache.get(cache_key, RouteLookupResponse)
        if cached is not None:
            return cached

        res = await self.provider.route(
            origin_lon=olon,
            origin_lat=olat,
            dest_lon=dlon,
            dest_lat=dlat,
            alternatives=alternatives,
            steps=steps,
        )
        osrm_cache.set(cache_key, res, self.settings.osrm_cache_ttl_seconds)
        return res

    async def get_nearest_road(
        self,
        *,
        lon: float,
        lat: float,
        number: int = 1,
    ) -> NearestRoadResponse:
        self._ensure_enabled(self.settings.osrm_enable_nearest, "nearest")
        nlon, nlat = validate_lon_lat(lon, lat)
        cache_key = f"nearest:{nlon},{nlat}:{number}"
        cached = osrm_cache.get(cache_key, NearestRoadResponse)
        if cached is not None:
            return cached

        res = await self.provider.nearest(lon=nlon, lat=nlat, number=number)
        osrm_cache.set(cache_key, res, self.settings.osrm_cache_ttl_seconds)
        return res

    async def get_route_matrix(self, payload: RouteMatrixRequest) -> RouteMatrixResponse:
        self._ensure_enabled(self.settings.osrm_enable_table, "table")
        if len(payload.destinations) > self.settings.osrm_max_locations:
            raise AppError(
                "OSRM_TOO_MANY_DESTINATIONS",
                f"Maximum {self.settings.osrm_max_locations} destinations allowed per matrix request.",
                status.HTTP_400_BAD_REQUEST,
            )
        olon, olat = validate_lon_lat(payload.origin.lon, payload.origin.lat)
        dest_sig = ";".join(
            f"{d.garage_id}:{round(d.lon, 5)},{round(d.lat, 5)}"
            for d in payload.destinations
        )
        cache_key = f"table:{olon},{olat}:{dest_sig}"
        cached = osrm_cache.get(cache_key, RouteMatrixResponse)
        if cached is not None:
            return cached

        res = await self.provider.table(
            origin=payload.origin,
            destinations=payload.destinations,
        )
        osrm_cache.set(cache_key, res, self.settings.osrm_cache_ttl_seconds)
        return res

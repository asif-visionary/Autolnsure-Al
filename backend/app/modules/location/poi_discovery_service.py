"""Overpass POI Discovery Service with bounded TTL caching."""

import time

from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.modules.location.osrm_provider import validate_lon_lat
from app.modules.location.overpass_provider import (
    OverpassProvider,
    parse_and_validate_categories,
)
from app.modules.location.schemas import NearbyServicesResponse
from app.modules.location.service import get_shared_location_http_client


class _OverpassCache:
    def __init__(self, max_entries: int = 500) -> None:
        self._max_entries = max_entries
        self._store: dict[str, tuple[NearbyServicesResponse, float]] = {}

    def get(self, key: str) -> NearbyServicesResponse | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        val, expires_at = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None
        return val.model_copy(update={"cached": True})

    def set(self, key: str, val: NearbyServicesResponse, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        if len(self._store) >= self._max_entries:
            oldest = next(iter(self._store), None)
            if oldest is not None:
                self._store.pop(oldest, None)
        self._store[key] = (val.model_copy(update={"cached": False}), time.monotonic() + ttl_seconds)

    def clear(self) -> None:
        self._store.clear()


overpass_cache = _OverpassCache()


class PoiDiscoveryService:
    def __init__(self, *, provider: OverpassProvider | None = None) -> None:
        self.settings = get_settings()
        if provider is not None:
            self.provider = provider
        else:
            self.provider = OverpassProvider(
                base_url=self.settings.overpass_base_url,
                http_client=get_shared_location_http_client(),
                user_agent=self.settings.overpass_user_agent,
                timeout_seconds=self.settings.overpass_timeout_seconds,
                max_parallel_requests=self.settings.overpass_max_parallel_requests,
            )

    async def discover_nearby_services(
        self,
        *,
        latitude: float,
        longitude: float,
        radius: int | None = None,
        categories: list[str] | None = None,
        limit: int = 25,
    ) -> NearbyServicesResponse:
        if not self.settings.overpass_enabled:
            raise AppError(
                "OVERPASS_DISABLED",
                "OpenStreetMap Overpass discovery is currently disabled.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        nlon, nlat = validate_lon_lat(longitude, latitude)
        effective_radius = radius if radius is not None else self.settings.overpass_search_default_radius
        if not (100 <= effective_radius <= self.settings.overpass_search_max_radius):
            raise AppError(
                "INVALID_RADIUS",
                f"Search radius must be between 100 and {self.settings.overpass_search_max_radius} metres.",
                status.HTTP_400_BAD_REQUEST,
            )

        effective_limit = max(1, min(limit, self.settings.overpass_max_results))
        parsed_cats = parse_and_validate_categories(categories)
        cache_key = (
            f"overpass:{round(nlat, 4)},{round(nlon, 4)}:{effective_radius}:"
            f"{','.join(sorted(parsed_cats))}:{effective_limit}"
        )
        cached = overpass_cache.get(cache_key)
        if cached is not None:
            return cached

        res = await self.provider.search_nearby(
            latitude=nlat,
            longitude=nlon,
            radius_metres=effective_radius,
            categories=parsed_cats,
            limit=effective_limit,
        )
        overpass_cache.set(cache_key, res, self.settings.overpass_cache_ttl_seconds)
        return res

"""Overpass API client, safe Overpass QL query builder, and OSM element normalizer."""

import asyncio
import math
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import status

from app.core.exceptions import AppError
from app.modules.location.osrm_provider import validate_lon_lat
from app.modules.location.schemas import (
    NearbyPoiFacility,
    NearbyServicesResponse,
    PoiAddressInfo,
    PoiContactInfo,
)

SUPPORTED_POI_CATEGORIES: dict[str, tuple[str, str]] = {
    "car_repair": ("shop", "car_repair"),
    "motorcycle_repair": ("shop", "motorcycle_repair"),
    "tyres": ("shop", "tyres"),
    "vehicle_inspection": ("amenity", "vehicle_inspection"),
    "car_parts": ("shop", "car_parts"),
}


def haversine_metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def parse_and_validate_categories(raw_categories: list[str] | None) -> list[str]:
    if not raw_categories:
        return ["car_repair"]
    parsed: list[str] = []
    for entry in raw_categories:
        for part in entry.split(","):
            cat = part.strip().lower()
            if not cat:
                continue
            if cat not in SUPPORTED_POI_CATEGORIES:
                raise AppError(
                    "INVALID_POI_CATEGORY",
                    f"Unsupported category '{cat}'. Allowed: {', '.join(sorted(SUPPORTED_POI_CATEGORIES))}.",
                    status.HTTP_400_BAD_REQUEST,
                )
            if cat not in parsed:
                parsed.append(cat)
    return parsed or ["car_repair"]


def build_overpass_query(
    *,
    latitude: float,
    longitude: float,
    radius_metres: int,
    categories: list[str],
    timeout_seconds: int = 25,
) -> str:
    """Build a strictly controlled Overpass QL query using allowlisted categories only."""
    nlon, nlat = validate_lon_lat(longitude, latitude)
    clauses = []
    for cat in categories:
        tag_key, tag_val = SUPPORTED_POI_CATEGORIES[cat]
        clauses.append(f'  nwr["{tag_key}"="{tag_val}"](around:{radius_metres},{nlat},{nlon});')
    union_body = "\n".join(clauses)
    return f"[out:json][timeout:{timeout_seconds}];\n(\n{union_body}\n);\nout center;"


def _infer_category(tags: dict[str, Any]) -> str:
    shop = str(tags.get("shop") or "").strip().lower()
    amenity = str(tags.get("amenity") or "").strip().lower()
    if shop in SUPPORTED_POI_CATEGORIES:
        return shop
    if amenity == "vehicle_inspection":
        return "vehicle_inspection"
    return "car_repair"


class OverpassProvider:
    def __init__(
        self,
        *,
        base_url: str,
        http_client: httpx.AsyncClient,
        user_agent: str = "AutoInsureAI/1.0",
        timeout_seconds: float = 30.0,
        max_parallel_requests: int = 2,
    ) -> None:
        self._base_url = base_url
        self._client = http_client
        self._user_agent = user_agent
        self._timeout = timeout_seconds
        self._semaphore = asyncio.Semaphore(max(1, max_parallel_requests))

    async def search_nearby(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_metres: int,
        categories: list[str],
        limit: int,
    ) -> NearbyServicesResponse:
        query = build_overpass_query(
            latitude=latitude,
            longitude=longitude,
            radius_metres=radius_metres,
            categories=categories,
            timeout_seconds=min(25, int(self._timeout)),
        )
        async with self._semaphore:
            try:
                resp = await self._client.post(
                    self._base_url,
                    data={"data": query},
                    headers={"User-Agent": self._user_agent},
                    timeout=self._timeout,
                )
            except httpx.TimeoutException as exc:
                raise AppError(
                    "OVERPASS_TIMEOUT",
                    "OpenStreetMap Overpass search timed out. Please try a smaller radius or retry later.",
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                ) from exc
            except httpx.HTTPError as exc:
                raise AppError(
                    "OVERPASS_UNAVAILABLE",
                    "OpenStreetMap Overpass service is currently unreachable.",
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                ) from exc

        if resp.status_code in {406, 429}:
            raise AppError(
                "OVERPASS_RATE_LIMITED",
                "OpenStreetMap Overpass rate limit reached; please retry after cooldown.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if resp.status_code == 400:
            raise AppError(
                "OVERPASS_INVALID_QUERY",
                "Overpass rejected the search parameters.",
                status.HTTP_400_BAD_REQUEST,
            )
        if resp.status_code >= 500 or resp.status_code != 200:
            raise AppError(
                "OVERPASS_UPSTREAM_ERROR",
                "OpenStreetMap Overpass returned an unexpected response.",
                status.HTTP_502_BAD_GATEWAY,
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            raise AppError(
                "OVERPASS_INVALID_JSON",
                "OpenStreetMap Overpass returned malformed JSON.",
                status.HTTP_502_BAD_GATEWAY,
            ) from exc

        if not isinstance(payload, dict):
            raise AppError(
                "OVERPASS_INVALID_JSON",
                "OpenStreetMap Overpass returned an unexpected payload structure.",
                status.HTTP_502_BAD_GATEWAY,
            )

        osm3s_raw = payload.get("osm3s")
        osm3s: dict[str, Any] = osm3s_raw if isinstance(osm3s_raw, dict) else {}
        osm_timestamp = str(osm3s.get("timestamp_osm_base")) if osm3s.get("timestamp_osm_base") else None
        raw_elements = payload.get("elements")
        if not isinstance(raw_elements, list):
            raw_elements = []

        seen: set[tuple[str, int]] = set()
        items: list[NearbyPoiFacility] = []
        skipped_missing_coords = 0

        for el in raw_elements:
            if not isinstance(el, dict):
                continue
            osm_type = str(el.get("type") or "").strip().lower()
            osm_id_raw = el.get("id")
            if osm_type not in {"node", "way", "relation"} or not isinstance(osm_id_raw, int):
                continue
            key = (osm_type, osm_id_raw)
            if key in seen:
                continue
            seen.add(key)

            lat_val = el.get("lat")
            lon_val = el.get("lon")
            if (lat_val is None or lon_val is None) and isinstance(el.get("center"), dict):
                lat_val = el["center"].get("lat")
                lon_val = el["center"].get("lon")

            if not isinstance(lat_val, (int, float)) or not isinstance(lon_val, (int, float)):
                skipped_missing_coords += 1
                continue

            tags_raw = el.get("tags")
            tags: dict[str, Any] = tags_raw if isinstance(tags_raw, dict) else {}
            cat = _infer_category(tags)
            name = str(tags.get("name") or "").strip() or f"Unnamed {cat.replace('_', ' ').title()} ({osm_type}/{osm_id_raw})"
            dist = haversine_metres(latitude, longitude, float(lat_val), float(lon_val))

            items.append(
                NearbyPoiFacility(
                    osm_type=osm_type,
                    osm_id=osm_id_raw,
                    name=name,
                    category=cat,
                    latitude=float(lat_val),
                    longitude=float(lon_val),
                    distance_metres=dist,
                    address=PoiAddressInfo(
                        street=str(tags.get("addr:street") or "").strip() or None,
                        locality=str(tags.get("addr:suburb") or tags.get("addr:neighbourhood") or "").strip() or None,
                        postcode=str(tags.get("addr:postcode") or "").strip() or None,
                        city=str(tags.get("addr:city") or "").strip() or None,
                    ),
                    contact=PoiContactInfo(
                        phone=str(tags.get("phone") or tags.get("contact:phone") or "").strip() or None,
                        website=str(tags.get("website") or tags.get("contact:website") or "").strip() or None,
                    ),
                    opening_hours=str(tags.get("opening_hours") or "").strip() or None,
                    operator=str(tags.get("operator") or "").strip() or None,
                    source="OpenStreetMap",
                    verification_status="unverified",
                )
            )

        items.sort(key=lambda item: item.distance_metres)
        trimmed = items[:limit]

        warnings: list[str] = [
            "OpenStreetMap facilities are community-mapped and unverified; they are not insurer-approved or cashless-verified."
        ]
        if skipped_missing_coords > 0:
            warnings.append(f"{skipped_missing_coords} element(s) omitted due to missing coordinates.")

        return NearbyServicesResponse(
            items=trimmed,
            total_count=len(trimmed),
            osm_timestamp=osm_timestamp,
            retrieved_at=datetime.now(UTC).isoformat(),
            cached=False,
            warnings=warnings,
        )

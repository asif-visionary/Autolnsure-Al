"""OSRM HTTP API provider with coordinate validation, error mapping, and global pacing."""

import asyncio
import math
import time
from typing import Any

import httpx
from fastapi import status

from app.core.exceptions import AppError
from app.modules.location.schemas import (
    GeoCoordinate,
    NearestRoadMatch,
    NearestRoadResponse,
    RouteGeometry,
    RouteLookupResponse,
    RouteMatrixDestination,
    RouteMatrixEntry,
    RouteMatrixResponse,
    RouteStepInstruction,
)


def validate_lon_lat(lon: float, lat: float) -> tuple[float, float]:
    """Validate longitude,latitude ordering and finite WGS84 bounds."""
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise AppError(
            "INVALID_COORDINATES",
            "Coordinates must be finite numeric values.",
            status.HTTP_400_BAD_REQUEST,
        )
    if not (-180.0 <= lon <= 180.0) or not (-90.0 <= lat <= 90.0):
        raise AppError(
            "INVALID_COORDINATES",
            "Coordinates out of range: longitude must be in [-180, 180] and latitude in [-90, 90].",
            status.HTTP_400_BAD_REQUEST,
        )
    return round(lon, 5), round(lat, 5)


class GlobalOsrmPacer:
    """Process-wide pacer respecting OSRM public demo server rate limits (default 1 req/s)."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._last_request_ts = 0.0

    async def acquire(self, max_rps: float) -> None:
        if max_rps <= 0:
            return
        min_interval = 1.0 / max_rps
        async with self._lock:
            now = time.monotonic()
            wait_for = min_interval - (now - self._last_request_ts)
            if wait_for > 0:
                await asyncio.sleep(wait_for)
            self._last_request_ts = time.monotonic()


global_osrm_pacer = GlobalOsrmPacer()


class OsrmProvider:
    """Async OSRM HTTP API adapter (compatible with public demo and self-hosted OSRM)."""

    def __init__(
        self,
        *,
        base_url: str,
        profile: str,
        protocol_version: str,
        http_client: httpx.AsyncClient,
        timeout_seconds: float = 15.0,
        max_rps: float = 1.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._profile = profile
        self._version = protocol_version
        self._client = http_client
        self._timeout = timeout_seconds
        self._max_rps = max_rps

    async def _get_json(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        await global_osrm_pacer.acquire(self._max_rps)
        url = f"{self._base_url}{path}"
        try:
            resp = await self._client.get(url, params=params, timeout=self._timeout)
        except httpx.TimeoutException as exc:
            raise AppError(
                "OSRM_TIMEOUT",
                "Routing service timed out. Please try again shortly.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                "OSRM_UNAVAILABLE",
                "Routing service is currently unavailable.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

        if resp.status_code == 429:
            raise AppError(
                "OSRM_RATE_LIMITED",
                "Routing service rate limit reached. Please retry shortly.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if resp.status_code >= 500:
            raise AppError(
                "OSRM_UPSTREAM_ERROR",
                "Routing service returned an upstream error.",
                status.HTTP_502_BAD_GATEWAY,
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise AppError(
                "OSRM_INVALID_RESPONSE",
                "Routing service returned malformed JSON.",
                status.HTTP_502_BAD_GATEWAY,
            ) from exc

        if not isinstance(data, dict):
            raise AppError(
                "OSRM_INVALID_RESPONSE",
                "Routing service returned an unexpected payload.",
                status.HTTP_502_BAD_GATEWAY,
            )

        code = str(data.get("code") or "")
        if resp.status_code == 400 or code in {"InvalidQuery", "InvalidValue", "InvalidUrl"}:
            raise AppError(
                "OSRM_INVALID_REQUEST",
                "Invalid routing request parameters or coordinates.",
                status.HTTP_400_BAD_REQUEST,
            )
        if code == "TooBig":
            raise AppError(
                "OSRM_TOO_BIG",
                "Routing request exceeded maximum coordinate count.",
                status.HTTP_400_BAD_REQUEST,
            )
        if code == "NoRoute":
            raise AppError(
                "OSRM_NO_ROUTE",
                "No drivable road route found between the selected coordinates.",
                status.HTTP_404_NOT_FOUND,
            )
        if code == "NoSegment":
            raise AppError(
                "OSRM_NO_SEGMENT",
                "No nearby road segment found for the supplied coordinate.",
                status.HTTP_404_NOT_FOUND,
            )
        if code != "Ok":
            raise AppError(
                "OSRM_UPSTREAM_ERROR",
                f"Routing provider returned status '{code or resp.status_code}'.",
                status.HTTP_502_BAD_GATEWAY,
            )
        return data

    async def route(
        self,
        *,
        origin_lon: float,
        origin_lat: float,
        dest_lon: float,
        dest_lat: float,
        alternatives: bool = False,
        steps: bool = False,
    ) -> RouteLookupResponse:
        olon, olat = validate_lon_lat(origin_lon, origin_lat)
        dlon, dlat = validate_lon_lat(dest_lon, dest_lat)
        path = f"/route/{self._version}/{self._profile}/{olon},{olat};{dlon},{dlat}"
        params = {
            "geometries": "geojson",
            "overview": "simplified",
            "alternatives": "true" if alternatives else "false",
            "steps": "true" if steps else "false",
        }
        data = await self._get_json(path, params)
        routes = data.get("routes")
        if not isinstance(routes, list) or not routes:
            raise AppError(
                "OSRM_NO_ROUTE",
                "No drivable route returned by routing provider.",
                status.HTTP_404_NOT_FOUND,
            )
        primary = routes[0]
        raw_geom = primary.get("geometry") if isinstance(primary, dict) else None
        coords = (
            raw_geom.get("coordinates", [])
            if isinstance(raw_geom, dict) and isinstance(raw_geom.get("coordinates"), list)
            else []
        )
        waypoints: list[GeoCoordinate] = []
        for wp in data.get("waypoints") or []:
            loc = wp.get("location") if isinstance(wp, dict) else None
            if isinstance(loc, list) and len(loc) == 2:
                waypoints.append(GeoCoordinate(lon=float(loc[0]), lat=float(loc[1])))

        instructions: list[RouteStepInstruction] = []
        if steps and isinstance(primary.get("legs"), list):
            for leg in primary["legs"]:
                for st in leg.get("steps") or []:
                    maneuver = st.get("maneuver") or {}
                    m_type = str(maneuver.get("type") or "continue")
                    m_mod = str(maneuver.get("modifier") or "").strip()
                    road = str(st.get("name") or "").strip() or None
                    text_instr = f"{m_type} {m_mod}".strip() + (f" onto {road}" if road else "")
                    instructions.append(
                        RouteStepInstruction(
                            instruction=text_instr,
                            road_name=road,
                            distance_metres=float(st.get("distance") or 0.0),
                            duration_seconds=float(st.get("duration") or 0.0),
                        )
                    )

        return RouteLookupResponse(
            distance_metres=float(primary.get("distance") or 0.0),
            duration_seconds=float(primary.get("duration") or 0.0),
            geometry=RouteGeometry(type="LineString", coordinates=coords),
            waypoints=waypoints,
            instructions=instructions,
        )

    async def nearest(
        self,
        *,
        lon: float,
        lat: float,
        number: int = 1,
    ) -> NearestRoadResponse:
        nlon, nlat = validate_lon_lat(lon, lat)
        path = f"/nearest/{self._version}/{self._profile}/{nlon},{nlat}"
        data = await self._get_json(path, {"number": str(number)})
        waypoints = data.get("waypoints")
        if not isinstance(waypoints, list) or not waypoints:
            raise AppError(
                "OSRM_NO_SEGMENT",
                "No nearby road segment found.",
                status.HTTP_404_NOT_FOUND,
            )
        matches: list[NearestRoadMatch] = []
        for wp in waypoints:
            loc = wp.get("location") if isinstance(wp, dict) else None
            if isinstance(loc, list) and len(loc) == 2:
                matches.append(
                    NearestRoadMatch(
                        snapped_lon=float(loc[0]),
                        snapped_lat=float(loc[1]),
                        distance_metres=float(wp.get("distance") or 0.0),
                        road_name=str(wp.get("name") or "").strip() or None,
                    )
                )
        return NearestRoadResponse(
            original_lon=nlon,
            original_lat=nlat,
            matches=matches,
        )

    async def table(
        self,
        *,
        origin: GeoCoordinate,
        destinations: list[RouteMatrixDestination],
    ) -> RouteMatrixResponse:
        olon, olat = validate_lon_lat(origin.lon, origin.lat)
        coords_parts = [f"{olon},{olat}"]
        dest_indices: list[str] = []
        for idx, dest in enumerate(destinations, start=1):
            dlon, dlat = validate_lon_lat(dest.lon, dest.lat)
            coords_parts.append(f"{dlon},{dlat}")
            dest_indices.append(str(idx))

        path = f"/table/{self._version}/{self._profile}/" + ";".join(coords_parts)
        params = {
            "sources": "0",
            "destinations": ";".join(dest_indices),
            "annotations": "distance,duration",
        }
        data = await self._get_json(path, params)
        distances_matrix = data.get("distances") or [[]]
        durations_matrix = data.get("durations") or [[]]
        dist_row = distances_matrix[0] if distances_matrix else []
        dur_row = durations_matrix[0] if durations_matrix else []

        results: list[RouteMatrixEntry] = []
        for i, dest in enumerate(destinations):
            d_val = dist_row[i] if i < len(dist_row) else None
            t_val = dur_row[i] if i < len(dur_row) else None
            if d_val is None or t_val is None:
                results.append(
                    RouteMatrixEntry(
                        garage_id=dest.garage_id,
                        distance_metres=None,
                        duration_seconds=None,
                        status="unavailable",
                    )
                )
            else:
                results.append(
                    RouteMatrixEntry(
                        garage_id=dest.garage_id,
                        distance_metres=float(d_val),
                        duration_seconds=float(t_val),
                        status="ok",
                    )
                )

        return RouteMatrixResponse(
            origin=GeoCoordinate(lon=olon, lat=olat),
            results=results,
        )

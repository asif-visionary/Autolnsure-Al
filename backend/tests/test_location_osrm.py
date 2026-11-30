"""Unit & integration tests for OSRM Route, Nearest Road, Table Matrix, Pacing & Caching."""

import httpx
import pytest
from httpx import AsyncClient

from app.core.exceptions import AppError
from app.modules.location.osrm_provider import OsrmProvider, validate_lon_lat
from app.modules.location.routing_service import RoutingService, osrm_cache
from app.modules.location.schemas import GeoCoordinate, RouteMatrixDestination, RouteMatrixRequest


def test_coordinate_validation_rejects_swapped_and_invalid_bounds() -> None:
    assert validate_lon_lat(80.2707, 13.0827) == (80.2707, 13.0827)

    with pytest.raises(AppError) as exc_swapped:
        # Passing lon=13, lat=130 (e.g. swapped lat/lon with invalid lat > 90)
        validate_lon_lat(13.0827, 130.0)
    assert exc_swapped.value.status_code == 400

    with pytest.raises(AppError) as exc_nan:
        validate_lon_lat(float("nan"), 13.0)
    assert exc_nan.value.status_code == 400


@pytest.mark.asyncio
async def test_osrm_route_nearest_and_table_parsing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.startswith("/route/"):
            return httpx.Response(
                200,
                json={
                    "code": "Ok",
                    "routes": [
                        {
                            "distance": 4250.5,
                            "duration": 612.0,
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [[80.2707, 13.0827], [80.2500, 13.0600]],
                            },
                            "legs": [
                                {
                                    "steps": [
                                        {
                                            "name": "Anna Salai",
                                            "distance": 1200.0,
                                            "duration": 180.0,
                                            "maneuver": {"type": "turn", "modifier": "left"},
                                        }
                                    ]
                                }
                            ],
                        }
                    ],
                    "waypoints": [{"location": [80.2707, 13.0827]}, {"location": [80.25, 13.06]}],
                },
            )
        if path.startswith("/nearest/"):
            return httpx.Response(
                200,
                json={
                    "code": "Ok",
                    "waypoints": [{"location": [80.2708, 13.0828], "distance": 12.3, "name": "EVR Periyar Salai"}],
                },
            )
        return httpx.Response(
            200,
            json={
                "code": "Ok",
                "distances": [[4250.5, None]],
                "durations": [[612.0, None]],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OsrmProvider(
            base_url="https://router.project-osrm.org",
            profile="driving",
            protocol_version="v1",
            http_client=client,
            max_rps=0,
        )
        osrm_cache.clear()
        svc = RoutingService(provider=provider)

        route_res = await svc.get_route(
            origin_lon=80.2707, origin_lat=13.0827, dest_lon=80.25, dest_lat=13.06, steps=True
        )
        assert route_res.distance_metres == 4250.5
        assert route_res.geometry.coordinates == [[80.2707, 13.0827], [80.25, 13.06]]
        assert route_res.instructions[0].instruction == "turn left onto Anna Salai"

        # Repeat hits cache
        route_cached = await svc.get_route(
            origin_lon=80.2707, origin_lat=13.0827, dest_lon=80.25, dest_lat=13.06, steps=True
        )
        assert route_cached.cached is True

        nearest_res = await svc.get_nearest_road(lon=80.2707, lat=13.0827)
        assert nearest_res.matches[0].road_name == "EVR Periyar Salai"

        matrix_res = await svc.get_route_matrix(
            RouteMatrixRequest(
                origin=GeoCoordinate(lon=80.2707, lat=13.0827),
                destinations=[
                    RouteMatrixDestination(garage_id="g-1", lon=80.25, lat=13.06),
                    RouteMatrixDestination(garage_id="g-2", lon=80.10, lat=12.90),
                ],
            )
        )
        assert matrix_res.results[0].garage_id == "g-1"
        assert matrix_res.results[0].status == "ok"
        assert matrix_res.results[1].garage_id == "g-2"
        assert matrix_res.results[1].status == "unavailable"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "payload", "expected_http"),
    [
        (200, {"code": "NoRoute"}, 404),
        (200, {"code": "NoSegment"}, 404),
        (200, {"code": "TooBig"}, 400),
        (400, {"code": "InvalidQuery"}, 400),
        (429, {"code": "RateLimited"}, 503),
        (502, {"code": "Error"}, 502),
    ],
)
async def test_osrm_error_codes_and_timeouts(
    status_code: int, payload: dict[str, str], expected_http: int
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OsrmProvider(
            base_url="https://router.project-osrm.org",
            profile="driving",
            protocol_version="v1",
            http_client=client,
            max_rps=0,
        )
        with pytest.raises(AppError) as exc:
            await provider.route(origin_lon=80.27, origin_lat=13.08, dest_lon=80.25, dest_lat=13.06)
        assert exc.value.status_code == expected_http


@pytest.mark.asyncio
async def test_osrm_endpoints_via_fastapi(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "code": "Ok",
                "routes": [
                    {
                        "distance": 1000.0,
                        "duration": 120.0,
                        "geometry": {"type": "LineString", "coordinates": [[80.27, 13.08], [80.28, 13.09]]},
                        "legs": [],
                    }
                ],
                "waypoints": [],
            },
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr("app.modules.location.routing_service.get_shared_location_http_client", lambda: mock_http)
    osrm_cache.clear()

    bad = await client.get("/api/v1/location/route?origin_lon=200&origin_lat=13&dest_lon=80&dest_lat=13")
    assert bad.status_code == 400

    ok = await client.get("/api/v1/location/route?origin_lon=80.27&origin_lat=13.08&dest_lon=80.28&dest_lat=13.09")
    await mock_http.aclose()
    assert ok.status_code == 200
    assert ok.json()["distance_metres"] == 1000.0
    assert ok.json()["is_estimate"] is True

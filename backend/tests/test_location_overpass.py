"""Unit & integration tests for Overpass API query builder, normalizer, caching & endpoint."""

import httpx
import pytest
from httpx import AsyncClient

from app.core.exceptions import AppError
from app.modules.location.overpass_provider import (
    OverpassProvider,
    build_overpass_query,
    parse_and_validate_categories,
)
from app.modules.location.poi_discovery_service import overpass_cache


def test_overpass_query_builder_allowlists_categories_and_blocks_injection() -> None:
    cats = parse_and_validate_categories(["car_repair,tyres"])
    assert cats == ["car_repair", "tyres"]

    q = build_overpass_query(latitude=13.0827, longitude=80.2707, radius_metres=5000, categories=cats)
    assert 'nwr["shop"="car_repair"](around:5000,13.0827,80.2707);' in q
    assert 'nwr["shop"="tyres"](around:5000,13.0827,80.2707);' in q
    assert "out center;" in q

    with pytest.raises(AppError) as exc:
        parse_and_validate_categories(["car_repair);out;//"])
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_overpass_normalizes_nodes_ways_relations_and_deduplicates() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "osm3s": {"timestamp_osm_base": "2026-11-30T10:00:00Z"},
                "elements": [
                    {
                        "type": "node",
                        "id": 101,
                        "lat": 13.0827,
                        "lon": 80.2707,
                        "tags": {"name": "Chennai Auto Node", "shop": "car_repair", "phone": "+9144123456"},
                    },
                    {
                        "type": "node",
                        "id": 101,  # Duplicate
                        "lat": 13.0827,
                        "lon": 80.2707,
                        "tags": {"name": "Chennai Auto Node", "shop": "car_repair"},
                    },
                    {
                        "type": "way",
                        "id": 202,
                        "center": {"lat": 13.0850, "lon": 80.2720},
                        "tags": {"name": "Metro Tyres Way", "shop": "tyres", "opening_hours": "09:00-20:00"},
                    },
                    {
                        "type": "relation",
                        "id": 303,
                        "center": {"lat": 13.0900, "lon": 80.2750},
                        "tags": {"name": "Regional Inspection Rel", "amenity": "vehicle_inspection"},
                    },
                    {
                        "type": "way",
                        "id": 404,  # Missing coordinates -> safely omitted with warning
                        "tags": {"name": "No Coords Workshop", "shop": "car_repair"},
                    },
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OverpassProvider(base_url="https://ovp.example/interpreter", http_client=client)
        res = await provider.search_nearby(
            latitude=13.0827,
            longitude=80.2707,
            radius_metres=5000,
            categories=["car_repair", "tyres", "vehicle_inspection"],
            limit=25,
        )

    assert res.total_count == 3
    assert res.osm_timestamp == "2026-11-30T10:00:00Z"
    assert all(item.verification_status == "unverified" for item in res.items)
    assert all(item.source == "OpenStreetMap" for item in res.items)
    assert {item.osm_type for item in res.items} == {"node", "way", "relation"}
    assert any("missing coordinates" in w for w in res.warnings)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "body", "expected_http"),
    [
        (429, b"Too many requests", 503),
        (406, b"Rate limit", 503),
        (400, b"Bad query", 400),
        (502, b"Bad gateway", 502),
        (200, b"{malformed", 502),
    ],
)
async def test_overpass_error_handling_and_cache(
    status_code: int, body: bytes, expected_http: int
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, content=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OverpassProvider(base_url="https://ovp.example/interpreter", http_client=client)
        with pytest.raises(AppError) as exc:
            await provider.search_nearby(
                latitude=13.0827, longitude=80.2707, radius_metres=5000, categories=["car_repair"], limit=10
            )
        assert exc.value.status_code == expected_http


@pytest.mark.asyncio
async def test_overpass_endpoint_and_caching(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "elements": [
                    {"type": "node", "id": 999, "lat": 13.083, "lon": 80.271, "tags": {"name": "Anna Nagar Auto", "shop": "car_repair"}}
                ]
            },
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr("app.modules.location.poi_discovery_service.get_shared_location_http_client", lambda: mock_http)
    overpass_cache.clear()

    bad_cat = await client.get("/api/v1/location/nearby-services?latitude=13.08&longitude=80.27&category=bad_cat")
    assert bad_cat.status_code == 400

    res1 = await client.get("/api/v1/location/nearby-services?latitude=13.0827&longitude=80.2707&radius=5000&category=car_repair")
    res2 = await client.get("/api/v1/location/nearby-services?latitude=13.0827&longitude=80.2707&radius=5000&category=car_repair")
    await mock_http.aclose()

    assert res1.status_code == 200
    assert res1.json()["cached"] is False
    assert res2.json()["cached"] is True
    assert calls == 1
    assert res1.json()["items"][0]["verification_status"] == "unverified"

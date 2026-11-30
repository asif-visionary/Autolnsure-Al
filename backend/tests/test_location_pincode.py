"""Unit & integration tests for India PIN Code Lookup API provider, cache, and endpoint."""

import httpx
import pytest
from httpx import AsyncClient

from app.modules.location.cache import PincodeCache
from app.modules.location.pincode_provider import IndiaPincodeAPIProvider
from app.modules.location.service import LocationService


@pytest.mark.asyncio
async def test_india_pincode_provider_parses_multiple_offices_and_missing_coords() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "state": "DELHI",
                "district": "NEW DELHI",
                "offices": [
                    {
                        "officeName": "Baroda House SO",
                        "officeType": "PO",
                        "deliveryStatus": "Non Delivery",
                        "latitude": 28.6174,
                        "longitude": 77.2129,
                    },
                    {
                        "officeName": "Connaught Place SO",
                        "officeType": "SO",
                        "deliveryStatus": "Delivery",
                        "latitude": None,
                        "longitude": "",
                    },
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = IndiaPincodeAPIProvider(
            base_url="https://aniket-thapa.github.io/india-pincode-api",
            http_client=client,
        )
        res = await provider.lookup("110001")

    assert res.pincode == "110001"
    assert res.state == "DELHI"
    assert res.district == "NEW DELHI"
    assert len(res.offices) == 2
    assert res.offices[0].latitude == 28.6174
    assert res.offices[1].latitude is None
    assert res.offices[1].longitude is None
    assert res.source.licence == "CC BY-NC 4.0"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "body", "expected_http"),
    [
        (404, b"Not Found", 404),
        (429, b"Rate limit", 503),
        (500, b"Server error", 502),
        (200, b"{malformed json", 502),
    ],
)
async def test_india_pincode_provider_error_mapping(
    status_code: int, body: bytes, expected_http: int
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, content=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = IndiaPincodeAPIProvider(
            base_url="https://aniket-thapa.github.io/india-pincode-api",
            http_client=client,
        )
        from app.core.exceptions import AppError

        with pytest.raises(AppError) as exc_info:
            await provider.lookup("110001")
        assert exc_info.value.status_code == expected_http


@pytest.mark.asyncio
async def test_india_pincode_provider_timeout_and_empty_fields() -> None:
    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as client:
        provider = IndiaPincodeAPIProvider(
            base_url="https://aniket-thapa.github.io/india-pincode-api",
            http_client=client,
        )
        from app.core.exceptions import AppError

        with pytest.raises(AppError) as exc_info:
            await provider.lookup("110001")
        assert exc_info.value.status_code == 503

    def null_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"state": None, "district": None, "offices": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(null_handler)) as client:
        provider = IndiaPincodeAPIProvider(
            base_url="https://aniket-thapa.github.io/india-pincode-api",
            http_client=client,
        )
        res = await provider.lookup("600001")
        assert res.state is None
        assert res.district is None
        assert res.offices == []


@pytest.mark.asyncio
async def test_pincode_cache_hit_and_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"state": "TAMIL NADU", "district": "CHENNAI", "offices": []})

    cache = PincodeCache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = IndiaPincodeAPIProvider(
            base_url="https://aniket-thapa.github.io/india-pincode-api",
            http_client=client,
        )
        service = LocationService(provider=provider, cache=cache)
        first = await service.lookup_pincode("600001")
        second = await service.lookup_pincode("600001")

    assert calls == 1
    assert first.cached is False
    assert second.cached is True

    # Expire via cache invalidation
    cache.invalidate("600001")
    assert cache.get("600001") is None


@pytest.mark.asyncio
async def test_pincode_endpoint_validation_and_success(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_len = await client.get("/api/v1/location/pincodes/1100")
    assert bad_len.status_code == 400

    bad_alpha = await client.get("/api/v1/location/pincodes/1100AB")
    assert bad_alpha.status_code == 400

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "state": "DELHI",
                "district": "NEW DELHI",
                "offices": [{"officeName": "Baroda House SO", "officeType": "PO"}],
            },
        )

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(
        "app.modules.location.service.get_shared_location_http_client",
        lambda: mock_http,
    )
    from app.modules.location.cache import pincode_cache

    pincode_cache.clear()
    ok = await client.get("/api/v1/location/pincodes/110001")
    await mock_http.aclose()
    assert ok.status_code == 200
    assert ok.json()["state"] == "DELHI"
    assert ok.json()["offices"][0]["name"] == "Baroda House SO"

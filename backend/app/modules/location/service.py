"""Location service coordinating PIN code validation, caching, and provider calls."""

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.modules.location.cache import PincodeCache, pincode_cache
from app.modules.location.pincode_provider import (
    IndiaPincodeAPIProvider,
    PincodeProvider,
    UnavailablePincodeProvider,
    normalize_and_validate_pincode,
)
from app.modules.location.schemas import PincodeLookupResponse

_shared_http_client: httpx.AsyncClient | None = None


def get_shared_location_http_client() -> httpx.AsyncClient:
    global _shared_http_client
    if _shared_http_client is None or _shared_http_client.is_closed:
        _shared_http_client = httpx.AsyncClient(
            headers={"Accept": "application/json", "User-Agent": "AutoInsureAI-Location/1.0"}
        )
    return _shared_http_client


async def close_shared_location_http_client() -> None:
    global _shared_http_client
    if _shared_http_client is not None and not _shared_http_client.is_closed:
        await _shared_http_client.aclose()
    _shared_http_client = None


class LocationService:
    def __init__(
        self,
        *,
        provider: PincodeProvider | None = None,
        cache: PincodeCache | None = None,
    ) -> None:
        self.settings = get_settings()
        self.cache = cache or pincode_cache
        if provider is not None:
            self.provider = provider
        elif not self.settings.pincode_lookup_enabled or self.settings.pincode_provider == "unavailable":
            self.provider = UnavailablePincodeProvider()
        else:
            self.provider = IndiaPincodeAPIProvider(
                base_url=self.settings.pincode_api_base_url,
                http_client=get_shared_location_http_client(),
                timeout_seconds=self.settings.pincode_timeout_seconds,
            )

    async def lookup_pincode(self, raw_pincode: str) -> PincodeLookupResponse:
        if not self.settings.pincode_lookup_enabled:
            raise AppError(
                "PINCODE_LOOKUP_DISABLED",
                "PIN code lookup is disabled. Please enter address details manually.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        pincode = normalize_and_validate_pincode(raw_pincode)
        cached = self.cache.get(pincode)
        if cached is not None:
            return cached

        async with self.cache.get_lock(pincode):
            cached_again = self.cache.get(pincode)
            if cached_again is not None:
                return cached_again

            result = await self.provider.lookup(pincode)
            self.cache.set(
                pincode,
                result,
                ttl_seconds=self.settings.pincode_cache_ttl_seconds,
            )
            return result

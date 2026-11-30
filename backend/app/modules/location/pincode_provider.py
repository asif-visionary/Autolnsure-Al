"""Provider abstraction and IndiaPincodeAPIProvider using shared httpx.AsyncClient."""

import re
from typing import Any, Protocol

import httpx
from fastapi import status

from app.core.exceptions import AppError
from app.modules.location.schemas import PincodeLookupResponse, PincodeSourceInfo, PostOfficeInfo

PINCODE_REGEX = re.compile(r"^\d{6}$")


def normalize_and_validate_pincode(raw_pincode: str) -> str:
    cleaned = raw_pincode.strip()
    if not PINCODE_REGEX.fullmatch(cleaned):
        raise AppError(
            "INVALID_PINCODE",
            "PIN code must be exactly 6 numeric digits.",
            status.HTTP_400_BAD_REQUEST,
        )
    return cleaned


def _safe_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
        return parsed if -90.0 <= parsed <= 180.0 else None
    except (TypeError, ValueError):
        return None


def _safe_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class PincodeProvider(Protocol):
    async def lookup(self, pincode: str) -> PincodeLookupResponse: ...


class UnavailablePincodeProvider:
    async def lookup(self, pincode: str) -> PincodeLookupResponse:
        raise AppError(
            "PINCODE_PROVIDER_UNAVAILABLE",
            "PIN code lookup service is currently unavailable. Please enter address details manually.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class IndiaPincodeAPIProvider:
    """Client for https://aniket-thapa.github.io/india-pincode-api (CC BY-NC 4.0)."""

    def __init__(
        self,
        *,
        base_url: str,
        http_client: httpx.AsyncClient,
        timeout_seconds: float = 8.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = http_client
        self._timeout = timeout_seconds

    async def lookup(self, pincode: str) -> PincodeLookupResponse:
        normalized = normalize_and_validate_pincode(pincode)
        target_url = f"{self._base_url}/pincodes/{normalized}.json"
        try:
            resp = await self._client.get(target_url, timeout=self._timeout)
        except httpx.TimeoutException as exc:
            raise AppError(
                "PINCODE_UPSTREAM_TIMEOUT",
                "PIN code lookup timed out. You can still enter your address manually.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                "PINCODE_PROVIDER_UNAVAILABLE",
                "PIN code lookup service is unreachable. Please enter your address manually.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

        if resp.status_code == 404:
            raise AppError(
                "PINCODE_NOT_FOUND",
                f"No postal records found for PIN code {normalized}.",
                status.HTTP_404_NOT_FOUND,
            )
        if resp.status_code == 429:
            raise AppError(
                "PINCODE_UPSTREAM_RATE_LIMITED",
                "PIN code lookup service is temporarily busy. Please try again or enter manually.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if resp.status_code >= 500 or resp.status_code != 200:
            raise AppError(
                "PINCODE_UPSTREAM_ERROR",
                "PIN code lookup service returned an unexpected response.",
                status.HTTP_502_BAD_GATEWAY,
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            raise AppError(
                "PINCODE_INVALID_UPSTREAM_DATA",
                "PIN code lookup service returned malformed data.",
                status.HTTP_502_BAD_GATEWAY,
            ) from exc

        if not isinstance(payload, dict):
            raise AppError(
                "PINCODE_INVALID_UPSTREAM_DATA",
                "PIN code lookup service returned an invalid payload structure.",
                status.HTTP_502_BAD_GATEWAY,
            )

        raw_offices = payload.get("offices")
        offices: list[PostOfficeInfo] = []
        if isinstance(raw_offices, list):
            for item in raw_offices:
                if not isinstance(item, dict):
                    continue
                name = _safe_str(item.get("officeName") or item.get("name"))
                if not name:
                    continue
                offices.append(
                    PostOfficeInfo(
                        name=name,
                        type=_safe_str(item.get("officeType") or item.get("type")),
                        delivery_status=_safe_str(
                            item.get("deliveryStatus") or item.get("delivery_status")
                        ),
                        circle_name=_safe_str(item.get("circleName")),
                        region_name=_safe_str(item.get("regionName")),
                        division_name=_safe_str(item.get("divisionName")),
                        latitude=_safe_float(item.get("latitude")),
                        longitude=_safe_float(item.get("longitude")),
                    )
                )

        return PincodeLookupResponse(
            pincode=normalized,
            state=_safe_str(payload.get("state")),
            district=_safe_str(payload.get("district")),
            offices=offices,
            cached=False,
            source=PincodeSourceInfo(url=self._base_url),
        )

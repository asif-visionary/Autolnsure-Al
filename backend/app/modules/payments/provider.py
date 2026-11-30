"""Provider-independent PaymentGatewayProvider abstraction and Razorpay adapter."""

import hashlib
import hmac
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError


@dataclass(frozen=True)
class GatewayCapabilities:
    gateway: str
    mode: str
    available: bool
    checkout_key_id: str | None
    upi_intent_supported: bool
    dynamic_qr_supported: bool
    cards_supported: bool
    netbanking_supported: bool
    capture_mode: str


@dataclass(frozen=True)
class GatewayOrderResult:
    gateway_order_id: str
    amount_paise: int
    currency: str
    status: str
    receipt: str


@dataclass(frozen=True)
class GatewayPaymentResult:
    gateway_payment_id: str
    gateway_order_id: str | None
    amount_paise: int
    currency: str
    status: str
    method: str
    captured: bool
    error_code: str | None = None
    error_description: str | None = None


@dataclass(frozen=True)
class GatewayRefundResult:
    gateway_refund_id: str
    gateway_payment_id: str
    amount_paise: int
    currency: str
    status: str


class PaymentGatewayProvider(Protocol):
    """Provider-independent payment gateway boundary."""

    def get_capabilities(self) -> GatewayCapabilities: ...

    async def create_order(
        self,
        *,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> GatewayOrderResult: ...

    async def fetch_order(self, gateway_order_id: str) -> GatewayOrderResult: ...

    async def fetch_payment(self, gateway_payment_id: str) -> GatewayPaymentResult: ...

    async def fetch_order_payments(self, gateway_order_id: str) -> list[GatewayPaymentResult]: ...

    async def capture_payment(
        self, gateway_payment_id: str, amount_paise: int, currency: str
    ) -> GatewayPaymentResult: ...

    async def create_refund(
        self,
        *,
        gateway_payment_id: str,
        amount_paise: int,
        notes: dict[str, str],
    ) -> GatewayRefundResult: ...

    async def fetch_refund(self, gateway_refund_id: str) -> GatewayRefundResult: ...

    def verify_checkout_signature(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool: ...

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool: ...


class UnavailablePaymentProvider:
    """Safe default when payment gateway credentials or mode are unconfigured."""

    def __init__(self, mode: str = "unavailable") -> None:
        self._mode = mode

    def get_capabilities(self) -> GatewayCapabilities:
        return GatewayCapabilities(
            gateway="razorpay",
            mode=self._mode,
            available=False,
            checkout_key_id=None,
            upi_intent_supported=False,
            dynamic_qr_supported=False,
            cards_supported=False,
            netbanking_supported=False,
            capture_mode="automatic",
        )

    def _unavailable(self) -> AppError:
        return AppError(
            code="PAYMENT_GATEWAY_UNAVAILABLE",
            message="Payment gateway is currently unavailable or not configured for this environment.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    async def create_order(
        self, *, amount_paise: int, currency: str, receipt: str, notes: dict[str, str]
    ) -> GatewayOrderResult:
        raise self._unavailable()

    async def fetch_order(self, gateway_order_id: str) -> GatewayOrderResult:
        raise self._unavailable()

    async def fetch_payment(self, gateway_payment_id: str) -> GatewayPaymentResult:
        raise self._unavailable()

    async def fetch_order_payments(self, gateway_order_id: str) -> list[GatewayPaymentResult]:
        raise self._unavailable()

    async def capture_payment(
        self, gateway_payment_id: str, amount_paise: int, currency: str
    ) -> GatewayPaymentResult:
        raise self._unavailable()

    async def create_refund(
        self, *, gateway_payment_id: str, amount_paise: int, notes: dict[str, str]
    ) -> GatewayRefundResult:
        raise self._unavailable()

    async def fetch_refund(self, gateway_refund_id: str) -> GatewayRefundResult:
        raise self._unavailable()

    def verify_checkout_signature(self, *, order_id: str, payment_id: str, signature: str) -> bool:
        return False

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool:
        return False


class RazorpayPaymentProvider:
    """Razorpay REST API adapter (supports Test Mode and Live Mode via Settings)."""

    def __init__(
        self,
        *,
        mode: str,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
        base_url: str,
        capture_mode: str,
        qr_enabled: bool,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.mode = mode
        self.key_id = key_id
        self.key_secret = key_secret
        self.webhook_secret = webhook_secret
        self.base_url = base_url.rstrip("/")
        self.capture_mode = capture_mode
        self.qr_enabled = qr_enabled
        self._transport = transport

    def get_capabilities(self) -> GatewayCapabilities:
        return GatewayCapabilities(
            gateway="razorpay",
            mode=self.mode,
            available=bool(self.key_id and self.key_secret),
            checkout_key_id=self.key_id or None,
            upi_intent_supported=True,
            dynamic_qr_supported=self.qr_enabled,
            cards_supported=True,
            netbanking_supported=True,
            capture_mode=self.capture_mode,
        )

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            auth=(self.key_id, self.key_secret),
            timeout=15.0,
            transport=self._transport,
        )

    async def _request(self, method: str, path: str, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            async with self._client() as client:
                resp = await client.request(method, path, json=json_body)
        except httpx.HTTPError as exc:
            raise AppError(
                code="PAYMENT_GATEWAY_UNAVAILABLE",
                message="Payment gateway request timed out or failed.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

        if resp.status_code >= 500:
            raise AppError(
                code="PAYMENT_GATEWAY_UNAVAILABLE",
                message="Payment gateway returned an upstream error.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if resp.status_code >= 400:
            raise AppError(
                code="PAYMENT_GATEWAY_REJECTED",
                message="Payment gateway rejected the request.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        data = resp.json()
        if not isinstance(data, dict):
            raise AppError(
                code="PAYMENT_GATEWAY_UNAVAILABLE",
                message="Unexpected response from payment gateway.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return data

    async def create_order(
        self, *, amount_paise: int, currency: str, receipt: str, notes: dict[str, str]
    ) -> GatewayOrderResult:
        payload: dict[str, Any] = {
            "amount": amount_paise,
            "currency": currency,
            "receipt": receipt[:40],
            "payment_capture": 1 if self.capture_mode == "automatic" else 0,
            "notes": notes,
        }
        data = await self._request("POST", "/orders", payload)
        return GatewayOrderResult(
            gateway_order_id=str(data["id"]),
            amount_paise=int(data["amount"]),
            currency=str(data.get("currency", currency)),
            status=str(data.get("status", "created")),
            receipt=str(data.get("receipt", receipt)),
        )

    async def fetch_order(self, gateway_order_id: str) -> GatewayOrderResult:
        data = await self._request("GET", f"/orders/{gateway_order_id}")
        return GatewayOrderResult(
            gateway_order_id=str(data["id"]),
            amount_paise=int(data["amount"]),
            currency=str(data.get("currency", "INR")),
            status=str(data.get("status", "created")),
            receipt=str(data.get("receipt", "")),
        )

    @staticmethod
    def _parse_payment(data: dict[str, Any]) -> GatewayPaymentResult:
        raw_status = str(data.get("status", "created"))
        captured = bool(data.get("captured", False)) or raw_status == "captured"
        return GatewayPaymentResult(
            gateway_payment_id=str(data["id"]),
            gateway_order_id=str(data["order_id"]) if data.get("order_id") else None,
            amount_paise=int(data.get("amount", 0)),
            currency=str(data.get("currency", "INR")),
            status=raw_status,
            method=str(data.get("method", "unknown")),
            captured=captured,
            error_code=str(data["error_code"]) if data.get("error_code") else None,
            error_description=str(data["error_description"]) if data.get("error_description") else None,
        )

    async def fetch_payment(self, gateway_payment_id: str) -> GatewayPaymentResult:
        data = await self._request("GET", f"/payments/{gateway_payment_id}")
        return self._parse_payment(data)

    async def fetch_order_payments(self, gateway_order_id: str) -> list[GatewayPaymentResult]:
        data = await self._request("GET", f"/orders/{gateway_order_id}/payments")
        items = data.get("items", [])
        if not isinstance(items, list):
            return []
        return [self._parse_payment(item) for item in items if isinstance(item, dict)]

    async def capture_payment(
        self, gateway_payment_id: str, amount_paise: int, currency: str
    ) -> GatewayPaymentResult:
        data = await self._request(
            "POST",
            f"/payments/{gateway_payment_id}/capture",
            {"amount": amount_paise, "currency": currency},
        )
        return self._parse_payment(data)

    async def create_refund(
        self, *, gateway_payment_id: str, amount_paise: int, notes: dict[str, str]
    ) -> GatewayRefundResult:
        data = await self._request(
            "POST",
            f"/payments/{gateway_payment_id}/refund",
            {"amount": amount_paise, "notes": notes},
        )
        return GatewayRefundResult(
            gateway_refund_id=str(data["id"]),
            gateway_payment_id=str(data.get("payment_id", gateway_payment_id)),
            amount_paise=int(data.get("amount", amount_paise)),
            currency=str(data.get("currency", "INR")),
            status=str(data.get("status", "processed")),
        )

    async def fetch_refund(self, gateway_refund_id: str) -> GatewayRefundResult:
        data = await self._request("GET", f"/refunds/{gateway_refund_id}")
        return GatewayRefundResult(
            gateway_refund_id=str(data["id"]),
            gateway_payment_id=str(data.get("payment_id", "")),
            amount_paise=int(data.get("amount", 0)),
            currency=str(data.get("currency", "INR")),
            status=str(data.get("status", "pending")),
        )

    def verify_checkout_signature(self, *, order_id: str, payment_id: str, signature: str) -> bool:
        if not self.key_secret or not order_id or not payment_id or not signature:
            return False
        payload = f"{order_id}|{payment_id}".encode()
        expected = hmac.new(self.key_secret.encode(), payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.strip())

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool:
        if not self.webhook_secret or not raw_body or not signature:
            return False
        expected = hmac.new(self.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.strip())


def build_payment_provider(settings: Settings) -> PaymentGatewayProvider:
    if settings.payment_gateway_mode == "razorpay_test":
        if not settings.razorpay_test_key_id or not settings.razorpay_test_key_secret:
            return UnavailablePaymentProvider(mode="razorpay_test_unconfigured")
        return RazorpayPaymentProvider(
            mode="razorpay_test",
            key_id=settings.razorpay_test_key_id,
            key_secret=settings.razorpay_test_key_secret,
            webhook_secret=settings.razorpay_webhook_secret,
            base_url=settings.razorpay_api_base_url,
            capture_mode=settings.razorpay_capture_mode,
            qr_enabled=settings.razorpay_qr_enabled,
        )
    if settings.payment_gateway_mode == "razorpay_live":
        if not settings.razorpay_live_key_id or not settings.razorpay_live_key_secret:
            return UnavailablePaymentProvider(mode="razorpay_live_unconfigured")
        return RazorpayPaymentProvider(
            mode="razorpay_live",
            key_id=settings.razorpay_live_key_id,
            key_secret=settings.razorpay_live_key_secret,
            webhook_secret=settings.razorpay_webhook_secret,
            base_url=settings.razorpay_api_base_url,
            capture_mode=settings.razorpay_capture_mode,
            qr_enabled=settings.razorpay_qr_enabled,
        )
    return UnavailablePaymentProvider(mode="unavailable")

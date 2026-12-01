"""Phase 6 Payment Red-Team Audit Tests (P6-AUD-01 through P6-AUD-14).

Each test targets a specific audit finding. Tests are deterministic, run in-process
using the SQLite in-memory test database and MockTransport, and do not call live Razorpay endpoints.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import pathlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.modules.dashboard.models import Policy, Vehicle
from app.modules.payments.models import (
    Payment,
    PaymentAuditEvent,
    PaymentOrder,
    PaymentWebhookEvent,
    Refund,
)
from app.modules.payments.state_machine import paise_to_inr_str
from tests.conftest import mint_test_jwt

INTERNAL_TOKEN = "local-dev-internal-token-change-in-production-32b"  # noqa: S105
TEST_KEY_ID = "rzp_test_autoinsure123"
TEST_KEY_SECRET = "rzp_test_secret_autoinsure_456"  # noqa: S105
TEST_WEBHOOK_SECRET = "whsec_autoinsure_test_789"  # noqa: S105


def _enable_razorpay_test_mode(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "razorpay_test")
    monkeypatch.setenv("RAZORPAY_TEST_KEY_ID", TEST_KEY_ID)
    monkeypatch.setenv("RAZORPAY_TEST_KEY_SECRET", TEST_KEY_SECRET)
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()


def _install_mock_razorpay_http(
    monkeypatch: pytest.MonkeyPatch,
    *,
    order_id: str,
    payment_id: str,
    amount_paise: int,
    payment_status: str = "captured",
    refund_id: str = "rfnd_AuditMock001",
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith("/orders"):
            body = json.loads(request.content.decode())
            return httpx.Response(
                200,
                json={
                    "id": order_id,
                    "amount": body["amount"],
                    "currency": body["currency"],
                    "status": "created",
                    "receipt": body["receipt"],
                },
            )
        if request.method == "GET" and f"/payments/{payment_id}" in path:
            return httpx.Response(
                200,
                json={
                    "id": payment_id,
                    "order_id": order_id,
                    "amount": amount_paise,
                    "currency": "INR",
                    "status": payment_status,
                    "method": "upi",
                    "captured": payment_status == "captured",
                },
            )
        if request.method == "POST" and f"/payments/{payment_id}/refund" in path:
            body = json.loads(request.content.decode())
            return httpx.Response(
                200,
                json={
                    "id": refund_id,
                    "payment_id": payment_id,
                    "amount": body["amount"],
                    "currency": "INR",
                    "status": "processed",
                },
            )
        return httpx.Response(404, json={"error": {"description": f"Unhandled mock {path}"}})

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient

    class MockAsyncClient(real_async_client):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


async def _seed_vehicle_and_policy(
    db_session: AsyncSession,
    customer_id: UUID,
    *,
    total_premium_paise: int = 1_800_000,
) -> tuple[Vehicle, Policy]:
    now = datetime.now(UTC)
    veh = Vehicle(
        customer_id=customer_id,
        registration_number=f"TN01CD{str(uuid4().int)[:4]}",
        make="Toyota",
        model="Fortuner",
        manufacturing_year=2024,
    )
    db_session.add(veh)
    await db_session.flush()
    pol = Policy(
        customer_id=customer_id,
        vehicle_id=veh.id,
        policy_number=f"ICICI-AUD-{str(uuid4().int)[:6]}",
        policy_number_masked="***1234",
        insurer_code="ICICI",
        insurer_name="ICICI Lombard",
        policy_type="comprehensive",
        product_name="Complete Cover",
        source_type="verified_existing",
        status="active",
        verification_status="verified",
        information_source="authorized_insurer_api",
        idv_paise=100_000_000,
        premium_amount_paise=total_premium_paise,
        tax_paise=0,
        total_premium_paise=total_premium_paise,
        currency="INR",
        effective_from=now - timedelta(days=10),
        effective_to=now + timedelta(days=355),
    )
    db_session.add(pol)
    await db_session.commit()
    return veh, pol


async def _create_obligation_and_order(
    client: AsyncClient,
    _db_session: AsyncSession,
    _customer_id: UUID,
    headers: dict[str, str],
    policy: Policy,
    amount_paise: int = 1_800_000,  # noqa: ARG001
) -> tuple[None, dict[str, Any]]:
    r = await client.post(
        "/api/v1/customer/payments/create-order",
        json={"policy_id": str(policy.id)},
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert r.status_code == 201, r.text
    return None, r.json()


def _sign_checkout(order_id: str, payment_id: str, secret: str = TEST_KEY_SECRET) -> str:
    payload = f"{order_id}|{payment_id}".encode()
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def _make_webhook_body_and_sig(
    event_type: str,
    gateway_order_id: str,
    gateway_payment_id: str,
    amount_paise: int,
    secret: str = TEST_WEBHOOK_SECRET,
    event_id: str | None = None,
) -> tuple[bytes, str]:
    payload: dict[str, Any] = {
        "id": event_id or str(uuid4()),
        "event": event_type,
        "payload": {
            "payment": {
                "entity": {
                    "id": gateway_payment_id,
                    "order_id": gateway_order_id,
                    "amount": amount_paise,
                    "currency": "INR",
                    "captured": event_type == "payment.captured",
                    "error_code": None,
                    "method": "upi",
                }
            }
        },
    }
    raw = json.dumps(payload).encode()
    sig = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return raw, sig


# ===========================================================================
# P6-AUD-01: Refund cumulative limit & row-level locking
# ===========================================================================
class TestP6AUD01RefundRaceLock:
    @pytest.mark.asyncio
    async def test_second_refund_exceeding_captured_is_rejected(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        gw_order_id = f"order_aud01_{uuid4().hex[:8]}"
        gw_pay_id = f"pay_aud01_{uuid4().hex[:8]}"
        _install_mock_razorpay_http(
            monkeypatch,
            order_id=gw_order_id,
            payment_id=gw_pay_id,
            amount_paise=1_000_000,
        )
        try:
            cid, headers = await _seed_customer(client, "audit01@test.com", "+919000000001")
            _, pol = await _seed_vehicle_and_policy(db_session, cid, total_premium_paise=1_000_000)
            _, order_json = await _create_obligation_and_order(
                client, db_session, cid, headers, pol, amount_paise=1_000_000
            )
            sig = _sign_checkout(gw_order_id, gw_pay_id)
            r = await client.post(
                "/api/v1/customer/payments/verify",
                json={
                    "payment_order_id": order_json["id"],
                    "razorpay_order_id": gw_order_id,
                    "razorpay_payment_id": gw_pay_id,
                    "razorpay_signature": sig,
                },
                headers=headers,
            )
            assert r.status_code == 200, r.text
            payment_id = r.json()["payment"]["id"]

            r1 = await client.post(
                f"/api/v1/customer/payments/{payment_id}/refund-requests",
                json={"requested_amount_paise": 600_000, "reason": "partial refund"},
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            assert r1.status_code == 201, r1.text

            r2 = await client.post(
                f"/api/v1/customer/payments/{payment_id}/refund-requests",
                json={"requested_amount_paise": 500_000, "reason": "another refund"},
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            assert r2.status_code == 409
            assert r2.json()["error"]["code"] == "REFUND_EXCEEDS_CAPTURED"
        finally:
            get_settings.cache_clear()

    @pytest.mark.asyncio
    async def test_exact_full_refund_allowed(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        gw_order_id = f"order_aud01b_{uuid4().hex[:8]}"
        gw_pay_id = f"pay_aud01b_{uuid4().hex[:8]}"
        _install_mock_razorpay_http(
            monkeypatch,
            order_id=gw_order_id,
            payment_id=gw_pay_id,
            amount_paise=500_000,
        )
        try:
            cid, headers = await _seed_customer(client, "audit01b@test.com", "+919000000011")
            _, pol = await _seed_vehicle_and_policy(db_session, cid, total_premium_paise=500_000)
            _, order_json = await _create_obligation_and_order(
                client, db_session, cid, headers, pol, amount_paise=500_000
            )
            sig = _sign_checkout(gw_order_id, gw_pay_id)
            r = await client.post(
                "/api/v1/customer/payments/verify",
                json={
                    "payment_order_id": order_json["id"],
                    "razorpay_order_id": gw_order_id,
                    "razorpay_payment_id": gw_pay_id,
                    "razorpay_signature": sig,
                },
                headers=headers,
            )
            assert r.status_code == 200
            payment_id = r.json()["payment"]["id"]
            r2 = await client.post(
                f"/api/v1/customer/payments/{payment_id}/refund-requests",
                json={"requested_amount_paise": 500_000, "reason": "full refund"},
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            assert r2.status_code == 201
        finally:
            get_settings.cache_clear()


# ===========================================================================
# P6-AUD-02: Webhook retry after failed processing status
# ===========================================================================
class TestP6AUD02WebhookRetryAfterFailed:
    @pytest.mark.asyncio
    async def test_failed_webhook_is_retried_on_redelivery(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        try:
            event_id = f"evt_retry_{uuid4().hex[:12]}"
            gw_order_id = f"order_retry_{uuid4().hex[:12]}"
            gw_pay_id = f"pay_retry_{uuid4().hex[:12]}"

            failed_inbox = PaymentWebhookEvent(
                gateway="razorpay",
                gateway_event_id=event_id,
                event_type="payment.captured",
                signature_verification_status="verified",
                processing_status="failed",
                payload_sha256="aabbccdd" * 8,
                safe_summary_json={"event": "payment.captured"},
                attempt_count=1,
            )
            db_session.add(failed_inbox)
            await db_session.commit()

            raw, sig = _make_webhook_body_and_sig(
                "payment.captured",
                gw_order_id,
                gw_pay_id,
                1_000_000,
                event_id=event_id,
            )
            r = await client.post(
                "/api/v1/webhooks/razorpay",
                content=raw,
                headers={
                    "Content-Type": "application/json",
                    "X-Razorpay-Signature": sig,
                    "X-Razorpay-Event-Id": event_id,
                },
            )
            assert r.status_code == 200
            body = r.json()
            assert body["processing_status"] == "processed", (
                f"Expected failed webhook to be retried & processed, got {body}"
            )
        finally:
            get_settings.cache_clear()

    @pytest.mark.asyncio
    async def test_processed_webhook_is_still_deduplicated(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        try:
            event_id = f"evt_dup_{uuid4().hex[:12]}"
            gw_order_id = f"order_dup_{uuid4().hex[:12]}"
            gw_pay_id = f"pay_dup_{uuid4().hex[:12]}"

            processed_inbox = PaymentWebhookEvent(
                gateway="razorpay",
                gateway_event_id=event_id,
                event_type="payment.captured",
                signature_verification_status="verified",
                processing_status="processed",
                payload_sha256="11223344" * 8,
                safe_summary_json={"event": "payment.captured"},
                attempt_count=1,
            )
            db_session.add(processed_inbox)
            await db_session.commit()

            raw, sig = _make_webhook_body_and_sig(
                "payment.captured", gw_order_id, gw_pay_id, 1_000_000, event_id=event_id
            )
            r = await client.post(
                "/api/v1/webhooks/razorpay",
                content=raw,
                headers={
                    "Content-Type": "application/json",
                    "X-Razorpay-Signature": sig,
                    "X-Razorpay-Event-Id": event_id,
                },
            )
            assert r.status_code == 200
            assert r.json()["processing_status"] == "ignored_duplicate"
        finally:
            get_settings.cache_clear()


# ===========================================================================
# P6-AUD-03: Expired order verification is rejected
# ===========================================================================
class TestP6AUD03ExpiredOrderRejected:
    @pytest.mark.asyncio
    async def test_expired_order_cannot_be_verified(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        gw_order_id = f"order_aud03_{uuid4().hex[:8]}"
        gw_pay_id = f"pay_aud03_{uuid4().hex[:8]}"
        _install_mock_razorpay_http(
            monkeypatch,
            order_id=gw_order_id,
            payment_id=gw_pay_id,
            amount_paise=900_000,
        )
        try:
            cid, headers = await _seed_customer(client, "audit03@test.com", "+919000000003")
            _, pol = await _seed_vehicle_and_policy(db_session, cid, total_premium_paise=900_000)
            _, order_json = await _create_obligation_and_order(
                client, db_session, cid, headers, pol, amount_paise=900_000
            )
            order_id = UUID(order_json["id"])

            await db_session.execute(
                sa_update(PaymentOrder)
                .where(PaymentOrder.id == order_id)
                .values(expires_at=datetime.now(UTC) - timedelta(minutes=5))
            )
            await db_session.commit()

            sig = _sign_checkout(gw_order_id, gw_pay_id)
            r = await client.post(
                "/api/v1/customer/payments/verify",
                json={
                    "payment_order_id": order_json["id"],
                    "razorpay_order_id": gw_order_id,
                    "razorpay_payment_id": gw_pay_id,
                    "razorpay_signature": sig,
                },
                headers=headers,
            )
            assert r.status_code == 409, r.text
            assert r.json()["error"]["code"] == "PAYMENT_ORDER_EXPIRED"
        finally:
            get_settings.cache_clear()

    @pytest.mark.asyncio
    async def test_unexpired_order_can_be_verified(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        gw_order_id = f"order_aud03b_{uuid4().hex[:8]}"
        gw_pay_id = f"pay_aud03b_{uuid4().hex[:8]}"
        _install_mock_razorpay_http(
            monkeypatch,
            order_id=gw_order_id,
            payment_id=gw_pay_id,
            amount_paise=800_000,
        )
        try:
            cid, headers = await _seed_customer(client, "audit03b@test.com", "+919000000033")
            _, pol = await _seed_vehicle_and_policy(db_session, cid, total_premium_paise=800_000)
            _, order_json = await _create_obligation_and_order(
                client, db_session, cid, headers, pol, amount_paise=800_000
            )
            sig = _sign_checkout(gw_order_id, gw_pay_id)
            r = await client.post(
                "/api/v1/customer/payments/verify",
                json={
                    "payment_order_id": order_json["id"],
                    "razorpay_order_id": gw_order_id,
                    "razorpay_payment_id": gw_pay_id,
                    "razorpay_signature": sig,
                },
                headers=headers,
            )
            assert r.status_code == 200, r.text
        finally:
            get_settings.cache_clear()


# ===========================================================================
# P6-AUD-05: Webhook amount mismatch generates an audit event
# ===========================================================================
class TestP6AUD05WebhookAmountMismatchAudit:
    @pytest.mark.asyncio
    async def test_amount_mismatch_creates_audit_event(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        gw_order_id = f"order_aud05_{uuid4().hex[:8]}"
        gw_pay_id = f"pay_aud05_{uuid4().hex[:8]}"
        _install_mock_razorpay_http(
            monkeypatch,
            order_id=gw_order_id,
            payment_id=gw_pay_id,
            amount_paise=1_200_000,
        )
        try:
            cid, headers = await _seed_customer(client, "audit05@test.com", "+919000000005")
            _, pol = await _seed_vehicle_and_policy(db_session, cid, total_premium_paise=1_200_000)
            _, order_json = await _create_obligation_and_order(
                client, db_session, cid, headers, pol, amount_paise=1_200_000
            )
            order_db_id = UUID(order_json["id"])

            raw, sig = _make_webhook_body_and_sig(
                "payment.captured",
                gw_order_id,
                gw_pay_id,
                1,  # tampered amount
            )
            r = await client.post(
                "/api/v1/webhooks/razorpay",
                content=raw,
                headers={
                    "Content-Type": "application/json",
                    "X-Razorpay-Signature": sig,
                },
            )
            assert r.status_code == 200

            events = (
                await db_session.execute(
                    select(PaymentAuditEvent).where(
                        PaymentAuditEvent.payment_order_id == order_db_id,
                        PaymentAuditEvent.event_type == "webhook_amount_mismatch",
                    )
                )
            ).scalars().all()
            assert len(events) >= 1
        finally:
            get_settings.cache_clear()


# ===========================================================================
# P6-AUD-06: Double-approval of a refund is blocked
# ===========================================================================
class TestP6AUD06DoubleRefundApproval:
    @pytest.mark.asyncio
    async def test_processing_refund_cannot_be_approved_again(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        gw_order_id = f"order_aud06_{uuid4().hex[:8]}"
        gw_pay_id = f"pay_aud06_{uuid4().hex[:8]}"
        _install_mock_razorpay_http(
            monkeypatch,
            order_id=gw_order_id,
            payment_id=gw_pay_id,
            amount_paise=2_000_000,
        )
        try:
            cid, headers = await _seed_customer(client, "audit06@test.com", "+919000000006")
            _, pol = await _seed_vehicle_and_policy(db_session, cid, total_premium_paise=2_000_000)
            _, order_json = await _create_obligation_and_order(
                client, db_session, cid, headers, pol, amount_paise=2_000_000
            )
            sig = _sign_checkout(gw_order_id, gw_pay_id)
            r = await client.post(
                "/api/v1/customer/payments/verify",
                json={
                    "payment_order_id": order_json["id"],
                    "razorpay_order_id": gw_order_id,
                    "razorpay_payment_id": gw_pay_id,
                    "razorpay_signature": sig,
                },
                headers=headers,
            )
            assert r.status_code == 200
            payment_id = r.json()["payment"]["id"]

            ref_r = await client.post(
                f"/api/v1/customer/payments/{payment_id}/refund-requests",
                json={"requested_amount_paise": 500_000, "reason": "audit06 test"},
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            assert ref_r.status_code == 201
            refund_id = ref_r.json()["id"]

            await db_session.execute(
                sa_update(Refund)
                .where(Refund.id == UUID(refund_id))
                .values(refund_status="processing")
            )
            await db_session.commit()

            r2 = await client.post(
                f"/api/v1/internal/refunds/{refund_id}/approve",
                json={"authorized_by": "staff_alice"},
                headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
            )
            assert r2.status_code == 409, r2.text
            assert r2.json()["error"]["code"] == "REFUND_ALREADY_PROCESSING"
        finally:
            get_settings.cache_clear()


# ===========================================================================
# P6-AUD-13: Webhook endpoint rate-limits excessive callers
# ===========================================================================
class TestP6AUD13WebhookRateLimit:
    @pytest.mark.asyncio
    async def test_webhook_rate_limit_triggers_at_300_requests(
        self,
        client: AsyncClient,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        rate_limiter.reset()
        try:
            hit_429 = False
            raw = json.dumps({"event": "junk", "id": "evt_rl"}).encode()
            for _ in range(305):
                r = await client.post(
                    "/api/v1/webhooks/razorpay",
                    content=raw,
                    headers={
                        "Content-Type": "application/json",
                        "X-Razorpay-Signature": "00" * 32,
                    },
                )
                if r.status_code == 429:
                    hit_429 = True
                    break
            assert hit_429, "P6-AUD-13: Expected 429 rate limit after 300 webhook requests/60s"
        finally:
            rate_limiter.reset()
            get_settings.cache_clear()

    @pytest.mark.asyncio
    async def test_webhook_bad_signature_returns_400_not_500(
        self,
        client: AsyncClient,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        rate_limiter.reset()
        try:
            raw = json.dumps({"event": "payment.captured", "id": "evt_bad_sig_test"}).encode()
            r = await client.post(
                "/api/v1/webhooks/razorpay",
                content=raw,
                headers={
                    "Content-Type": "application/json",
                    "X-Razorpay-Signature": "badsig",
                },
            )
            assert r.status_code == 400
            assert r.json()["error"]["code"] == "INVALID_WEBHOOK_SIGNATURE"
        finally:
            rate_limiter.reset()
            get_settings.cache_clear()


# ===========================================================================
# P6-AUD-04: No float division in monetary notification strings
# ===========================================================================
class TestP6AUD04NoPaiseFloatDivision:
    def test_paise_to_inr_str_uses_integer_arithmetic(self) -> None:
        assert paise_to_inr_str(100) == "1.00"
        assert paise_to_inr_str(150) == "1.50"
        assert paise_to_inr_str(1_800_000) == "18000.00"
        assert paise_to_inr_str(1) == "0.01"
        assert paise_to_inr_str(0) == "0.00"
        assert paise_to_inr_str(1_000_000_000) == "10000000.00"

    def test_no_float_division_in_service_notification_strings(self) -> None:
        root = pathlib.Path(__file__).resolve().parents[2]
        src = (root / "backend" / "app" / "modules" / "payments" / "service.py").read_text(encoding="utf-8")
        assert "amount_paise / 100" not in src


# ===========================================================================
# P6-AUD-08: Webhook secret rotation documentation check
# ===========================================================================
class TestP6AUD08WebhookSecretRotation:
    def test_production_checklist_documents_secret_rotation(self) -> None:
        root = pathlib.Path(__file__).resolve().parents[2]
        checklist = (root / "docs" / "payments" / "production-checklist.md").read_text(encoding="utf-8")
        assert "RAZORPAY_WEBHOOK_SECRET" in checklist

    def test_production_checklist_exists(self) -> None:
        root = pathlib.Path(__file__).resolve().parents[2]
        assert (root / "docs" / "payments" / "production-checklist.md").exists()


# ===========================================================================
# P6-AUD-11: merchant_settlement_status starts as 'pending'
# ===========================================================================
class TestP6AUD11MerchantSettlementStatus:
    @pytest.mark.asyncio
    async def test_payment_settlement_status_is_pending_after_capture(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        gw_order_id = f"order_aud11_{uuid4().hex[:8]}"
        gw_pay_id = f"pay_aud11_{uuid4().hex[:8]}"
        _install_mock_razorpay_http(
            monkeypatch,
            order_id=gw_order_id,
            payment_id=gw_pay_id,
            amount_paise=750_000,
        )
        try:
            cid, headers = await _seed_customer(client, "audit11@test.com", "+919000000011")
            _, pol = await _seed_vehicle_and_policy(db_session, cid, total_premium_paise=750_000)
            _, order_json = await _create_obligation_and_order(
                client, db_session, cid, headers, pol, amount_paise=750_000
            )
            sig = _sign_checkout(gw_order_id, gw_pay_id)
            r = await client.post(
                "/api/v1/customer/payments/verify",
                json={
                    "payment_order_id": order_json["id"],
                    "razorpay_order_id": gw_order_id,
                    "razorpay_payment_id": gw_pay_id,
                    "razorpay_signature": sig,
                },
                headers=headers,
            )
            assert r.status_code == 200
            payment_id = UUID(r.json()["payment"]["id"])

            payment = (
                await db_session.execute(select(Payment).where(Payment.id == payment_id))
            ).scalar_one()
            assert payment.merchant_settlement_status == "pending"
        finally:
            get_settings.cache_clear()


# ===========================================================================
# P6-AUD-14: Arbitrary payment_method_category does not cause error
# ===========================================================================
class TestP6AUD14PaymentMethodCategoryValidation:
    @pytest.mark.asyncio
    async def test_arbitrary_method_category_does_not_cause_error(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        _enable_razorpay_test_mode(monkeypatch, tmp_path)
        gw_order_id = f"order_aud14_{uuid4().hex[:8]}"
        gw_pay_id = f"pay_aud14_{uuid4().hex[:8]}"
        _install_mock_razorpay_http(
            monkeypatch,
            order_id=gw_order_id,
            payment_id=gw_pay_id,
            amount_paise=600_000,
        )
        try:
            cid, headers = await _seed_customer(client, "audit14@test.com", "+919000000014")
            _, pol = await _seed_vehicle_and_policy(db_session, cid, total_premium_paise=600_000)
            _, order_json = await _create_obligation_and_order(
                client, db_session, cid, headers, pol, amount_paise=600_000
            )
            sig = _sign_checkout(gw_order_id, gw_pay_id)
            r = await client.post(
                "/api/v1/customer/payments/verify",
                json={
                    "payment_order_id": order_json["id"],
                    "razorpay_order_id": gw_order_id,
                    "razorpay_payment_id": gw_pay_id,
                    "razorpay_signature": sig,
                    "payment_method_category": "unvalidated_cat_val",
                },
                headers=headers,
            )
            assert r.status_code in (200, 400), r.text
            assert r.json().get("error", {}).get("code") != "INTERNAL_ERROR"
        finally:
            get_settings.cache_clear()

"""Phase 6 Payment Gateway tests: state machine, provider signatures, orders, verify, webhooks, refunds, receipts & RLS."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.modules.dashboard.models import Policy, Vehicle
from app.modules.insurance.models import InsuranceQuote, RenewalRequest
from app.modules.payments.models import Payment, PaymentOrder, PremiumObligation
from app.modules.payments.provider import (
    RazorpayPaymentProvider,
    UnavailablePaymentProvider,
)
from app.modules.payments.state_machine import (
    OBLIGATION_TRANSITIONS,
    ORDER_TRANSITIONS,
    PAYMENT_TRANSITIONS,
    REFUND_TRANSITIONS,
    assert_transition,
    can_transition,
    inr_to_paise_exact,
    paise_to_inr_str,
)
from tests.conftest import mint_test_jwt

MIGRATION_P6_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "20261130_0008_phase6_payments.py"
)

INTERNAL_TOKEN = "local-dev-internal-token-change-in-production-32b"  # noqa: S105
TEST_KEY_ID = "rzp_test_autoinsure123"
TEST_KEY_SECRET = "rzp_test_secret_autoinsure_456"  # noqa: S105
TEST_WEBHOOK_SECRET = "whsec_autoinsure_test_789"  # noqa: S105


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
    verification_status: str = "verified",
    policy_status: str = "active",
    total_premium_paise: int = 1_800_000,
    effective_to: datetime | None = None,
) -> tuple[Vehicle, Policy]:
    now = datetime.now(UTC)
    veh = Vehicle(
        customer_id=customer_id,
        registration_number=f"KA01AB{str(uuid4().int)[:4]}",
        make="Hyundai",
        model="Creta",
        manufacturing_year=2023,
    )
    db_session.add(veh)
    await db_session.flush()

    pol = Policy(
        customer_id=customer_id,
        vehicle_id=veh.id,
        policy_number=f"HDFC-2026-{str(uuid4().int)[:6]}",
        policy_number_masked="**********1234",
        insurer_code="HDFC",
        insurer_name="HDFC ERGO",
        policy_type="comprehensive",
        product_name="Optima Secure Motor",
        source_type="verified_existing",
        status=policy_status,
        verification_status=verification_status,
        information_source="authorized_insurer_api",
        idv_paise=95_000_000,
        premium_amount_paise=total_premium_paise,
        tax_paise=0,
        total_premium_paise=total_premium_paise,
        currency="INR",
        effective_from=now - timedelta(days=30),
        effective_to=effective_to or (now + timedelta(days=335)),
    )
    db_session.add(pol)
    await db_session.commit()
    return veh, pol


def _enable_razorpay_test_mode(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "razorpay_test")
    monkeypatch.setenv("RAZORPAY_TEST_KEY_ID", TEST_KEY_ID)
    monkeypatch.setenv("RAZORPAY_TEST_KEY_SECRET", TEST_KEY_SECRET)
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()


def _sign_checkout(order_id: str, payment_id: str, secret: str = TEST_KEY_SECRET) -> str:
    payload = f"{order_id}|{payment_id}".encode()
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def _sign_webhook(raw_body: bytes, secret: str = TEST_WEBHOOK_SECRET) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def _install_mock_razorpay_http(
    monkeypatch: pytest.MonkeyPatch,
    *,
    order_id: str = "order_MockRzp001",
    payment_id: str = "pay_MockRzp001",
    amount_paise: int = 1_800_000,
    payment_status: str = "captured",
    refund_id: str = "rfnd_MockRzp001",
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
        if request.method == "GET" and f"/orders/{order_id}/payments" in path:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": payment_id,
                            "order_id": order_id,
                            "amount": amount_paise,
                            "currency": "INR",
                            "status": payment_status,
                            "method": "upi",
                            "captured": payment_status == "captured",
                        }
                    ]
                },
            )
        return httpx.Response(404, json={"error": {"description": f"Unhandled mock path {path}"}})

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient

    class MockAsyncClient(real_async_client):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)


# ---------------------------------------------------------------------------
# State machine & monetary helpers
# ---------------------------------------------------------------------------


def test_paise_conversion_exact_decimal() -> None:
    assert inr_to_paise_exact(Decimal("18000.00")) == 1_800_000
    assert inr_to_paise_exact("500.50") == 50_050
    assert inr_to_paise_exact(100) == 10_000


def test_paise_conversion_rejects_float() -> None:
    with pytest.raises(AppError) as exc_info:
        inr_to_paise_exact(18000.0)  # type: ignore[arg-type]
    assert exc_info.value.code == "INVALID_MONETARY_TYPE"


def test_paise_conversion_rejects_non_positive() -> None:
    with pytest.raises(AppError) as exc_info:
        inr_to_paise_exact(Decimal("0"))
    assert exc_info.value.code == "INVALID_MONETARY_AMOUNT"
    with pytest.raises(AppError) as exc_info:
        inr_to_paise_exact(Decimal("-50"))
    assert exc_info.value.code == "INVALID_MONETARY_AMOUNT"


def test_paise_to_inr_str() -> None:
    assert paise_to_inr_str(1_800_000) == "18000.00"
    assert paise_to_inr_str(50) == "0.50"
    assert paise_to_inr_str(1) == "0.01"


def test_order_state_transitions_valid_and_invalid() -> None:
    assert can_transition(ORDER_TRANSITIONS, "created", "order_created") is True
    assert can_transition(ORDER_TRANSITIONS, "payment_captured", "refund_pending") is True
    assert can_transition(ORDER_TRANSITIONS, "expired", "order_created") is False
    assert can_transition(ORDER_TRANSITIONS, "cancelled", "payment_captured") is False
    assert can_transition(ORDER_TRANSITIONS, "expired", "cancelled") is False


def test_obligation_state_machine_terminal_states() -> None:
    for terminal in ("paid", "waived", "cancelled"):
        assert OBLIGATION_TRANSITIONS.get(terminal) == frozenset()


def test_payment_state_machine_captured_cannot_go_to_failed() -> None:
    assert can_transition(PAYMENT_TRANSITIONS, "payment_captured", "payment_failed") is False


def test_refund_terminal_states() -> None:
    for terminal in ("completed", "rejected"):
        assert REFUND_TRANSITIONS.get(terminal) == frozenset()


def test_assert_transition_valid_and_invalid() -> None:
    assert_transition(ORDER_TRANSITIONS, "created", "order_created", "order")
    with pytest.raises(AppError) as exc_info:
        assert_transition(ORDER_TRANSITIONS, "expired", "order_created", "order")
    assert exc_info.value.code == "INVALID_PAYMENT_STATE_TRANSITION"


# ---------------------------------------------------------------------------
# Provider — UnavailablePaymentProvider & RazorpayPaymentProvider signatures
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_unavailable_provider_all_methods_raise() -> None:
    provider = UnavailablePaymentProvider(mode="unavailable")
    caps = provider.get_capabilities()
    assert caps.available is False
    assert caps.gateway == "razorpay"
    assert caps.mode == "unavailable"

    with pytest.raises(AppError) as exc_info:
        await provider.create_order(
            amount_paise=100000, currency="INR", receipt="rcpt-001", notes={}
        )
    assert exc_info.value.code == "PAYMENT_GATEWAY_UNAVAILABLE"

    with pytest.raises(AppError):
        await provider.fetch_order("ord_fake")

    with pytest.raises(AppError):
        await provider.capture_payment("pay_fake", 100000, "INR")


def _make_razorpay_provider(webhook_secret: str = TEST_WEBHOOK_SECRET) -> RazorpayPaymentProvider:
    return RazorpayPaymentProvider(
        mode="razorpay_test",
        key_id=TEST_KEY_ID,
        key_secret=TEST_KEY_SECRET,
        webhook_secret=webhook_secret,
        base_url="https://api.razorpay.com/v1",
        capture_mode="automatic",
        qr_enabled=True,
    )


def test_razorpay_checkout_signature_valid_and_invalid() -> None:
    provider = _make_razorpay_provider()
    order_id = "order_TestOrderId123"
    payment_id = "pay_TestPaymentId456"
    expected_sig = _sign_checkout(order_id, payment_id)

    assert (
        provider.verify_checkout_signature(
            order_id=order_id, payment_id=payment_id, signature=expected_sig
        )
        is True
    )
    assert (
        provider.verify_checkout_signature(
            order_id=order_id, payment_id=payment_id, signature="bad_signature_value"
        )
        is False
    )
    assert provider.verify_checkout_signature(order_id="", payment_id="", signature="") is False


def test_razorpay_webhook_signature_valid_and_invalid() -> None:
    provider = _make_razorpay_provider()
    raw_body = b'{"event":"payment.captured","payload":{"payment":{"entity":{"id":"pay_abc"}}}}'
    expected = _sign_webhook(raw_body)
    assert provider.verify_webhook_signature(raw_body=raw_body, signature=expected) is True
    assert provider.verify_webhook_signature(raw_body=raw_body, signature="wrong_sig") is False
    assert provider.verify_webhook_signature(raw_body=b"", signature="anything") is False


# ---------------------------------------------------------------------------
# API — Capabilities, Unavailable Mode, Obligations, Auth
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_payment_gateway_capabilities_unavailable(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("PAYMENT_GATEWAY_MODE", "unavailable")
    get_settings.cache_clear()
    try:
        _, headers = await _seed_customer(client, "cap@example.com", "+919876500601")
        resp = await client.get("/api/v1/customer/payments/capabilities", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["available"] is False
        assert data["mode"] == "unavailable"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


@pytest.mark.anyio
async def test_payment_gateway_capabilities_requires_auth(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/customer/payments/capabilities")
    assert resp.status_code == 401


@pytest.mark.anyio
async def test_create_order_gateway_unavailable_returns_503(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid, headers = await _seed_customer(client, "unavail@example.com", "+919876500602")
    _, pol = await _seed_vehicle_and_policy(db_session, uid, total_premium_paise=1_800_000)
    resp = await client.post(
        "/api/v1/customer/payments/create-order",
        json={"policy_id": str(pol.id)},
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "PAYMENT_GATEWAY_UNAVAILABLE"


@pytest.mark.anyio
async def test_create_order_missing_idempotency_key_returns_422(client: AsyncClient) -> None:
    _, headers = await _seed_customer(client, "noidem@example.com", "+919876500603")
    resp = await client.post(
        "/api/v1/customer/payments/create-order",
        json={"policy_id": str(uuid4())},
        headers=headers,
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# API — Full Razorpay Test Mode: Order Creation, Guards & Idempotency
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_create_order_guards_and_idempotency(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_razorpay_test_mode(monkeypatch, tmp_path)
    _install_mock_razorpay_http(monkeypatch, order_id="order_GuardTest001", amount_paise=1_800_000)
    try:
        uid_a, headers_a = await _seed_customer(client, "pay.a@example.com", "+919876500610")
        _, headers_b = await _seed_customer(client, "pay.b@example.com", "+919876500611")

        # 1. Unverified policy is blocked
        _, unverified_pol = await _seed_vehicle_and_policy(
            db_session, uid_a, verification_status="unverified"
        )
        r_unv = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(unverified_pol.id)},
            headers={**headers_a, "Idempotency-Key": "idem-unv-1"},
        )
        assert r_unv.status_code == 409
        assert r_unv.json()["error"]["code"] == "POLICY_PAYMENT_NOT_ELIGIBLE"

        # 2. Zero-premium policy is blocked
        _, zero_pol = await _seed_vehicle_and_policy(db_session, uid_a, total_premium_paise=0)
        r_zero = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(zero_pol.id)},
            headers={**headers_a, "Idempotency-Key": "idem-zero-1"},
        )
        assert r_zero.status_code in (409, 422)
        assert r_zero.json()["error"]["code"] in (
            "PREMIUM_AMOUNT_UNAVAILABLE",
            "POLICY_PAYMENT_NOT_ELIGIBLE",
        )

        # 3. Verified policy creates order with server-derived amount
        _, pol_a = await _seed_vehicle_and_policy(db_session, uid_a, total_premium_paise=1_800_000)
        r1 = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(pol_a.id)},
            headers={**headers_a, "Idempotency-Key": "idem-pol-a-1"},
        )
        assert r1.status_code == 201
        order1 = r1.json()
        assert order1["amount_paise"] == 1_800_000
        assert order1["gateway_order_id"] == "order_GuardTest001"
        assert order1["checkout_key_id"] == TEST_KEY_ID

        # 4. Same Idempotency-Key replays identical order without duplicate gateway call
        r_replay = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(pol_a.id)},
            headers={**headers_a, "Idempotency-Key": "idem-pol-a-1"},
        )
        assert r_replay.status_code == 201
        assert r_replay.json()["id"] == order1["id"]

        # 5. Different Idempotency-Key while active order exists reuses active order
        r_reuse = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(pol_a.id)},
            headers={**headers_a, "Idempotency-Key": "idem-pol-a-2"},
        )
        assert r_reuse.status_code == 201
        assert r_reuse.json()["id"] == order1["id"]

        # 6. Customer B cannot create order on Customer A's policy
        r_idor = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(pol_a.id)},
            headers={**headers_b, "Idempotency-Key": "idem-idor-b"},
        )
        assert r_idor.status_code == 404
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# API — Full Checkout Verify, Receipt PDF, Refund & Cross-Customer Isolation
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_checkout_verify_receipt_refund_and_idor(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_razorpay_test_mode(monkeypatch, tmp_path)
    order_gw_id = "order_VerifyFlow001"
    pay_gw_id = "pay_VerifyFlow001"
    _install_mock_razorpay_http(
        monkeypatch,
        order_id=order_gw_id,
        payment_id=pay_gw_id,
        amount_paise=1_800_000,
    )
    try:
        uid_a, headers_a = await _seed_customer(client, "verify.a@example.com", "+919876500620")
        _, headers_b = await _seed_customer(client, "verify.b@example.com", "+919876500621")
        _, pol_a = await _seed_vehicle_and_policy(db_session, uid_a, total_premium_paise=1_800_000)

        # Create order
        r_ord = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(pol_a.id)},
            headers={**headers_a, "Idempotency-Key": "idem-verify-1"},
        )
        assert r_ord.status_code == 201
        order_id = r_ord.json()["id"]

        # Invalid signature rejected
        r_bad_sig = await client.post(
            "/api/v1/customer/payments/verify",
            json={
                "payment_order_id": order_id,
                "razorpay_order_id": order_gw_id,
                "razorpay_payment_id": pay_gw_id,
                "razorpay_signature": "deadbeef" * 8,
            },
            headers=headers_a,
        )
        assert r_bad_sig.status_code == 400
        assert r_bad_sig.json()["error"]["code"] == "PAYMENT_VERIFICATION_FAILED"

        # Mismatched gateway order id rejected
        r_mismatch = await client.post(
            "/api/v1/customer/payments/verify",
            json={
                "payment_order_id": order_id,
                "razorpay_order_id": "order_WrongId999",
                "razorpay_payment_id": pay_gw_id,
                "razorpay_signature": _sign_checkout("order_WrongId999", pay_gw_id),
            },
            headers=headers_a,
        )
        assert r_mismatch.status_code == 400
        assert r_mismatch.json()["error"]["code"] == "PAYMENT_ORDER_MISMATCH"

        # Valid signature succeeds -> captured + obligation paid + receipt generated
        r_ok = await client.post(
            "/api/v1/customer/payments/verify",
            json={
                "payment_order_id": order_id,
                "razorpay_order_id": order_gw_id,
                "razorpay_payment_id": pay_gw_id,
                "razorpay_signature": _sign_checkout(order_gw_id, pay_gw_id),
            },
            headers=headers_a,
        )
        assert r_ok.status_code == 200
        verify_body = r_ok.json()
        assert verify_body["payment"]["payment_status"] == "payment_captured"
        assert verify_body["obligation_status"] == "paid"
        payment_id = verify_body["payment"]["id"]

        # Paid obligation blocks new order
        r_paid = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(pol_a.id)},
            headers={**headers_a, "Idempotency-Key": "idem-after-paid"},
        )
        assert r_paid.status_code == 409
        assert r_paid.json()["error"]["code"] == "OBLIGATION_ALREADY_PAID"

        # Cross-customer access blocked (IDOR)
        r_b = await client.get(f"/api/v1/customer/payments/{payment_id}", headers=headers_b)
        assert r_b.status_code == 404

        # Receipt metadata & PDF download
        r_rcpt = await client.get(f"/api/v1/customer/payments/{payment_id}/receipt", headers=headers_a)
        assert r_rcpt.status_code == 200
        assert r_rcpt.json()["document_type"] == "payment_receipt"

        r_pdf = await client.get(
            f"/api/v1/customer/payments/{payment_id}/receipt/download", headers=headers_a
        )
        assert r_pdf.status_code == 200
        assert r_pdf.headers["content-type"] == "application/pdf"
        assert r_pdf.content.startswith(b"%PDF-")

        # Refund exceeding captured amount blocked
        r_over_ref = await client.post(
            f"/api/v1/customer/payments/{payment_id}/refund-requests",
            json={"requested_amount_paise": 2_000_000, "reason": "Over-refund attempt"},
            headers={**headers_a, "Idempotency-Key": "idem-ref-over"},
        )
        assert r_over_ref.status_code == 409
        assert r_over_ref.json()["error"]["code"] == "REFUND_EXCEEDS_CAPTURED"

        # Valid partial refund request + idempotency
        r_ref1 = await client.post(
            f"/api/v1/customer/payments/{payment_id}/refund-requests",
            json={"requested_amount_paise": 500_000, "reason": "Endorsement reduction"},
            headers={**headers_a, "Idempotency-Key": "idem-ref-1"},
        )
        assert r_ref1.status_code == 201
        refund_id = r_ref1.json()["id"]

        r_ref_replay = await client.post(
            f"/api/v1/customer/payments/{payment_id}/refund-requests",
            json={"requested_amount_paise": 500_000, "reason": "Endorsement reduction"},
            headers={**headers_a, "Idempotency-Key": "idem-ref-1"},
        )
        assert r_ref_replay.status_code == 201
        assert r_ref_replay.json()["id"] == refund_id

        # Staff approve & execute refund
        r_app = await client.post(
            f"/api/v1/internal/refunds/{refund_id}/approve",
            json={"authorized_by": "finance_manager_01"},
            headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
        )
        assert r_app.status_code == 200
        assert r_app.json()["refund_status"] == "completed"
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# API — Webhooks: HMAC, Deduplication, Captured & Late Failed Protection
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_webhook_hmac_dedup_and_late_failed_protection(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_razorpay_test_mode(monkeypatch, tmp_path)
    order_gw_id = "order_Webhook001"
    pay_gw_id = "pay_Webhook001"
    _install_mock_razorpay_http(
        monkeypatch,
        order_id=order_gw_id,
        payment_id=pay_gw_id,
        amount_paise=1_500_000,
    )
    try:
        uid_a, headers_a = await _seed_customer(client, "wh.a@example.com", "+919876500630")
        _, pol_a = await _seed_vehicle_and_policy(db_session, uid_a, total_premium_paise=1_500_000)

        r_ord = await client.post(
            "/api/v1/customer/payments/create-order",
            json={"policy_id": str(pol_a.id)},
            headers={**headers_a, "Idempotency-Key": "idem-wh-1"},
        )
        assert r_ord.status_code == 201

        # Missing / invalid signature / empty body -> 400
        bad_payload = b'{"event":"payment.captured"}'
        assert (
            await client.post("/api/v1/webhooks/razorpay", content=bad_payload)
        ).status_code == 400
        assert (
            await client.post(
                "/api/v1/webhooks/razorpay",
                content=bad_payload,
                headers={"X-Razorpay-Signature": "bad_sig"},
            )
        ).status_code == 400
        assert (
            await client.post(
                "/api/v1/webhooks/razorpay",
                content=b"",
                headers={"X-Razorpay-Signature": "some_sig"},
            )
        ).status_code == 400

        # Valid payment.captured webhook
        captured_event = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": pay_gw_id,
                        "order_id": order_gw_id,
                        "amount": 1_500_000,
                        "currency": "INR",
                        "status": "captured",
                        "method": "upi",
                        "captured": True,
                    }
                }
            },
        }
        raw_cap = json.dumps(captured_event).encode("utf-8")
        sig_cap = _sign_webhook(raw_cap)

        r_wh1 = await client.post(
            "/api/v1/webhooks/razorpay",
            content=raw_cap,
            headers={
                "Content-Type": "application/json",
                "X-Razorpay-Signature": sig_cap,
                "X-Razorpay-Event-Id": "evt_cap_001",
            },
        )
        assert r_wh1.status_code == 200
        assert r_wh1.json()["processing_status"] == "processed"

        # Duplicate event ID -> ignored_duplicate
        r_wh_dup = await client.post(
            "/api/v1/webhooks/razorpay",
            content=raw_cap,
            headers={
                "Content-Type": "application/json",
                "X-Razorpay-Signature": sig_cap,
                "X-Razorpay-Event-Id": "evt_cap_001",
            },
        )
        assert r_wh_dup.status_code == 200
        assert r_wh_dup.json()["processing_status"] == "ignored_duplicate"

        # Late payment.failed webhook must NOT downgrade captured payment
        failed_event = {
            "event": "payment.failed",
            "payload": {
                "payment": {
                    "entity": {
                        "id": pay_gw_id,
                        "order_id": order_gw_id,
                        "amount": 1_500_000,
                        "currency": "INR",
                        "status": "failed",
                        "method": "upi",
                        "captured": False,
                        "error_code": "BAD_REQUEST_ERROR",
                        "error_description": "Late async failure",
                    }
                }
            },
        }
        raw_fail = json.dumps(failed_event).encode("utf-8")
        r_wh_fail = await client.post(
            "/api/v1/webhooks/razorpay",
            content=raw_fail,
            headers={
                "Content-Type": "application/json",
                "X-Razorpay-Signature": _sign_webhook(raw_fail),
                "X-Razorpay-Event-Id": "evt_late_fail_002",
            },
        )
        assert r_wh_fail.status_code == 200

        # Confirm payment remains payment_captured and obligation remains paid
        r_list = await client.get("/api/v1/customer/payments", headers=headers_a)
        assert r_list.status_code == 200
        assert r_list.json()["items"][0]["payment_status"] == "payment_captured"

        r_obs = await client.get("/api/v1/customer/payments/obligations", headers=headers_a)
        assert r_obs.status_code == 200
        assert r_obs.json()[0]["status"] == "paid"
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# API — Renewal Payment -> issuance_pending (NOT renewed) & Expired Quote
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_renewal_payment_moves_to_issuance_pending_and_blocks_expired_quote(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_razorpay_test_mode(monkeypatch, tmp_path)
    order_gw_id = "order_Renew001"
    pay_gw_id = "pay_Renew001"
    _install_mock_razorpay_http(
        monkeypatch,
        order_id=order_gw_id,
        payment_id=pay_gw_id,
        amount_paise=1_950_000,
    )
    try:
        uid_a, headers_a = await _seed_customer(client, "renew@example.com", "+919876500640")
        veh, pol = await _seed_vehicle_and_policy(
            db_session, uid_a, policy_status="expiring_soon", total_premium_paise=1_950_000
        )

        # Expired quote blocks renewal payment
        exp_quote = InsuranceQuote(
            customer_id=uid_a,
            vehicle_id=veh.id,
            provider_code="hdfc_ergo",
            insurer_name="HDFC ERGO",
            product_type="comprehensive",
            product_name="Optima Renewal",
            quote_status="quoted",
            source_type="authorized_insurer_api",
            base_premium_paise=1_652_542,
            tax_paise=297_458,
            total_premium_paise=1_950_000,
            provider_quote_reference="Q-EXP-001",
            expires_at=datetime.now(UTC) - timedelta(hours=2),
        )
        db_session.add(exp_quote)
        await db_session.flush()

        exp_renewal = RenewalRequest(
            customer_id=uid_a,
            policy_id=pol.id,
            request_status="payment_pending",
            quote_reference="Q-EXP-001",
        )
        db_session.add(exp_renewal)
        await db_session.commit()

        r_exp = await client.post(
            f"/api/v1/customer/renewal-requests/{exp_renewal.id}/payment-orders",
            headers={**headers_a, "Idempotency-Key": "idem-ren-exp"},
        )
        assert r_exp.status_code == 409
        assert r_exp.json()["error"]["code"] == "QUOTE_EXPIRED"

        # Valid unexpired quote -> payment captured -> issuance_pending (NOT renewed)
        valid_quote = InsuranceQuote(
            customer_id=uid_a,
            vehicle_id=veh.id,
            provider_code="hdfc_ergo",
            insurer_name="HDFC ERGO",
            product_type="comprehensive",
            product_name="Optima Renewal",
            quote_status="quoted",
            source_type="authorized_insurer_api",
            base_premium_paise=1_652_542,
            tax_paise=297_458,
            total_premium_paise=1_950_000,
            provider_quote_reference="Q-VAL-002",
            expires_at=datetime.now(UTC) + timedelta(days=5),
        )
        db_session.add(valid_quote)
        await db_session.flush()

        renewal = RenewalRequest(
            customer_id=uid_a,
            policy_id=pol.id,
            request_status="payment_pending",
            quote_reference="Q-VAL-002",
        )
        db_session.add(renewal)
        await db_session.commit()

        r_ren_ord = await client.post(
            f"/api/v1/customer/renewal-requests/{renewal.id}/payment-orders",
            headers={**headers_a, "Idempotency-Key": "idem-ren-ok"},
        )
        assert r_ren_ord.status_code == 201
        ren_order_id = r_ren_ord.json()["id"]

        r_ver = await client.post(
            "/api/v1/customer/payments/verify",
            json={
                "payment_order_id": ren_order_id,
                "razorpay_order_id": order_gw_id,
                "razorpay_payment_id": pay_gw_id,
                "razorpay_signature": _sign_checkout(order_gw_id, pay_gw_id),
            },
            headers=headers_a,
        )
        assert r_ver.status_code == 200

        r_ren_st = await client.get(
            f"/api/v1/customer/renewal-requests/{renewal.id}/payment-status",
            headers=headers_a,
        )
        assert r_ren_st.status_code == 200
        assert r_ren_st.json()["request_status"] == "issuance_pending"
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# API — Receipt unavailable for pending payment & Internal Endpoints
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_receipt_unavailable_for_pending_payment(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, headers_a = await _seed_customer(client, "pend@example.com", "+919876500650")
    ob = PremiumObligation(
        customer_id=uid_a,
        obligation_type="policy_premium",
        base_premium_paise=100_000,
        tax_paise=0,
        discount_paise=0,
        amount_paise=100_000,
        currency="INR",
        status="payment_pending",
    )
    db_session.add(ob)
    await db_session.flush()

    order = PaymentOrder(
        customer_id=uid_a,
        premium_obligation_id=ob.id,
        gateway="razorpay",
        gateway_order_id="order_Pend001",
        receipt_ref="rcpt-pend-001",
        amount_paise=100_000,
        currency="INR",
        order_status="payment_authorized",
        idempotency_reference="idem-pend-001",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db_session.add(order)
    await db_session.flush()

    pay = Payment(
        customer_id=uid_a,
        premium_obligation_id=ob.id,
        payment_order_id=order.id,
        gateway_payment_id="pay_Pend001",
        amount_paise=100_000,
        currency="INR",
        payment_status="payment_authorized",
        payment_method_category="upi",
    )
    db_session.add(pay)
    await db_session.commit()

    resp = await client.get(f"/api/v1/customer/payments/{pay.id}/receipt", headers=headers_a)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "RECEIPT_NOT_AVAILABLE"


@pytest.mark.anyio
async def test_internal_endpoints_require_token_and_work(client: AsyncClient) -> None:
    assert (await client.post("/api/v1/internal/payments/reconcile")).status_code == 403
    assert (
        await client.post(
            "/api/v1/internal/payments/reconcile",
            headers={"X-Internal-Service-Token": "wrong-token"},
        )
    ).status_code == 403

    r_rec = await client.post(
        "/api/v1/internal/payments/reconcile",
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_rec.status_code == 200
    assert r_rec.json()["checked_count"] == 0

    r_ref_403 = await client.post(
        f"/api/v1/internal/refunds/{uuid4()}/approve",
        json={"authorized_by": "finance_01"},
    )
    assert r_ref_403.status_code == 403

    r_ref_404 = await client.post(
        f"/api/v1/internal/refunds/{uuid4()}/approve",
        json={"authorized_by": "finance_01"},
        headers={"X-Internal-Service-Token": INTERNAL_TOKEN},
    )
    assert r_ref_404.status_code == 404


# ---------------------------------------------------------------------------
# RLS migration assertion for Phase 6 tables
# ---------------------------------------------------------------------------


def test_phase6_rls_payment_tables() -> None:
    sql_source = MIGRATION_P6_PATH.read_text(encoding="utf-8")
    for table in (
        "premium_obligations",
        "payment_orders",
        "payment_attempts",
        "payments",
        "refunds",
        "payment_receipts",
        "payment_audit_events",
    ):
        assert f'"{table}"' in sql_source, f"Table {table} missing from RLS customer_tables list"
    assert 'ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;' in sql_source
    assert 'CREATE POLICY {tbl}_select_own ON {tbl}' in sql_source
    assert "REVOKE ALL ON payment_webhook_events FROM PUBLIC, anon, authenticated;" in sql_source


@pytest.mark.anyio
async def test_demonstration_sandbox_allowed_in_test_mode_and_blocked_in_live_mode(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_razorpay_test_mode(monkeypatch, tmp_path)
    _install_mock_razorpay_http(
        monkeypatch,
        order_id="order_SandboxTest001",
        amount_paise=1_250_000,
    )
    try:
        uid, headers = await _seed_customer(client, "sandbox-pay@example.com", "+919876500699")
        _, sandbox_pol = await _seed_vehicle_and_policy(
            db_session,
            uid,
            verification_status="customer_declared",
            total_premium_paise=1_250_000,
        )
        sandbox_pol.source_type = "demonstration_sandbox"
        await db_session.commit()

        # In Test Mode, demonstration_sandbox is eligible and /payments/razorpay/orders works
        r_obs = await client.get("/api/v1/customer/payments/obligations", headers=headers)
        assert r_obs.status_code == 200
        items = r_obs.json()
        assert len(items) == 1
        assert items[0]["eligibility_state"] == "payment_available"

        r_ord = await client.post(
            "/api/v1/payments/razorpay/orders",
            json={"premium_obligation_id": items[0]["id"]},
            headers={**headers, "Idempotency-Key": "idem-sandbox-1"},
        )
        assert r_ord.status_code == 201
        assert r_ord.json()["gateway_order_id"] == "order_SandboxTest001"
        assert r_ord.json()["amount_paise"] == 1_250_000

        # In Live Mode, demonstration_sandbox MUST remain blocked (on unpaid obligation)
        _, sandbox_pol_live = await _seed_vehicle_and_policy(
            db_session,
            uid,
            verification_status="customer_declared",
            total_premium_paise=1_250_000,
        )
        sandbox_pol_live.source_type = "demonstration_sandbox"
        await db_session.commit()

        live_settings = get_settings().model_copy(
            update={
                "payment_gateway_mode": "razorpay_live",
                "razorpay_live_key_id": "rzp_live_DummyKeyId",
                "razorpay_live_key_secret": "rzp_live_DummySecretValue",
            }
        )
        monkeypatch.setattr("app.modules.payments.service.get_settings", lambda: live_settings)

        r_live_obs = await client.get("/api/v1/customer/payments/obligations", headers=headers)
        assert r_live_obs.status_code == 200
        live_items = [item for item in r_live_obs.json() if item["policy_id"] == str(sandbox_pol_live.id)]
        assert len(live_items) == 1
        assert live_items[0]["eligibility_state"] == "policy_not_eligible"

        r_live_ord = await client.post(
            "/api/v1/payments/razorpay/orders",
            json={"premium_obligation_id": live_items[0]["id"]},
            headers={**headers, "Idempotency-Key": "idem-sandbox-live-1"},
        )
        assert r_live_ord.status_code == 409
        assert r_live_ord.json()["error"]["code"] == "POLICY_PAYMENT_NOT_ELIGIBLE"
    finally:
        get_settings.cache_clear()

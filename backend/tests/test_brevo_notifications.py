"""Unit and integration tests for Brevo Email, SMS, WhatsApp, Preferences & Webhooks."""

import hashlib
import hmac
import json
from uuid import uuid4

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.phase9.brevo_client import BrevoClient
from app.modules.phase9.models import NotificationOutbox
from app.modules.phase9.notifications_service import NotificationsService
from tests.conftest import mint_test_jwt


def test_brevo_email_sms_whatsapp_client_flows() -> None:
    calls: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append((request.url.path, body))
        if request.url.path.endswith("/smtp/email"):
            return httpx.Response(201, json={"messageId": "<brevo-email-123@relay>"})
        if request.url.path.endswith("/transactionalSMS/send"):
            return httpx.Response(201, json={"messageId": "brevo-sms-456"})
        if request.url.path.endswith("/whatsapp/sendMessage"):
            return httpx.Response(201, json={"messageId": "brevo-wa-789"})
        return httpx.Response(404)

    client = BrevoClient(
        api_key="xkeysib-test-key",
        transport=httpx.MockTransport(handler),
        max_retries=1,
    )

    # 1. Email: valid, missing sender, invalid recipient
    r_ok = client.send_email(
        sender_email="24052.cy@rmkcet.ac.in",
        sender_name="AutoInsure AI",
        recipient_email="customer@example.com",
        subject="Claim Submitted",
        text_content="Your claim is registered.",
    )
    assert r_ok.ok is True
    assert r_ok.status == "sent"
    assert r_ok.message_id == "<brevo-email-123@relay>"

    r_no_sender = client.send_email(
        sender_email="",
        sender_name="AutoInsure AI",
        recipient_email="customer@example.com",
        subject="Test",
    )
    assert r_no_sender.status == "unavailable"

    r_bad_email = client.send_email(
        sender_email="24052.cy@rmkcet.ac.in",
        sender_name="AutoInsure AI",
        recipient_email="not-an-email",
        subject="Test",
    )
    assert r_bad_email.status == "failed"

    # 2. SMS: valid E.164, missing country code
    r_sms_ok = client.send_sms(
        sender="AutoInsureAI",
        recipient_phone="+919876543210",
        content="Claim CLM-101 submitted.",
    )
    assert r_sms_ok.ok is True
    assert r_sms_ok.message_id == "brevo-sms-456"

    r_sms_bad = client.send_sms(
        sender="AutoInsureAI",
        recipient_phone="9876543210",
        content="Missing country code",
    )
    assert r_sms_bad.status == "failed"
    assert r_sms_bad.response_code == "INVALID_RECIPIENT_PHONE"

    # 3. WhatsApp: disabled -> channel_not_configured; missing template; valid template
    r_wa_off = client.send_whatsapp(
        enabled=False,
        sender_number="",
        recipient_phone="+919876543210",
        template_id=1,
    )
    assert r_wa_off.status == "unavailable"
    assert r_wa_off.response_code == "channel_not_configured"

    r_wa_no_tpl = client.send_whatsapp(
        enabled=True,
        sender_number="+919876543210",
        recipient_phone="+919876543210",
        template_id=None,
    )
    assert r_wa_no_tpl.status == "unavailable"

    r_wa_ok = client.send_whatsapp(
        enabled=True,
        sender_number="+919876543210",
        recipient_phone="+919876543211",
        template_id=42,
        params={"claim": "CLM-101"},
    )
    assert r_wa_ok.ok is True
    assert r_wa_ok.message_id == "brevo-wa-789"


def test_brevo_permanent_4xx_not_retried_and_transient_retried() -> None:
    attempts = {"count": 0}

    def handler_400(_request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(400, json={"code": "invalid_parameter", "message": "Bad email"})

    c_400 = BrevoClient(api_key="xkeysib-test", transport=httpx.MockTransport(handler_400), max_retries=2)
    res_400 = c_400.send_email(
        sender_email="24052.cy@rmkcet.ac.in",
        sender_name="AutoInsure AI",
        recipient_email="cust@example.com",
        subject="Test",
    )
    assert res_400.status == "failed"
    assert attempts["count"] == 1

    attempts["count"] = 0

    def handler_503(_request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, json={"message": "Temporary outage"})
        return httpx.Response(201, json={"messageId": "<recovered-1>"})

    c_503 = BrevoClient(api_key="xkeysib-test", transport=httpx.MockTransport(handler_503), max_retries=2)
    res_503 = c_503.send_email(
        sender_email="24052.cy@rmkcet.ac.in",
        sender_name="AutoInsure AI",
        recipient_email="cust@example.com",
        subject="Test",
    )
    assert res_503.ok is True
    assert attempts["count"] == 2


@pytest.mark.anyio
async def test_notification_preferences_idempotency_webhook_and_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid1 = uuid4()
    tok1 = mint_test_jwt(user_id=uid1, email="brevo1@example.com", email_verified=True, phone="+919800000101")
    h1 = {"Authorization": f"Bearer {tok1}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=h1)).status_code == 200

    uid2 = uuid4()
    tok2 = mint_test_jwt(user_id=uid2, email="brevo2@example.com", email_verified=True, phone="+919800000102")
    h2 = {"Authorization": f"Bearer {tok2}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=h2)).status_code == 200

    # Enable email_enabled & sms_enabled for customer 1
    r_pref = await client.patch(
        "/api/v1/customer/notifications/preferences",
        headers=h1,
        json={"email_enabled": True, "sms_enabled": True, "whatsapp_enabled": True},
    )
    assert r_pref.status_code == 200

    svc = NotificationsService(db_session)
    # Stub email & sms providers with mock Brevo responses
    svc.providers["email"] = type(
        "_MockEmail",
        (),
        {
            "channel": "email",
            "is_configured": lambda self: True,
            "send": lambda self, **kw: type(
                "_Res",
                (),
                {
                    "status": "sent",
                    "provider_name": "brevo_email",
                    "provider_message_id": "<msg-brevo-999>",
                    "response_code": "HTTP_201",
                    "detail": "Accepted",
                },
            )(),
        },
    )()

    rows1 = await svc.dispatch_customer_notification(
        customer_id=uid1,
        event_type="claim_submitted",
        category="claims",
        dedup_key="claim:123",
        title="Claim Submitted",
        body="Claim CLM-123 received.",
        why_received_reason="Claim submission",
        channels=("in_app", "email", "whatsapp"),
        recipient_email="brevo1@example.com",
        recipient_phone="+919800000101",
    )
    assert len(rows1) == 3

    # Duplicate dispatch with same dedup_key does not create duplicate rows
    rows2 = await svc.dispatch_customer_notification(
        customer_id=uid1,
        event_type="claim_submitted",
        category="claims",
        dedup_key="claim:123",
        title="Claim Submitted",
        body="Claim CLM-123 received.",
        why_received_reason="Claim submission",
        channels=("in_app", "email", "whatsapp"),
        recipient_email="brevo1@example.com",
    )
    assert [r.id for r in rows2] == [r.id for r in rows1]

    # Brevo delivery webhook updates outbox status to delivered & ignores duplicates
    wh_payload = json.dumps(
        {
            "event": "delivered",
            "id": "brevo-evt-999",
            "message-id": "<msg-brevo-999>",
        }
    ).encode("utf-8")
    sig = hmac.new(
        get_settings().notification_webhook_secret.encode("utf-8"),
        wh_payload,
        hashlib.sha256,
    ).hexdigest()

    r_wh1 = await client.post(
        "/api/v1/webhooks/notifications/brevo",
        content=wh_payload,
        headers={"Content-Type": "application/json", "X-Notification-Signature": sig},
    )
    assert r_wh1.status_code == 200
    assert r_wh1.json()["status"] == "processed"

    r_wh2 = await client.post(
        "/api/v1/webhooks/notifications/brevo",
        content=wh_payload,
        headers={"Content-Type": "application/json", "X-Notification-Signature": sig},
    )
    assert r_wh2.status_code == 200
    assert r_wh2.json()["status"] == "duplicate_ignored"

    ob_email = (
        await db_session.execute(
            select(NotificationOutbox).where(
                NotificationOutbox.customer_id == uid1,
                NotificationOutbox.channel == "email",
            )
        )
    ).scalar_one()
    assert ob_email.status == "delivered"

    # Cross-customer isolation: customer 2 sees 0 notifications from customer 1
    r_c2 = await client.get("/api/v1/customer/notifications", headers=h2)
    assert r_c2.status_code == 200
    assert r_c2.json()["total_count"] == 0

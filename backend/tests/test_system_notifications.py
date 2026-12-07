"""Comprehensive tests for System-Wide Notifications, Templates, Routing & Delivery Monitoring."""

from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import UserRole
from app.modules.phase9.models import NotificationOutbox
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _make_user(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    role: str,
    email: str,
    full_name: str,
    active: bool = True,
) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(
        user_id=uid,
        email=email,
        email_verified=True,
        phone=f"+9195555{uid.int % 100000:05d}",
        aal="aal2",
    )
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/auth/session-sync", headers=headers)).status_code == 200

    if role != "customer":
        role_row = (
            await db_session.execute(select(UserRole).where(UserRole.user_id == uid))
        ).scalar_one()
        role_row.role = role
        db_session.add(
            StaffProfile(
                id=uid,
                employee_code=f"NTF-{uid.hex[:6].upper()}",
                full_name=full_name,
                work_email=email,
                insurance_scope="all",
                employment_status="active" if active else "suspended",
                account_status="active" if active else "suspended",
                mfa_required=False,
                claims_authority_limit_paise=0,
            )
        )
        await db_session.commit()
    return uid, headers


async def test_system_notifications_routing_templates_and_delivery_monitoring(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, admin_headers = await _make_user(
        client,
        db_session,
        role="admin",
        email="notif-admin@autoinsure.in",
        full_name="Notif Admin",
    )
    active_staff_id, active_staff_headers = await _make_user(
        client,
        db_session,
        role="claims_officer",
        email="notif-staff@autoinsure.in",
        full_name="Active Staff",
        active=True,
    )
    suspended_staff_id, _ = await _make_user(
        client,
        db_session,
        role="claims_officer",
        email="notif-susp@autoinsure.in",
        full_name="Suspended Staff",
        active=False,
    )
    cust_a_id, cust_a_headers = await _make_user(
        client,
        db_session,
        role="customer",
        email="notif-custa@example.com",
        full_name="Customer A",
    )
    _, cust_b_headers = await _make_user(
        client,
        db_session,
        role="customer",
        email="notif-custb@example.com",
        full_name="Customer B",
    )

    # 1. RBAC: customer and non-admin staff cannot access admin delivery or template endpoints
    for hdrs in (cust_a_headers, active_staff_headers):
        assert (await client.get("/api/v1/admin/notifications/delivery-status", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/admin/notification-templates", headers=hdrs)).status_code == 403

    # 2. Template creation & versioning with HTML escaping
    tpl_res = await client.post(
        "/api/v1/admin/notification-templates",
        headers=admin_headers,
        json={
            "template_code": "CLAIM_SUBMITTED_EN",
            "event_type": "CLAIM_SUBMITTED",
            "channel": "in_app",
            "language": "en",
            "subject": "Claim {{claim_reference}} submitted",
            "body": "Received claim {{claim_reference}}.",
            "supported_variables": ["claim_reference"],
        },
    )
    assert tpl_res.status_code == 201
    tpl_id = tpl_res.json()["id"]
    assert tpl_res.json()["version"] == 1

    upd_tpl = await client.patch(
        f"/api/v1/admin/notification-templates/{tpl_id}",
        headers=admin_headers,
        json={"body": "Received claim {{claim_reference}} safely."},
    )
    assert upd_tpl.status_code == 200
    assert upd_tpl.json()["version"] == 2

    # 3. Dispatch customer notification (including XSS payload escaping & dedup)
    dedup = f"sub-{uuid4().hex[:8]}"
    d1 = await client.post(
        "/api/v1/admin/notifications/dispatch",
        headers=admin_headers,
        json={
            "event_type": "CLAIM_SUBMITTED",
            "recipient_scope": "customer",
            "recipient_user_id": str(cust_a_id),
            "category": "claims",
            "language": "ta",  # falls back cleanly to 'en'
            "dedup_key": dedup,
            "variables": {"claim_reference": "<script>alert(1)</script>CLM-01"},
        },
    )
    assert d1.status_code == 200
    assert d1.json()["recipients_notified"] == 1

    # Duplicate dedup_key is skipped
    d1_dup = await client.post(
        "/api/v1/admin/notifications/dispatch",
        headers=admin_headers,
        json={
            "event_type": "CLAIM_SUBMITTED",
            "recipient_scope": "customer",
            "recipient_user_id": str(cust_a_id),
            "category": "claims",
            "dedup_key": dedup,
            "variables": {"claim_reference": "CLM-01"},
        },
    )
    assert d1_dup.status_code == 200
    assert d1_dup.json()["recipients_notified"] == 0
    assert d1_dup.json()["suppressed_or_skipped"] == 1

    # Customer A sees escaped notification; Customer B cannot access it
    feed_a = (await client.get("/api/v1/notifications", headers=cust_a_headers)).json()
    assert feed_a["unread_count"] == 1
    assert "<script>" not in feed_a["items"][0]["body"]
    assert "&lt;script&gt;" in feed_a["items"][0]["body"]
    notif_a_id = feed_a["items"][0]["id"]

    assert (
        await client.patch(f"/api/v1/notifications/{notif_a_id}/read", headers=cust_b_headers)
    ).status_code == 404

    assert (
        await client.patch(f"/api/v1/notifications/{notif_a_id}/read", headers=cust_a_headers)
    ).status_code == 200
    assert (
        await client.get("/api/v1/notifications/unread-count", headers=cust_a_headers)
    ).json()["unread_count"] == 0

    # 4. Staff routing: suspended staff is skipped, active staff receives it
    d_susp = await client.post(
        "/api/v1/admin/notifications/dispatch",
        headers=admin_headers,
        json={
            "event_type": "CLAIM_ASSIGNED",
            "recipient_scope": "staff",
            "recipient_user_id": str(suspended_staff_id),
            "category": "assignments",
            "dedup_key": f"asn-susp-{uuid4().hex[:6]}",
            "variables": {"claim_reference": "CLM-02"},
        },
    )
    assert d_susp.status_code == 200
    assert d_susp.json()["recipients_notified"] == 0
    assert d_susp.json()["suppressed_or_skipped"] == 1

    d_act = await client.post(
        "/api/v1/admin/notifications/dispatch",
        headers=admin_headers,
        json={
            "event_type": "CLAIM_ASSIGNED",
            "recipient_scope": "staff",
            "recipient_user_id": str(active_staff_id),
            "category": "assignments",
            "dedup_key": f"asn-act-{uuid4().hex[:6]}",
            "variables": {"claim_reference": "CLM-02"},
        },
    )
    assert d_act.status_code == 200
    assert d_act.json()["recipients_notified"] == 1

    staff_feed = (await client.get("/api/v1/notifications", headers=active_staff_headers)).json()
    assert staff_feed["unread_count"] == 1
    assert (await client.patch("/api/v1/notifications/read-all", headers=active_staff_headers)).json()["marked_count"] == 1

    # 5. Admin Delivery Status & Retry of failed/unavailable outbox record
    failed_outbox = NotificationOutbox(
        customer_id=cust_a_id,
        channel="email",
        event_type="CLAIM_DECISION_RECORDED",
        category="claims",
        is_critical=False,
        dedup_key=f"fail-{uuid4().hex[:8]}",
        title="Decision recorded",
        body="Approved",
        why_received_reason="Test failed email",
        status="failed",
        failure_reason="SMTP timeout",
    )
    db_session.add(failed_outbox)
    await db_session.commit()

    ov = (
        await client.get("/api/v1/admin/notifications/delivery-status", headers=admin_headers)
    ).json()
    assert ov["total_outbox"] >= 2
    assert ov["failed_count"] >= 1
    sms_ch = next(c for c in ov["channels"] if c["channel"] == "sms")
    assert sms_ch["status"] in {"CONFIGURED", "NOT_CONFIGURED"}

    failed_list = (
        await client.get("/api/v1/admin/notifications/failed", headers=admin_headers)
    ).json()
    assert any(f["id"] == str(failed_outbox.id) for f in failed_list)

    retry_res = await client.post(
        f"/api/v1/admin/notifications/{failed_outbox.id}/retry",
        headers=admin_headers,
    )
    assert retry_res.status_code == 200
    assert retry_res.json()["status"] in {"unavailable", "sent", "failed"}

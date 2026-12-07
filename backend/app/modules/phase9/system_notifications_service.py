"""Central System-Wide Notification Service, Safe Template Renderer, and Delivery Monitor."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import Claim, Notification
from app.modules.identity.models import UserRole
from app.modules.phase9.models import (
    NotificationDeliveryAttempt,
    NotificationOutbox,
    NotificationPreference,
)
from app.modules.phase9.providers import build_channel_providers
from app.modules.phase9.system_models import NotificationAuditLog, NotificationTemplate
from app.modules.phase9.system_schemas import (
    AdminDeliveryOverviewResponse,
    AdminOutboxDeliveryItem,
    ChannelProviderStatusItem,
    NotificationTemplateCreateRequest,
    NotificationTemplateItem,
    NotificationTemplateUpdateRequest,
    SystemEventDispatchRequest,
    SystemEventDispatchResponse,
    SystemNotificationItem,
    SystemNotificationListResponse,
)
from app.modules.staff.models import StaffNotification, StaffProfile
from app.modules.staff.rbac import StaffPrincipal

_VAR_PATTERN = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")

DEFAULT_TEMPLATES: dict[str, tuple[str, str]] = {
    "CLAIM_SUBMITTED": (
        "Claim {{claim_reference}} submitted",
        "Your claim {{claim_reference}} has been received and is queued for initial review.",
    ),
    "CLAIM_ASSIGNED": (
        "New claim assigned: {{claim_reference}}",
        "Claim {{claim_reference}} has been assigned to your work queue.",
    ),
    "DOCUMENTS_REQUIRED": (
        "Action required: Documents requested for {{claim_reference}}",
        "Please upload the requested supporting documents for claim {{claim_reference}}.",
    ),
    "CLAIM_DECISION_RECORDED": (
        "Decision recorded for {{claim_reference}}",
        "An authorised decision ({{decision_outcome}}) has been recorded for claim {{claim_reference}}.",
    ),
    "PAYMENT_CONFIRMED": (
        "Settlement payment confirmed for {{claim_reference}}",
        "Verified settlement payment for claim {{claim_reference}} has been completed.",
    ),
    "SLA_BREACHED": (
        "SLA Breach Alert: {{claim_reference}}",
        "Claim {{claim_reference}} has exceeded the configured SLA threshold for {{workflow_stage}}.",
    ),
    "SECURITY_INCIDENT_DETECTED": (
        "Security Incident: {{incident_reference}}",
        "A security incident ({{severity}}) was detected on {{affected_service}}.",
    ),
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def render_safe_template(template_text: str, variables: dict[str, Any]) -> str:
    """Safely render {{var}} placeholders with HTML escaping (no arbitrary code execution)."""

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in variables or variables[key] is None:
            return ""
        return html.escape(str(variables[key]), quote=True)

    return _VAR_PATTERN.sub(_replace, template_text)


def _tpl_to_item(t: NotificationTemplate) -> NotificationTemplateItem:
    return NotificationTemplateItem(
        id=t.id,
        template_code=t.template_code,
        event_type=t.event_type,
        channel=t.channel,
        language=t.language,
        subject=t.subject,
        body=t.body,
        supported_variables=list(t.supported_variables_json or []),
        version=t.version,
        is_active=t.is_active,
        created_at=_ensure_utc(t.created_at) or _utc_now(),
        updated_at=_ensure_utc(t.updated_at) or _utc_now(),
    )


def _outbox_to_item(o: NotificationOutbox) -> AdminOutboxDeliveryItem:
    return AdminOutboxDeliveryItem(
        id=o.id,
        customer_id=o.customer_id,
        channel=o.channel,
        event_type=o.event_type,
        category=o.category,
        is_critical=o.is_critical,
        title=o.title,
        status=o.status,
        provider_name=o.provider_name,
        provider_message_id=o.provider_message_id,
        failure_reason=o.failure_reason,
        created_at=_ensure_utc(o.created_at) or _utc_now(),
        dispatched_at=_ensure_utc(o.dispatched_at),
        delivered_at=_ensure_utc(o.delivered_at),
    )


class SystemNotificationService:
    """Centralized multi-portal notification service built atop phase9 & StaffNotification."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.settings = get_settings()
        self.providers = build_channel_providers(self.settings)

    async def _log_audit(
        self,
        *,
        entity_type: str,
        entity_id: UUID,
        actor_user_id: UUID | None,
        actor_role: str,
        action: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.db.add(
            NotificationAuditLog(
                entity_type=entity_type,
                entity_id=entity_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action=action,
                details_json=details or {},
                occurred_at=_utc_now(),
            )
        )

    # ------------------------------------------------------------------
    # Unified User Notification Feed (Customer + Staff + Admin + Super Admin)
    # ------------------------------------------------------------------

    async def _is_customer(self, user_id: UUID) -> bool:
        role_row = (
            await self.db.execute(select(UserRole).where(UserRole.user_id == user_id))
        ).scalar_one_or_none()
        return role_row is None or role_row.role == "customer"

    async def list_my_notifications(
        self,
        principal: CurrentPrincipal,
        *,
        unread_only: bool = False,
        limit: int = 50,
    ) -> SystemNotificationListResponse:
        if await self._is_customer(principal.user_id):
            stmt = (
                select(Notification)
                .where(Notification.customer_id == principal.user_id)
                .order_by(Notification.created_at.desc())
                .limit(limit)
            )
            if unread_only:
                stmt = stmt.where(Notification.read_at.is_(None))
            rows = (await self.db.execute(stmt)).scalars().all()
            all_unread = (
                await self.db.execute(
                    select(Notification).where(
                        Notification.customer_id == principal.user_id,
                        Notification.read_at.is_(None),
                    )
                )
            ).scalars().all()
            return SystemNotificationListResponse(
                unread_count=len(all_unread),
                items=[
                    SystemNotificationItem(
                        id=n.id,
                        portal_scope="customer",
                        category=n.event_type,
                        severity="info",
                        title=n.title,
                        body=n.body,
                        action_url=n.action_url,
                        is_read=n.read_at is not None,
                        read_at=_ensure_utc(n.read_at),
                        created_at=_ensure_utc(n.created_at) or _utc_now(),
                    )
                    for n in rows
                ],
            )

        stmt_s = (
            select(StaffNotification)
            .where(StaffNotification.staff_id == principal.user_id)
            .order_by(StaffNotification.created_at.desc())
            .limit(limit)
        )
        if unread_only:
            stmt_s = stmt_s.where(StaffNotification.is_read.is_(False))
        s_rows = (await self.db.execute(stmt_s)).scalars().all()
        s_unread = (
            await self.db.execute(
                select(StaffNotification).where(
                    StaffNotification.staff_id == principal.user_id,
                    StaffNotification.is_read.is_(False),
                )
            )
        ).scalars().all()
        return SystemNotificationListResponse(
            unread_count=len(s_unread),
            items=[
                SystemNotificationItem(
                    id=n.id,
                    portal_scope="staff",
                    category=n.category,
                    severity=n.severity,
                    title=n.title,
                    body=n.body,
                    related_entity_type=n.related_entity_type,
                    related_entity_id=n.related_entity_id,
                    is_read=n.is_read,
                    read_at=_ensure_utc(n.read_at),
                    created_at=_ensure_utc(n.created_at) or _utc_now(),
                )
                for n in s_rows
            ],
        )

    async def get_unread_count(self, principal: CurrentPrincipal) -> int:
        if await self._is_customer(principal.user_id):
            rows = (
                await self.db.execute(
                    select(Notification).where(
                        Notification.customer_id == principal.user_id,
                        Notification.read_at.is_(None),
                    )
                )
            ).scalars().all()
            return len(rows)
        s_rows = (
            await self.db.execute(
                select(StaffNotification).where(
                    StaffNotification.staff_id == principal.user_id,
                    StaffNotification.is_read.is_(False),
                )
            )
        ).scalars().all()
        return len(s_rows)

    async def mark_read(self, principal: CurrentPrincipal, notification_id: UUID) -> None:
        now = _utc_now()
        if await self._is_customer(principal.user_id):
            n = (
                await self.db.execute(
                    select(Notification).where(
                        Notification.id == notification_id,
                        Notification.customer_id == principal.user_id,
                    )
                )
            ).scalar_one_or_none()
            if n is None:
                raise HTTPException(status_code=404, detail="Notification not found.")
            n.read_at = n.read_at or now
            await self.db.commit()
            return

        sn = (
            await self.db.execute(
                select(StaffNotification).where(
                    StaffNotification.id == notification_id,
                    StaffNotification.staff_id == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        if sn is None:
            raise HTTPException(status_code=404, detail="Notification not found.")
        sn.is_read = True
        sn.read_at = sn.read_at or now
        await self.db.commit()

    async def mark_all_read(self, principal: CurrentPrincipal) -> int:
        now = _utc_now()
        if await self._is_customer(principal.user_id):
            rows = (
                await self.db.execute(
                    select(Notification).where(
                        Notification.customer_id == principal.user_id,
                        Notification.read_at.is_(None),
                    )
                )
            ).scalars().all()
            for r in rows:
                r.read_at = now
            await self.db.commit()
            return len(rows)

        s_rows = (
            await self.db.execute(
                select(StaffNotification).where(
                    StaffNotification.staff_id == principal.user_id,
                    StaffNotification.is_read.is_(False),
                )
            )
        ).scalars().all()
        for sr in s_rows:
            sr.is_read = True
            sr.read_at = now
        await self.db.commit()
        return len(s_rows)

    # ------------------------------------------------------------------
    # Event-Driven Dispatch (Recipient Resolution + Template + Outbox)
    # ------------------------------------------------------------------

    async def _resolve_template(
        self, event_type: str, channel: str, language: str
    ) -> tuple[str, str]:
        tpl = (
            await self.db.execute(
                select(NotificationTemplate)
                .where(
                    NotificationTemplate.event_type == event_type,
                    NotificationTemplate.channel == channel,
                    NotificationTemplate.language == language,
                    NotificationTemplate.is_active.is_(True),
                )
                .order_by(NotificationTemplate.version.desc())
            )
        ).scalar_one_or_none()
        if tpl is None and language != "en":
            tpl = (
                await self.db.execute(
                    select(NotificationTemplate)
                    .where(
                        NotificationTemplate.event_type == event_type,
                        NotificationTemplate.channel == channel,
                        NotificationTemplate.language == "en",
                        NotificationTemplate.is_active.is_(True),
                    )
                    .order_by(NotificationTemplate.version.desc())
                )
            ).scalar_one_or_none()
        if tpl is not None:
            return tpl.subject, tpl.body
        return DEFAULT_TEMPLATES.get(
            event_type,
            (f"Notification: {event_type}", "An update occurred for {{claim_reference}}."),
        )

    async def dispatch_system_event(
        self, actor: StaffPrincipal, payload: SystemEventDispatchRequest
    ) -> SystemEventDispatchResponse:
        now = _utc_now()
        subj_tpl, body_tpl = await self._resolve_template(
            payload.event_type, "in_app", payload.language
        )
        rendered_title = render_safe_template(subj_tpl, payload.variables)[:160]
        rendered_body = render_safe_template(body_tpl, payload.variables)

        notified = 0
        outbox_created = 0
        skipped = 0

        if payload.recipient_scope == "customer":
            target_cust_id = payload.recipient_user_id
            if target_cust_id is None and payload.claim_id is not None:
                claim = (
                    await self.db.execute(select(Claim).where(Claim.id == payload.claim_id))
                ).scalar_one_or_none()
                if claim is not None:
                    target_cust_id = claim.customer_id
            if target_cust_id is None:
                raise HTTPException(
                    status_code=400,
                    detail="Unable to resolve customer recipient from claim or user ID.",
                )

            # Check customer preferences (critical notifications cannot be suppressed)
            pref = (
                await self.db.execute(
                    select(NotificationPreference).where(
                        NotificationPreference.customer_id == target_cust_id
                    )
                )
            ).scalar_one_or_none()
            if pref is not None and not pref.in_app_enabled and not payload.is_critical:
                skipped += 1
            else:
                existing = (
                    await self.db.execute(
                        select(Notification).where(
                            Notification.customer_id == target_cust_id,
                            Notification.channel == "in_app",
                            Notification.dedup_key == payload.dedup_key,
                        )
                    )
                ).scalar_one_or_none()
                if existing is not None:
                    skipped += 1
                else:
                    notif = Notification(
                        customer_id=target_cust_id,
                        channel="in_app",
                        event_type=payload.event_type,
                        dedup_key=payload.dedup_key,
                        title=rendered_title,
                        body=rendered_body,
                        action_url=payload.action_url,
                        delivery_status="delivered",
                    )
                    self.db.add(notif)
                    await self.db.flush()
                    outbox = NotificationOutbox(
                        customer_id=target_cust_id,
                        notification_id=notif.id,
                        channel="in_app",
                        event_type=payload.event_type,
                        category=payload.category,
                        is_critical=payload.is_critical,
                        dedup_key=payload.dedup_key,
                        title=rendered_title,
                        body=rendered_body,
                        why_received_reason=f"Triggered by {payload.event_type}",
                        source_reference_type="claim" if payload.claim_id else None,
                        source_reference_id=payload.claim_id,
                        action_url=payload.action_url,
                        status="delivered",
                        provider_name="in_app_database",
                        dispatched_at=now,
                        delivered_at=now,
                    )
                    self.db.add(outbox)
                    await self.db.flush()
                    await self._log_audit(
                        entity_type="notification",
                        entity_id=notif.id,
                        actor_user_id=actor.user_id,
                        actor_role=actor.role,
                        action="notification.dispatched",
                        details={"event_type": payload.event_type, "scope": "customer"},
                    )
                    notified += 1
                    outbox_created += 1
        else:
            # Resolve active staff / admin / super_admin recipients
            roles = {
                r.user_id: r.role
                for r in (await self.db.execute(select(UserRole))).scalars().all()
            }
            staff_rows = (await self.db.execute(select(StaffProfile))).scalars().all()
            targets: list[StaffProfile] = []
            for sp in staff_rows:
                if payload.recipient_user_id is not None and sp.id != payload.recipient_user_id:
                    continue
                if sp.account_status != "active":
                    if payload.recipient_user_id == sp.id:
                        skipped += 1
                    continue
                r = roles.get(sp.id, "staff")
                if payload.recipient_scope == "super_admin" and r != "super_admin":
                    continue
                if payload.recipient_scope == "admin" and r not in {"admin", "super_admin"}:
                    continue
                targets.append(sp)

            for sp in targets:
                sn = StaffNotification(
                    staff_id=sp.id,
                    category=payload.category,
                    title=rendered_title,
                    body=rendered_body,
                    severity=payload.severity,
                    related_entity_type="claim" if payload.claim_id else None,
                    related_entity_id=payload.claim_id,
                )
                self.db.add(sn)
                await self.db.flush()
                await self._log_audit(
                    entity_type="staff_notification",
                    entity_id=sn.id,
                    actor_user_id=actor.user_id,
                    actor_role=actor.role,
                    action="notification.dispatched",
                    details={"event_type": payload.event_type, "scope": payload.recipient_scope},
                )
                notified += 1

        await self.db.commit()
        return SystemEventDispatchResponse(
            event_type=payload.event_type,
            recipients_notified=notified,
            outbox_created=outbox_created,
            suppressed_or_skipped=skipped,
        )

    # ------------------------------------------------------------------
    # Admin Delivery Monitoring, Retries & Template Management
    # ------------------------------------------------------------------

    async def get_delivery_overview(self, limit: int = 50) -> AdminDeliveryOverviewResponse:
        now = _utc_now()
        rows = (
            await self.db.execute(
                select(NotificationOutbox).order_by(NotificationOutbox.created_at.desc())
            )
        ).scalars().all()

        channels: list[ChannelProviderStatusItem] = []
        mode_map = {
            "in_app": "database",
            "email": self.settings.email_provider_mode,
            "sms": self.settings.sms_provider_mode,
            "whatsapp": self.settings.whatsapp_provider_mode,
        }
        for ch in ("in_app", "email", "sms", "whatsapp"):
            configured = self.providers[ch].is_configured()
            channels.append(
                ChannelProviderStatusItem(
                    channel=ch,
                    configured=configured,
                    status="CONFIGURED" if configured else "NOT_CONFIGURED",
                    provider_mode=mode_map[ch],
                )
            )

        return AdminDeliveryOverviewResponse(
            generated_at=now,
            total_outbox=len(rows),
            queued_count=sum(1 for r in rows if r.status == "queued"),
            sent_count=sum(1 for r in rows if r.status == "sent"),
            delivered_count=sum(1 for r in rows if r.status == "delivered"),
            failed_count=sum(1 for r in rows if r.status == "failed"),
            unavailable_count=sum(1 for r in rows if r.status == "unavailable"),
            suppressed_count=sum(1 for r in rows if r.status == "suppressed"),
            channels=channels,
            recent_items=[_outbox_to_item(r) for r in rows[:limit]],
        )

    async def list_failed_deliveries(self) -> list[AdminOutboxDeliveryItem]:
        rows = (
            await self.db.execute(
                select(NotificationOutbox)
                .where(NotificationOutbox.status.in_(["failed", "unavailable"]))
                .order_by(NotificationOutbox.created_at.desc())
            )
        ).scalars().all()
        return [_outbox_to_item(r) for r in rows]

    async def retry_outbox_delivery(
        self, actor: StaffPrincipal, outbox_id: UUID
    ) -> AdminOutboxDeliveryItem:
        outbox = (
            await self.db.execute(
                select(NotificationOutbox).where(NotificationOutbox.id == outbox_id)
            )
        ).scalar_one_or_none()
        if outbox is None:
            raise HTTPException(status_code=404, detail="Outbox record not found.")

        adapter = self.providers.get(outbox.channel)
        if adapter is None or not adapter.is_configured():
            outbox.status = "unavailable"
            outbox.failure_reason = f"Channel '{outbox.channel}' provider is not configured."
        else:
            res = adapter.send(
                recipient=None,
                title=outbox.title,
                body=outbox.body,
                dedup_key=f"{outbox.dedup_key}:retry:{int(_utc_now().timestamp())}",
            )
            outbox.status = res.status
            outbox.provider_name = res.provider_name
            outbox.provider_message_id = res.provider_message_id
            outbox.failure_reason = res.detail if res.status in {"failed", "unavailable"} else None
            outbox.dispatched_at = _utc_now()
            if res.status == "delivered":
                outbox.delivered_at = _utc_now()

        prior_attempts = (
            await self.db.execute(
                select(NotificationDeliveryAttempt).where(
                    NotificationDeliveryAttempt.outbox_id == outbox.id
                )
            )
        ).scalars().all()
        self.db.add(
            NotificationDeliveryAttempt(
                outbox_id=outbox.id,
                customer_id=outbox.customer_id,
                channel=outbox.channel,
                provider_name=outbox.provider_name or "system",
                attempt_number=len(prior_attempts) + 1,
                provider_message_id=outbox.provider_message_id,
                status=outbox.status,
                error_detail=outbox.failure_reason,
            )
        )
        await self._log_audit(
            entity_type="notification_outbox",
            entity_id=outbox.id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="notification.retried",
            details={"new_status": outbox.status},
        )
        await self.db.commit()
        await self.db.refresh(outbox)
        return _outbox_to_item(outbox)

    async def list_templates(self) -> list[NotificationTemplateItem]:
        rows = (
            await self.db.execute(
                select(NotificationTemplate).order_by(
                    NotificationTemplate.event_type, NotificationTemplate.template_code
                )
            )
        ).scalars().all()
        return [_tpl_to_item(r) for r in rows]

    async def create_template(
        self, actor: StaffPrincipal, payload: NotificationTemplateCreateRequest
    ) -> NotificationTemplateItem:
        existing = (
            await self.db.execute(
                select(NotificationTemplate).where(
                    NotificationTemplate.template_code == payload.template_code
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Template '{payload.template_code}' already exists.",
            )
        tpl = NotificationTemplate(
            template_code=payload.template_code,
            event_type=payload.event_type,
            channel=payload.channel,
            language=payload.language,
            subject=payload.subject,
            body=payload.body,
            supported_variables_json=list(payload.supported_variables),
            version=1,
            is_active=payload.is_active,
            updated_by_id=actor.user_id,
        )
        self.db.add(tpl)
        await self.db.flush()
        await self._log_audit(
            entity_type="notification_template",
            entity_id=tpl.id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="notification_template.created",
            details={"template_code": tpl.template_code, "version": tpl.version},
        )
        await self.db.commit()
        await self.db.refresh(tpl)
        return _tpl_to_item(tpl)

    async def update_template(
        self,
        actor: StaffPrincipal,
        template_id: UUID,
        payload: NotificationTemplateUpdateRequest,
    ) -> NotificationTemplateItem:
        tpl = (
            await self.db.execute(
                select(NotificationTemplate).where(NotificationTemplate.id == template_id)
            )
        ).scalar_one_or_none()
        if tpl is None:
            raise HTTPException(status_code=404, detail="Notification template not found.")
        if payload.subject is not None:
            tpl.subject = payload.subject
        if payload.body is not None:
            tpl.body = payload.body
        if payload.supported_variables is not None:
            tpl.supported_variables_json = list(payload.supported_variables)
        if payload.is_active is not None:
            tpl.is_active = payload.is_active
        tpl.version += 1
        tpl.updated_by_id = actor.user_id
        await self._log_audit(
            entity_type="notification_template",
            entity_id=tpl.id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action="notification_template.updated",
            details={"template_code": tpl.template_code, "version": tpl.version},
        )
        await self.db.commit()
        await self.db.refresh(tpl)
        return _tpl_to_item(tpl)

"""Notification Centre, Preferences, Outbox & Signed Delivery Webhook Service."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import Notification
from app.modules.phase9.models import (
    NotificationDeliveryAttempt,
    NotificationOutbox,
    NotificationPreference,
    NotificationWebhookEvent,
)
from app.modules.phase9.providers import (
    build_channel_providers,
    verify_notification_webhook_signature,
)
from app.modules.phase9.schemas import (
    ChannelAvailabilityResponse,
    MarkAllReadResponse,
    NotificationCenterResponse,
    NotificationDeliveryAttemptResponse,
    NotificationDetailResponse,
    NotificationItemResponse,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdateRequest,
    NotificationWebhookAckResponse,
)

CATEGORY_TO_PREF_FIELD = {
    "claims": "claims_updates",
    "payments": "payment_reminders",
    "renewals": "renewal_reminders",
    "documents": "document_alerts",
    "repairs": "repair_roadside_alerts",
    "grievances": "grievance_updates",
    "security": "security_alerts",
    "marketing": "marketing_updates",
}


class NotificationsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.settings = get_settings()
        self.providers = build_channel_providers(self.settings)

    def _channel_availability(self) -> list[ChannelAvailabilityResponse]:
        result: list[ChannelAvailabilityResponse] = []
        for ch in ("in_app", "email", "sms", "whatsapp"):
            adapter = self.providers[ch]
            configured = adapter.is_configured()
            sample = adapter.send(recipient=None, title="", body="", dedup_key="probe")
            result.append(
                ChannelAvailabilityResponse(
                    channel=ch,
                    configured=configured,
                    status="available" if configured else "unavailable",
                    reason=sample.detail,
                )
            )
        return result

    async def get_or_create_preferences(self, customer_id: UUID) -> NotificationPreference:
        res = await self.db.execute(
            select(NotificationPreference).where(NotificationPreference.customer_id == customer_id)
        )
        pref = res.scalar_one_or_none()
        if pref is None:
            pref = NotificationPreference(customer_id=customer_id)
            self.db.add(pref)
            await self.db.commit()
            await self.db.refresh(pref)
        return pref

    async def get_preferences_response(
        self, principal: CurrentPrincipal
    ) -> NotificationPreferenceResponse:
        pref = await self.get_or_create_preferences(principal.user_id)
        return NotificationPreferenceResponse(
            in_app_enabled=pref.in_app_enabled,
            email_enabled=pref.email_enabled,
            sms_enabled=pref.sms_enabled,
            whatsapp_enabled=pref.whatsapp_enabled,
            claims_updates=pref.claims_updates,
            payment_reminders=pref.payment_reminders,
            renewal_reminders=pref.renewal_reminders,
            document_alerts=pref.document_alerts,
            repair_roadside_alerts=pref.repair_roadside_alerts,
            grievance_updates=pref.grievance_updates,
            security_alerts=pref.security_alerts,
            marketing_updates=pref.marketing_updates,
            quiet_hours_start=pref.quiet_hours_start,
            quiet_hours_end=pref.quiet_hours_end,
            timezone=pref.timezone,
            updated_at=pref.updated_at,
            channel_availability=self._channel_availability(),
        )

    async def update_preferences(
        self,
        principal: CurrentPrincipal,
        payload: NotificationPreferenceUpdateRequest,
    ) -> NotificationPreferenceResponse:
        pref = await self.get_or_create_preferences(principal.user_id)
        updates = payload.model_dump(exclude_unset=True)
        for field_name, value in updates.items():
            setattr(pref, field_name, value)
        # Critical security alerts remain active in-app even if optional channels change.
        pref.in_app_enabled = True
        await self.db.commit()
        await self.db.refresh(pref)
        return await self.get_preferences_response(principal)

    async def list_notifications(
        self,
        principal: CurrentPrincipal,
        *,
        unread_only: bool = False,
        channel: str | None = None,
        event_type: str | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> NotificationCenterResponse:
        base_stmt = select(Notification).where(Notification.customer_id == principal.user_id)
        if unread_only:
            base_stmt = base_stmt.where(Notification.read_at.is_(None))
        if channel:
            base_stmt = base_stmt.where(Notification.channel == channel)
        if event_type:
            base_stmt = base_stmt.where(Notification.event_type == event_type)

        count_res = await self.db.execute(
            select(func.count()).select_from(base_stmt.subquery())
        )
        total_count = int(count_res.scalar() or 0)

        unread_res = await self.db.execute(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.customer_id == principal.user_id,
                Notification.read_at.is_(None),
            )
        )
        unread_count = int(unread_res.scalar() or 0)

        rows_res = await self.db.execute(
            base_stmt.order_by(desc(Notification.created_at)).offset(offset).limit(limit)
        )
        notifications = list(rows_res.scalars().all())

        # Enrich with outbox provenance ("Why did I receive this?")
        notif_ids = [n.id for n in notifications]
        outbox_by_notif: dict[UUID, NotificationOutbox] = {}
        if notif_ids:
            ob_res = await self.db.execute(
                select(NotificationOutbox).where(
                    NotificationOutbox.customer_id == principal.user_id,
                    NotificationOutbox.notification_id.in_(notif_ids),
                )
            )
            for ob_item in ob_res.scalars().all():
                if ob_item.notification_id is not None:
                    outbox_by_notif[ob_item.notification_id] = ob_item

        items = []
        for n in notifications:
            ob = outbox_by_notif.get(n.id)
            items.append(
                NotificationItemResponse(
                    id=n.id,
                    channel=n.channel,
                    event_type=n.event_type,
                    title=n.title,
                    body=n.body,
                    action_url=n.action_url,
                    delivery_status=n.delivery_status,
                    read_at=n.read_at,
                    created_at=n.created_at,
                    why_received_reason=(
                        ob.why_received_reason
                        if ob is not None
                        else f"Account activity notification for {n.event_type.replace('_', ' ')}."
                    ),
                    source_reference_type=ob.source_reference_type if ob is not None else None,
                    source_reference_id=ob.source_reference_id if ob is not None else None,
                )
            )

        return NotificationCenterResponse(
            items=items,
            unread_count=unread_count,
            total_count=total_count,
            channel_availability=self._channel_availability(),
        )

    async def get_notification_detail(
        self,
        principal: CurrentPrincipal,
        notification_id: UUID,
    ) -> NotificationDetailResponse:
        res = await self.db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.customer_id == principal.user_id,
            )
        )
        notif = res.scalar_one_or_none()
        if notif is None:
            raise AppError("NOTIFICATION_NOT_FOUND", "Notification not found.", status.HTTP_404_NOT_FOUND)

        ob_res = await self.db.execute(
            select(NotificationOutbox).where(
                NotificationOutbox.customer_id == principal.user_id,
                NotificationOutbox.notification_id == notif.id,
            )
        )
        outbox = ob_res.scalar_one_or_none()

        attempts: list[NotificationDeliveryAttemptResponse] = []
        if outbox is not None:
            att_res = await self.db.execute(
                select(NotificationDeliveryAttempt)
                .where(
                    NotificationDeliveryAttempt.outbox_id == outbox.id,
                    NotificationDeliveryAttempt.customer_id == principal.user_id,
                )
                .order_by(NotificationDeliveryAttempt.attempt_number)
            )
            attempts = [
                NotificationDeliveryAttemptResponse(
                    id=a.id,
                    channel=a.channel,
                    provider_name=a.provider_name,
                    attempt_number=a.attempt_number,
                    status=a.status,
                    provider_response_code=a.provider_response_code,
                    error_detail=a.error_detail,
                    created_at=a.created_at,
                )
                for a in att_res.scalars().all()
            ]

        why = (
            outbox.why_received_reason
            if outbox is not None
            else f"Sent for account event '{notif.event_type}'."
        )
        return NotificationDetailResponse(
            notification=NotificationItemResponse(
                id=notif.id,
                channel=notif.channel,
                event_type=notif.event_type,
                title=notif.title,
                body=notif.body,
                action_url=notif.action_url,
                delivery_status=notif.delivery_status,
                read_at=notif.read_at,
                created_at=notif.created_at,
                why_received_reason=why,
                source_reference_type=outbox.source_reference_type if outbox else None,
                source_reference_id=outbox.source_reference_id if outbox else None,
            ),
            why_received_reason=why,
            source_reference_type=outbox.source_reference_type if outbox else None,
            source_reference_id=outbox.source_reference_id if outbox else None,
            delivery_attempts=attempts,
        )

    async def mark_read(
        self, principal: CurrentPrincipal, notification_id: UUID
    ) -> NotificationItemResponse:
        res = await self.db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.customer_id == principal.user_id,
            )
        )
        notif = res.scalar_one_or_none()
        if notif is None:
            raise AppError("NOTIFICATION_NOT_FOUND", "Notification not found.", status.HTTP_404_NOT_FOUND)
        if notif.read_at is None:
            notif.read_at = datetime.now(UTC)
            await self.db.commit()
            await self.db.refresh(notif)
        return NotificationItemResponse(
            id=notif.id,
            channel=notif.channel,
            event_type=notif.event_type,
            title=notif.title,
            body=notif.body,
            action_url=notif.action_url,
            delivery_status=notif.delivery_status,
            read_at=notif.read_at,
            created_at=notif.created_at,
        )

    async def mark_all_read(self, principal: CurrentPrincipal) -> MarkAllReadResponse:
        now = datetime.now(UTC)
        res = await self.db.execute(
            update(Notification)
            .where(
                Notification.customer_id == principal.user_id,
                Notification.read_at.is_(None),
            )
            .values(read_at=now)
        )
        await self.db.commit()
        return MarkAllReadResponse(marked_count=int(getattr(res, "rowcount", 0) or 0))

    async def dispatch_customer_notification(
        self,
        *,
        customer_id: UUID,
        event_type: str,
        category: str,
        dedup_key: str,
        title: str,
        body: str,
        why_received_reason: str,
        source_reference_type: str | None = None,
        source_reference_id: UUID | None = None,
        action_url: str | None = None,
        is_critical: bool = False,
        channels: tuple[str, ...] = ("in_app",),
        recipient_email: str | None = None,
        recipient_phone: str | None = None,
    ) -> list[NotificationOutbox]:
        """Idempotently enqueue and dispatch notifications across requested channels."""
        pref = await self.get_or_create_preferences(customer_id)
        if recipient_phone is None:
            from app.modules.identity.models import CustomerProfile

            prof_res = await self.db.execute(
                select(CustomerProfile.phone_e164).where(CustomerProfile.id == customer_id)
            )
            recipient_phone = prof_res.scalar_one_or_none()
        pref_field = CATEGORY_TO_PREF_FIELD.get(category)
        category_allowed = True if is_critical else bool(getattr(pref, pref_field, True) if pref_field else True)

        outbox_rows: list[NotificationOutbox] = []
        now = datetime.now(UTC)

        for channel in channels:
            existing_res = await self.db.execute(
                select(NotificationOutbox).where(
                    NotificationOutbox.customer_id == customer_id,
                    NotificationOutbox.channel == channel,
                    NotificationOutbox.dedup_key == dedup_key,
                )
            )
            existing = existing_res.scalar_one_or_none()
            if existing is not None:
                outbox_rows.append(existing)
                continue

            channel_enabled = (
                True
                if channel == "in_app" and is_critical
                else bool(getattr(pref, f"{channel}_enabled", False))
            )

            notif_id: UUID | None = None
            if channel == "in_app" and (category_allowed or is_critical):
                existing_notif_res = await self.db.execute(
                    select(Notification).where(
                        Notification.customer_id == customer_id,
                        Notification.channel == "in_app",
                        Notification.dedup_key == dedup_key,
                    )
                )
                notif = existing_notif_res.scalar_one_or_none()
                if notif is None:
                    notif = Notification(
                        customer_id=customer_id,
                        channel="in_app",
                        event_type=event_type,
                        dedup_key=dedup_key,
                        title=title,
                        body=body,
                        action_url=action_url,
                        delivery_status="delivered",
                    )
                    self.db.add(notif)
                    await self.db.flush()
                notif_id = notif.id

            if not category_allowed or not channel_enabled:
                outbox = NotificationOutbox(
                    customer_id=customer_id,
                    notification_id=notif_id,
                    channel=channel,
                    event_type=event_type,
                    category=category,
                    is_critical=is_critical,
                    dedup_key=dedup_key,
                    title=title,
                    body=body,
                    why_received_reason=why_received_reason,
                    source_reference_type=source_reference_type,
                    source_reference_id=source_reference_id,
                    action_url=action_url,
                    status="suppressed",
                    failure_reason="Suppressed by customer communication preferences.",
                )
                self.db.add(outbox)
                await self.db.flush()
                outbox_rows.append(outbox)
                continue

            adapter = self.providers[channel]
            recipient = (
                recipient_email
                if channel == "email"
                else (recipient_phone if channel in {"sms", "whatsapp"} else None)
            )
            try:
                result = adapter.send(recipient=recipient, title=title, body=body, dedup_key=dedup_key)
            except Exception as exc:
                from app.modules.phase9.providers import ChannelDeliveryResult

                result = ChannelDeliveryResult(
                    status="failed",
                    provider_name=getattr(adapter, "channel", channel),
                    provider_message_id=None,
                    response_code="DISPATCH_EXCEPTION",
                    detail=f"Provider dispatch failed ({type(exc).__name__}).",
                )

            outbox = NotificationOutbox(
                customer_id=customer_id,
                notification_id=notif_id,
                channel=channel,
                event_type=event_type,
                category=category,
                is_critical=is_critical,
                dedup_key=dedup_key,
                title=title,
                body=body,
                why_received_reason=why_received_reason,
                source_reference_type=source_reference_type,
                source_reference_id=source_reference_id,
                action_url=action_url,
                status=result.status,
                provider_name=result.provider_name,
                provider_message_id=result.provider_message_id,
                failure_reason=None if result.status == "delivered" else result.detail,
                dispatched_at=now if result.status in {"sent", "delivered"} else None,
                delivered_at=now if result.status == "delivered" else None,
            )
            self.db.add(outbox)
            await self.db.flush()

            attempt = NotificationDeliveryAttempt(
                outbox_id=outbox.id,
                customer_id=customer_id,
                channel=channel,
                provider_name=result.provider_name,
                attempt_number=1,
                status=result.status,
                provider_response_code=result.response_code,
                provider_message_id=result.provider_message_id,
                error_detail=None if result.status == "delivered" else result.detail,
            )
            self.db.add(attempt)
            outbox_rows.append(outbox)

        await self.db.commit()
        return outbox_rows

    async def process_delivery_webhook(
        self,
        *,
        provider_name: str,
        raw_body: bytes,
        signature_header: str | None,
        payload: dict[str, Any],
    ) -> NotificationWebhookAckResponse:
        if not verify_notification_webhook_signature(
            self.settings.notification_webhook_secret,
            raw_body,
            signature_header,
        ):
            raise AppError(
                "INVALID_WEBHOOK_SIGNATURE",
                "Notification provider webhook signature verification failed.",
                status.HTTP_401_UNAUTHORIZED,
            )

        provider_event_id = str(
            payload.get("event_id")
            or payload.get("id")
            or payload.get("message-id")
            or payload.get("messageId")
            or ""
        ).strip()
        event_type = str(payload.get("event_type") or payload.get("event") or "").strip().lower()
        provider_message_id = str(
            payload.get("provider_message_id")
            or payload.get("message-id")
            or payload.get("messageId")
            or ""
        ).strip()
        if not provider_event_id or not event_type:
            raise AppError(
                "INVALID_WEBHOOK_PAYLOAD",
                "Webhook payload must include event_id and event_type.",
                status.HTTP_400_BAD_REQUEST,
            )

        existing = await self.db.execute(
            select(NotificationWebhookEvent).where(
                NotificationWebhookEvent.provider_name == provider_name,
                NotificationWebhookEvent.provider_event_id == provider_event_id,
            )
        )
        if existing.scalar_one_or_none() is not None:
            return NotificationWebhookAckResponse(
                status="duplicate_ignored",
                provider_event_id=provider_event_id,
            )

        now = datetime.now(UTC)
        event = NotificationWebhookEvent(
            provider_name=provider_name,
            provider_event_id=provider_event_id,
            event_type=event_type,
            signature_verified=True,
            payload_json=payload,
            processed_status="processed",
            processed_at=now,
        )
        self.db.add(event)

        if provider_message_id:
            ob_res = await self.db.execute(
                select(NotificationOutbox).where(
                    NotificationOutbox.provider_message_id == provider_message_id
                )
            )
            outbox = ob_res.scalar_one_or_none()
            if outbox is not None:
                if event_type in {"delivered", "message.delivered", "opened", "click"}:
                    outbox.status = "delivered"
                    outbox.delivered_at = now
                elif event_type in {"sent", "request"}:
                    if outbox.status == "queued":
                        outbox.status = "sent"
                elif event_type in {
                    "failed",
                    "bounced",
                    "soft_bounce",
                    "hard_bounce",
                    "blocked",
                    "invalid_email",
                    "undelivered",
                }:
                    outbox.status = "failed"
                    outbox.failure_reason = str(payload.get("reason") or f"Provider delivery event: {event_type}")

        await self.db.commit()
        return NotificationWebhookAckResponse(
            status="processed",
            provider_event_id=provider_event_id,
        )

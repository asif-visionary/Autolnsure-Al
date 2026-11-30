"""Grievance Management, Escalation, Visibility-Split Messaging & Feedback Service."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import Claim, Policy
from app.modules.documents.models import Document
from app.modules.payments.models import Payment
from app.modules.phase9.models import (
    Grievance,
    GrievanceAttachment,
    GrievanceEvent,
    GrievanceMessage,
)
from app.modules.phase9.notifications_service import NotificationsService
from app.modules.phase9.providers import get_external_grievance_status
from app.modules.phase9.schemas import (
    GrievanceAttachmentCreateRequest,
    GrievanceAttachmentResponse,
    GrievanceCreateRequest,
    GrievanceDetailResponse,
    GrievanceEscalateRequest,
    GrievanceEventResponse,
    GrievanceFeedbackRequest,
    GrievanceListResponse,
    GrievanceMessageCreateRequest,
    GrievanceMessageResponse,
    GrievanceSummaryResponse,
)
from app.modules.services.models import SupportTicket

REGULATOR_GUIDANCE = {
    "platform_sla_note": "AutoInsure AI targets acknowledgement within 24 hours and resolution within 15 days.",
    "bima_bharosa_portal": "https://bimabharosa.irdai.gov.in",
    "bima_bharosa_note": "IRDAI Bima Bharosa (IGMS) is the official regulator grievance portal if an insurer grievance remains unresolved.",
    "ombudsman_portal": "https://www.cioins.co.in",
    "ombudsman_note": "Council for Insurance Ombudsmen (CIO) handles unresolved personal-lines motor insurance disputes after insurer grievance review.",
}


class GrievancesService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.settings = get_settings()

    async def _verify_related_ownership(
        self, customer_id: UUID, payload: GrievanceCreateRequest
    ) -> None:
        if payload.related_claim_id is not None:
            res = await self.db.execute(
                select(Claim.id).where(
                    Claim.id == payload.related_claim_id,
                    Claim.customer_id == customer_id,
                )
            )
            if res.scalar_one_or_none() is None:
                raise AppError("CLAIM_NOT_FOUND", "Related claim not found.", status.HTTP_404_NOT_FOUND)

        if payload.related_policy_id is not None:
            res = await self.db.execute(
                select(Policy.id).where(
                    Policy.id == payload.related_policy_id,
                    Policy.customer_id == customer_id,
                )
            )
            if res.scalar_one_or_none() is None:
                raise AppError("POLICY_NOT_FOUND", "Related policy not found.", status.HTTP_404_NOT_FOUND)

        if payload.related_payment_id is not None:
            res = await self.db.execute(
                select(Payment.id).where(
                    Payment.id == payload.related_payment_id,
                    Payment.customer_id == customer_id,
                )
            )
            if res.scalar_one_or_none() is None:
                raise AppError("PAYMENT_NOT_FOUND", "Related payment not found.", status.HTTP_404_NOT_FOUND)

        if payload.related_ticket_id is not None:
            res = await self.db.execute(
                select(SupportTicket.id).where(
                    SupportTicket.id == payload.related_ticket_id,
                    SupportTicket.customer_id == customer_id,
                )
            )
            if res.scalar_one_or_none() is None:
                raise AppError("TICKET_NOT_FOUND", "Related support ticket not found.", status.HTTP_404_NOT_FOUND)

    async def _get_owned_grievance(self, customer_id: UUID, grievance_id: UUID) -> Grievance:
        res = await self.db.execute(
            select(Grievance).where(
                Grievance.id == grievance_id,
                Grievance.customer_id == customer_id,
            )
        )
        grievance = res.scalar_one_or_none()
        if grievance is None:
            raise AppError("GRIEVANCE_NOT_FOUND", "Grievance not found.", status.HTTP_404_NOT_FOUND)
        return grievance

    async def _build_detail(self, grievance: Grievance) -> GrievanceDetailResponse:
        events_res = await self.db.execute(
            select(GrievanceEvent)
            .where(
                GrievanceEvent.grievance_id == grievance.id,
                GrievanceEvent.customer_id == grievance.customer_id,
            )
            .order_by(GrievanceEvent.created_at)
        )
        # Strict visibility-split: never return internal_only staff notes to customer
        msgs_res = await self.db.execute(
            select(GrievanceMessage)
            .where(
                GrievanceMessage.grievance_id == grievance.id,
                GrievanceMessage.customer_id == grievance.customer_id,
                GrievanceMessage.visibility == "customer_visible",
            )
            .order_by(GrievanceMessage.created_at)
        )
        att_res = await self.db.execute(
            select(GrievanceAttachment)
            .where(
                GrievanceAttachment.grievance_id == grievance.id,
                GrievanceAttachment.customer_id == grievance.customer_id,
            )
            .order_by(GrievanceAttachment.created_at)
        )
        _, external_note = get_external_grievance_status(self.settings)
        return GrievanceDetailResponse(
            id=grievance.id,
            grievance_reference=grievance.grievance_reference,
            category=grievance.category,
            subject=grievance.subject,
            description=grievance.description,
            status=grievance.status,
            priority=grievance.priority,
            escalation_level=grievance.escalation_level,
            grievance_officer_team=grievance.grievance_officer_team,
            external_insurer_status=grievance.external_insurer_status,
            external_insurer_status_note=external_note,
            external_insurer_reference=grievance.external_insurer_reference,
            related_claim_id=grievance.related_claim_id,
            related_policy_id=grievance.related_policy_id,
            related_payment_id=grievance.related_payment_id,
            related_ticket_id=grievance.related_ticket_id,
            sla_due_at=grievance.sla_due_at,
            acknowledged_at=grievance.acknowledged_at,
            escalated_at=grievance.escalated_at,
            resolved_at=grievance.resolved_at,
            closed_at=grievance.closed_at,
            resolution_summary=grievance.resolution_summary,
            feedback_rating=grievance.feedback_rating,
            feedback_comment=grievance.feedback_comment,
            created_at=grievance.created_at,
            updated_at=grievance.updated_at,
            events=[
                GrievanceEventResponse(
                    id=e.id,
                    event_type=e.event_type,
                    from_status=e.from_status,
                    to_status=e.to_status,
                    actor_type=e.actor_type,
                    description=e.description,
                    created_at=e.created_at,
                )
                for e in events_res.scalars().all()
            ],
            messages=[
                GrievanceMessageResponse(
                    id=m.id,
                    sender_type=m.sender_type,
                    message=m.message,
                    created_at=m.created_at,
                )
                for m in msgs_res.scalars().all()
            ],
            attachments=[
                GrievanceAttachmentResponse(
                    id=a.id,
                    document_id=a.document_id,
                    file_name=a.file_name,
                    mime_type=a.mime_type,
                    size_bytes=a.size_bytes,
                    created_at=a.created_at,
                )
                for a in att_res.scalars().all()
            ],
        )

    async def list_grievances(
        self,
        principal: CurrentPrincipal,
        *,
        status_filter: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> GrievanceListResponse:
        stmt = select(Grievance).where(Grievance.customer_id == principal.user_id)
        if status_filter:
            stmt = stmt.where(Grievance.status == status_filter)

        count_res = await self.db.execute(select(func.count()).select_from(stmt.subquery()))
        total_count = int(count_res.scalar() or 0)

        rows_res = await self.db.execute(
            stmt.order_by(desc(Grievance.updated_at)).offset(offset).limit(limit)
        )
        items = [
            GrievanceSummaryResponse(
                id=g.id,
                grievance_reference=g.grievance_reference,
                category=g.category,
                subject=g.subject,
                status=g.status,
                priority=g.priority,
                escalation_level=g.escalation_level,
                external_insurer_status=g.external_insurer_status,
                sla_due_at=g.sla_due_at,
                created_at=g.created_at,
                updated_at=g.updated_at,
            )
            for g in rows_res.scalars().all()
        ]
        return GrievanceListResponse(
            items=items,
            total_count=total_count,
            regulator_guidance=REGULATOR_GUIDANCE,
        )

    async def create_grievance(
        self, principal: CurrentPrincipal, payload: GrievanceCreateRequest
    ) -> GrievanceDetailResponse:
        existing_res = await self.db.execute(
            select(Grievance).where(
                Grievance.customer_id == principal.user_id,
                Grievance.idempotency_key == payload.idempotency_key,
            )
        )
        existing = existing_res.scalar_one_or_none()
        if existing is not None:
            return await self._build_detail(existing)

        await self._verify_related_ownership(principal.user_id, payload)
        ext_status, _ = get_external_grievance_status(self.settings)
        now = datetime.now(UTC)
        ref = f"GRV-{now.year}-{uuid4().hex[:6].upper()}"

        grievance = Grievance(
            grievance_reference=ref,
            customer_id=principal.user_id,
            category=payload.category,
            subject=payload.subject.strip(),
            description=payload.description.strip(),
            priority=payload.priority,
            related_claim_id=payload.related_claim_id,
            related_policy_id=payload.related_policy_id,
            related_payment_id=payload.related_payment_id,
            related_ticket_id=payload.related_ticket_id,
            status="submitted",
            escalation_level="level_1_support",
            grievance_officer_team="Customer Grievance Desk (L1)",
            external_insurer_status=ext_status,
            sla_due_at=now + timedelta(days=15),
            idempotency_key=payload.idempotency_key,
        )
        self.db.add(grievance)
        await self.db.flush()

        self.db.add(
            GrievanceEvent(
                grievance_id=grievance.id,
                customer_id=principal.user_id,
                event_type="grievance_submitted",
                from_status=None,
                to_status="submitted",
                actor_type="customer",
                actor_reference=str(principal.user_id),
                description=f"Grievance {ref} submitted under category '{payload.category}'.",
            )
        )
        self.db.add(
            GrievanceMessage(
                grievance_id=grievance.id,
                customer_id=principal.user_id,
                sender_type="customer",
                sender_reference=str(principal.user_id),
                message=payload.description.strip(),
                visibility="customer_visible",
            )
        )
        await self.db.commit()
        await self.db.refresh(grievance)

        await NotificationsService(self.db).dispatch_customer_notification(
            customer_id=principal.user_id,
            event_type="grievance_submitted",
            category="grievances",
            dedup_key=f"grievance_submitted:{grievance.id}",
            title=f"Grievance {ref} registered",
            body=f"Your grievance '{grievance.subject}' has been recorded with target SLA {grievance.sla_due_at.strftime('%d %b %Y') if grievance.sla_due_at else '15 days'}.",
            why_received_reason=f"Triggered when you submitted grievance {ref}.",
            source_reference_type="grievance",
            source_reference_id=grievance.id,
            action_url="/grievances",
            is_critical=True,
            channels=("in_app",),
        )
        return await self._build_detail(grievance)

    async def get_grievance_detail(
        self, principal: CurrentPrincipal, grievance_id: UUID
    ) -> GrievanceDetailResponse:
        grievance = await self._get_owned_grievance(principal.user_id, grievance_id)
        return await self._build_detail(grievance)

    async def add_message(
        self,
        principal: CurrentPrincipal,
        grievance_id: UUID,
        payload: GrievanceMessageCreateRequest,
    ) -> GrievanceDetailResponse:
        grievance = await self._get_owned_grievance(principal.user_id, grievance_id)
        if grievance.status == "closed":
            raise AppError(
                "GRIEVANCE_CLOSED",
                "Closed grievances cannot receive new messages without reopening first.",
                status.HTTP_409_CONFLICT,
            )
        self.db.add(
            GrievanceMessage(
                grievance_id=grievance.id,
                customer_id=principal.user_id,
                sender_type="customer",
                sender_reference=str(principal.user_id),
                message=payload.message.strip(),
                visibility="customer_visible",
            )
        )
        if grievance.status == "awaiting_customer":
            prev = grievance.status
            grievance.status = "under_review"
            self.db.add(
                GrievanceEvent(
                    grievance_id=grievance.id,
                    customer_id=principal.user_id,
                    event_type="customer_replied",
                    from_status=prev,
                    to_status="under_review",
                    actor_type="customer",
                    actor_reference=str(principal.user_id),
                    description="Customer provided requested response; grievance returned to review.",
                )
            )
        await self.db.commit()
        await self.db.refresh(grievance)
        return await self._build_detail(grievance)

    async def add_attachment(
        self,
        principal: CurrentPrincipal,
        grievance_id: UUID,
        payload: GrievanceAttachmentCreateRequest,
    ) -> GrievanceDetailResponse:
        grievance = await self._get_owned_grievance(principal.user_id, grievance_id)
        if payload.document_id is not None:
            doc_res = await self.db.execute(
                select(Document.id).where(
                    Document.id == payload.document_id,
                    Document.customer_id == principal.user_id,
                )
            )
            if doc_res.scalar_one_or_none() is None:
                raise AppError("DOCUMENT_NOT_FOUND", "Referenced document not found.", status.HTTP_404_NOT_FOUND)

        self.db.add(
            GrievanceAttachment(
                grievance_id=grievance.id,
                customer_id=principal.user_id,
                document_id=payload.document_id,
                file_name=payload.file_name.strip(),
                mime_type=payload.mime_type.strip(),
                size_bytes=payload.size_bytes,
            )
        )
        self.db.add(
            GrievanceEvent(
                grievance_id=grievance.id,
                customer_id=principal.user_id,
                event_type="attachment_added",
                from_status=grievance.status,
                to_status=grievance.status,
                actor_type="customer",
                actor_reference=str(principal.user_id),
                description=f"Attached supporting file '{payload.file_name.strip()}'.",
            )
        )
        await self.db.commit()
        await self.db.refresh(grievance)
        return await self._build_detail(grievance)

    async def escalate_grievance(
        self,
        principal: CurrentPrincipal,
        grievance_id: UUID,
        payload: GrievanceEscalateRequest,
    ) -> GrievanceDetailResponse:
        grievance = await self._get_owned_grievance(principal.user_id, grievance_id)
        if grievance.status == "closed":
            raise AppError(
                "GRIEVANCE_CLOSED",
                "Cannot escalate a closed grievance; reopen it first.",
                status.HTTP_409_CONFLICT,
            )

        next_level_map = {
            "level_1_support": ("level_2_grievance_officer", "Grievance Redressal Officer (L2)"),
            "level_2_grievance_officer": ("level_3_principal_officer", "Principal Grievance Officer (L3)"),
        }
        if grievance.escalation_level not in next_level_map:
            raise AppError(
                "MAX_ESCALATION_REACHED",
                "Grievance is already at the highest internal escalation tier (Principal Grievance Officer).",
                status.HTTP_409_CONFLICT,
            )

        next_level, next_team = next_level_map[grievance.escalation_level]
        prev_status = grievance.status
        now = datetime.now(UTC)
        grievance.escalation_level = next_level
        grievance.grievance_officer_team = next_team
        grievance.status = "escalated"
        grievance.priority = "high" if grievance.priority == "normal" else grievance.priority
        grievance.escalated_at = now

        self.db.add(
            GrievanceEvent(
                grievance_id=grievance.id,
                customer_id=principal.user_id,
                event_type="grievance_escalated",
                from_status=prev_status,
                to_status="escalated",
                actor_type="customer",
                actor_reference=str(principal.user_id),
                description=f"Escalated to {next_team}. Reason: {payload.reason.strip()}",
            )
        )
        await self.db.commit()
        await self.db.refresh(grievance)

        await NotificationsService(self.db).dispatch_customer_notification(
            customer_id=principal.user_id,
            event_type="grievance_escalated",
            category="grievances",
            dedup_key=f"grievance_escalated:{grievance.id}:{next_level}",
            title=f"Grievance {grievance.grievance_reference} escalated",
            body=f"Escalated to {next_team}.",
            why_received_reason=f"Triggered when you escalated grievance {grievance.grievance_reference}.",
            source_reference_type="grievance",
            source_reference_id=grievance.id,
            action_url="/grievances",
            is_critical=True,
            channels=("in_app",),
        )
        return await self._build_detail(grievance)

    async def reopen_grievance(
        self, principal: CurrentPrincipal, grievance_id: UUID
    ) -> GrievanceDetailResponse:
        grievance = await self._get_owned_grievance(principal.user_id, grievance_id)
        if grievance.status not in {"resolved", "closed"}:
            raise AppError(
                "GRIEVANCE_NOT_REOPENABLE",
                "Only resolved or closed grievances can be reopened.",
                status.HTTP_409_CONFLICT,
            )
        prev = grievance.status
        grievance.status = "reopened"
        self.db.add(
            GrievanceEvent(
                grievance_id=grievance.id,
                customer_id=principal.user_id,
                event_type="grievance_reopened",
                from_status=prev,
                to_status="reopened",
                actor_type="customer",
                actor_reference=str(principal.user_id),
                description="Customer reopened grievance for further review.",
            )
        )
        await self.db.commit()
        await self.db.refresh(grievance)
        return await self._build_detail(grievance)

    async def submit_feedback(
        self,
        principal: CurrentPrincipal,
        grievance_id: UUID,
        payload: GrievanceFeedbackRequest,
    ) -> GrievanceDetailResponse:
        grievance = await self._get_owned_grievance(principal.user_id, grievance_id)
        if grievance.status not in {"resolved", "closed"}:
            raise AppError(
                "GRIEVANCE_NOT_RESOLVED",
                "Feedback can only be submitted after a grievance is resolved or closed.",
                status.HTTP_409_CONFLICT,
            )
        grievance.feedback_rating = payload.rating
        grievance.feedback_comment = payload.comment.strip() if payload.comment else None
        self.db.add(
            GrievanceEvent(
                grievance_id=grievance.id,
                customer_id=principal.user_id,
                event_type="feedback_submitted",
                from_status=grievance.status,
                to_status=grievance.status,
                actor_type="customer",
                actor_reference=str(principal.user_id),
                description=f"Customer rated grievance resolution {payload.rating}/5.",
            )
        )
        await self.db.commit()
        await self.db.refresh(grievance)
        return await self._build_detail(grievance)

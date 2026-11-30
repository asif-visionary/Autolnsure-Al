"""Async repository for Phase 7 Services & Support with strict customer ownership scoping."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Notification, Policy, Vehicle
from app.modules.documents.models import Document
from app.modules.payments.models import Payment
from app.modules.services.models import (
    Garage,
    GarageServiceItem,
    InsurerGarageNetwork,
    RepairApproval,
    RepairEstimate,
    RepairEvent,
    RepairJob,
    RoadsideAssistanceRequest,
    RoadsideProviderAssignment,
    RoadsideServiceEvent,
    ServiceIntegrationEvent,
    SupportTicket,
    SupportTicketAttachment,
    SupportTicketMessage,
    SurveyorAppointment,
    SurveyorAssignment,
    VehicleDelivery,
)


class ServicesRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # -----------------------------------------------------------------------
    # Cross-module ownership lookups
    # -----------------------------------------------------------------------
    async def get_claim_for_customer(self, customer_id: UUID, claim_id: UUID) -> Claim | None:
        stmt = select(Claim).where(Claim.id == claim_id, Claim.customer_id == customer_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_claim_by_id_internal(self, claim_id: UUID) -> Claim | None:
        stmt = select(Claim).where(Claim.id == claim_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_vehicle_for_customer(self, customer_id: UUID, vehicle_id: UUID) -> Vehicle | None:
        # P7-AUD-03: Exclude soft-deleted/archived vehicles
        stmt = select(Vehicle).where(
            Vehicle.id == vehicle_id,
            Vehicle.customer_id == customer_id,
            Vehicle.deleted_at.is_(None),
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_policy_for_customer(self, customer_id: UUID, policy_id: UUID) -> Policy | None:
        stmt = select(Policy).where(Policy.id == policy_id, Policy.customer_id == customer_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_payment_for_customer(self, customer_id: UUID, payment_id: UUID) -> Payment | None:
        stmt = select(Payment).where(Payment.id == payment_id, Payment.customer_id == customer_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_document_for_customer(self, customer_id: UUID, document_id: UUID) -> Document | None:
        # P7-AUD-02: Exclude deleted documents
        stmt = select(Document).where(
            Document.id == document_id,
            Document.customer_id == customer_id,
            Document.deleted_at.is_(None),
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    # -----------------------------------------------------------------------
    # Garages & Network Affiliations
    # -----------------------------------------------------------------------
    async def list_garages(
        self,
        *,
        q: str | None = None,
        city: str | None = None,
        postal_code: str | None = None,
        verified_only: bool = False,
    ) -> list[Garage]:
        stmt = select(Garage).where(
            Garage.garage_status != "permanently_closed",
            Garage.verification_status != "rejected",
        )
        if city:
            stmt = stmt.where(Garage.city.ilike(f"%{city.strip()}%"))
        if postal_code:
            stmt = stmt.where(Garage.postal_code == postal_code.strip())
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                Garage.name.ilike(like) | Garage.address.ilike(like) | Garage.city.ilike(like)
            )
        if verified_only:
            stmt = stmt.where(Garage.verification_status.in_(("business_verified", "network_affiliated")))
        stmt = stmt.order_by(Garage.name.asc()).limit(100)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_garage_by_id(self, garage_id: UUID) -> Garage | None:
        stmt = select(Garage).where(Garage.id == garage_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_services_for_garages(self, garage_ids: list[UUID]) -> dict[UUID, list[GarageServiceItem]]:
        if not garage_ids:
            return {}
        stmt = select(GarageServiceItem).where(GarageServiceItem.garage_id.in_(garage_ids))
        rows = (await self.db.execute(stmt)).scalars().all()
        grouped: dict[UUID, list[GarageServiceItem]] = {}
        for item in rows:
            grouped.setdefault(item.garage_id, []).append(item)
        return grouped

    async def list_networks_for_garages(self, garage_ids: list[UUID]) -> dict[UUID, list[InsurerGarageNetwork]]:
        if not garage_ids:
            return {}
        stmt = select(InsurerGarageNetwork).where(InsurerGarageNetwork.garage_id.in_(garage_ids))
        rows = (await self.db.execute(stmt)).scalars().all()
        grouped: dict[UUID, list[InsurerGarageNetwork]] = {}
        for item in rows:
            grouped.setdefault(item.garage_id, []).append(item)
        return grouped

    # -----------------------------------------------------------------------
    # Repair Jobs, Events, Estimates, Approvals & Deliveries
    # -----------------------------------------------------------------------
    async def list_repair_jobs_for_customer(self, customer_id: UUID) -> list[RepairJob]:
        stmt = (
            select(RepairJob)
            .where(RepairJob.customer_id == customer_id)
            .order_by(desc(RepairJob.updated_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_repair_job_for_customer(self, customer_id: UUID, repair_id: UUID) -> RepairJob | None:
        stmt = select(RepairJob).where(RepairJob.id == repair_id, RepairJob.customer_id == customer_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_repair_job_by_id_internal(self, repair_id: UUID) -> RepairJob | None:
        stmt = select(RepairJob).where(RepairJob.id == repair_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_active_repair_job_for_claim(self, claim_id: UUID) -> RepairJob | None:
        stmt = (
            select(RepairJob)
            .where(
                RepairJob.claim_id == claim_id,
                RepairJob.repair_status.notin_(("repair_cancelled", "repair_closed")),
            )
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_repair_estimate_for_job(
        self, repair_job_id: UUID, estimate_id: UUID
    ) -> RepairEstimate | None:
        stmt = select(RepairEstimate).where(
            RepairEstimate.id == estimate_id,
            RepairEstimate.repair_job_id == repair_job_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_customer_visible_repair_events(
        self, customer_id: UUID, repair_job_id: UUID
    ) -> list[RepairEvent]:
        stmt = (
            select(RepairEvent)
            .where(
                RepairEvent.repair_job_id == repair_job_id,
                RepairEvent.customer_id == customer_id,
                RepairEvent.customer_visible.is_(True),
            )
            .order_by(RepairEvent.created_at.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_repair_estimates(self, customer_id: UUID, repair_job_id: UUID) -> list[RepairEstimate]:
        stmt = (
            select(RepairEstimate)
            .where(RepairEstimate.repair_job_id == repair_job_id, RepairEstimate.customer_id == customer_id)
            .order_by(RepairEstimate.estimate_version.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_repair_approvals(self, customer_id: UUID, repair_job_id: UUID) -> list[RepairApproval]:
        stmt = (
            select(RepairApproval)
            .where(RepairApproval.repair_job_id == repair_job_id, RepairApproval.customer_id == customer_id)
            .order_by(desc(RepairApproval.approved_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_vehicle_delivery(self, customer_id: UUID, repair_job_id: UUID) -> VehicleDelivery | None:
        stmt = select(VehicleDelivery).where(
            VehicleDelivery.repair_job_id == repair_job_id,
            VehicleDelivery.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_vehicle_delivery_internal(self, repair_job_id: UUID) -> VehicleDelivery | None:
        stmt = select(VehicleDelivery).where(VehicleDelivery.repair_job_id == repair_job_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    # -----------------------------------------------------------------------
    # Surveyor Assignments & Appointments
    # -----------------------------------------------------------------------
    async def get_surveyor_assignment_for_claim(
        self, customer_id: UUID, claim_id: UUID
    ) -> SurveyorAssignment | None:
        stmt = (
            select(SurveyorAssignment)
            .where(SurveyorAssignment.claim_id == claim_id, SurveyorAssignment.customer_id == customer_id)
            .order_by(desc(SurveyorAssignment.created_at))
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_appointments_for_claim(
        self, customer_id: UUID, claim_id: UUID
    ) -> list[SurveyorAppointment]:
        stmt = (
            select(SurveyorAppointment)
            .where(SurveyorAppointment.claim_id == claim_id, SurveyorAppointment.customer_id == customer_id)
            .order_by(desc(SurveyorAppointment.scheduled_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_appointments_for_customer(self, customer_id: UUID) -> list[SurveyorAppointment]:
        stmt = (
            select(SurveyorAppointment)
            .where(SurveyorAppointment.customer_id == customer_id)
            .order_by(desc(SurveyorAppointment.scheduled_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_appointment_for_customer(
        self, customer_id: UUID, appointment_id: UUID
    ) -> SurveyorAppointment | None:
        stmt = select(SurveyorAppointment).where(
            SurveyorAppointment.id == appointment_id,
            SurveyorAppointment.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_appointment_by_id_internal(self, appointment_id: UUID) -> SurveyorAppointment | None:
        stmt = select(SurveyorAppointment).where(SurveyorAppointment.id == appointment_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    # -----------------------------------------------------------------------
    # Roadside Assistance
    # -----------------------------------------------------------------------
    async def get_roadside_by_idempotency(
        self, customer_id: UUID, idempotency_key: str
    ) -> RoadsideAssistanceRequest | None:
        stmt = select(RoadsideAssistanceRequest).where(
            RoadsideAssistanceRequest.customer_id == customer_id,
            RoadsideAssistanceRequest.idempotency_key == idempotency_key,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_active_roadside_for_vehicle(
        self, customer_id: UUID, vehicle_id: UUID, active_statuses: frozenset[str]
    ) -> list[RoadsideAssistanceRequest]:
        stmt = select(RoadsideAssistanceRequest).where(
            RoadsideAssistanceRequest.customer_id == customer_id,
            RoadsideAssistanceRequest.vehicle_id == vehicle_id,
            RoadsideAssistanceRequest.request_status.in_(tuple(active_statuses)),
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_roadside_requests_for_customer(self, customer_id: UUID) -> list[RoadsideAssistanceRequest]:
        stmt = (
            select(RoadsideAssistanceRequest)
            .where(RoadsideAssistanceRequest.customer_id == customer_id)
            .order_by(desc(RoadsideAssistanceRequest.created_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_roadside_request_for_customer(
        self, customer_id: UUID, request_id: UUID
    ) -> RoadsideAssistanceRequest | None:
        stmt = select(RoadsideAssistanceRequest).where(
            RoadsideAssistanceRequest.id == request_id,
            RoadsideAssistanceRequest.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_roadside_request_by_id_internal(self, request_id: UUID) -> RoadsideAssistanceRequest | None:
        stmt = select(RoadsideAssistanceRequest).where(RoadsideAssistanceRequest.id == request_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_latest_roadside_assignment(
        self, request_id: UUID
    ) -> RoadsideProviderAssignment | None:
        stmt = (
            select(RoadsideProviderAssignment)
            .where(RoadsideProviderAssignment.assistance_request_id == request_id)
            .order_by(desc(RoadsideProviderAssignment.updated_at))
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_roadside_events(
        self, customer_id: UUID, request_id: UUID
    ) -> list[RoadsideServiceEvent]:
        stmt = (
            select(RoadsideServiceEvent)
            .where(
                RoadsideServiceEvent.assistance_request_id == request_id,
                RoadsideServiceEvent.customer_id == customer_id,
            )
            .order_by(RoadsideServiceEvent.created_at.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    # -----------------------------------------------------------------------
    # Support Tickets
    # -----------------------------------------------------------------------
    async def get_ticket_by_idempotency(
        self, customer_id: UUID, idempotency_key: str
    ) -> SupportTicket | None:
        stmt = select(SupportTicket).where(
            SupportTicket.customer_id == customer_id,
            SupportTicket.idempotency_key == idempotency_key,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_tickets_for_customer(
        self, customer_id: UUID, *, category: str | None = None, status_filter: str | None = None
    ) -> list[SupportTicket]:
        stmt = select(SupportTicket).where(SupportTicket.customer_id == customer_id)
        if category:
            stmt = stmt.where(SupportTicket.category == category)
        if status_filter:
            stmt = stmt.where(SupportTicket.status == status_filter)
        stmt = stmt.order_by(desc(SupportTicket.updated_at))
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_ticket_for_customer(self, customer_id: UUID, ticket_id: UUID) -> SupportTicket | None:
        stmt = select(SupportTicket).where(
            SupportTicket.id == ticket_id, SupportTicket.customer_id == customer_id
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_ticket_by_id_internal(self, ticket_id: UUID) -> SupportTicket | None:
        stmt = select(SupportTicket).where(SupportTicket.id == ticket_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_ticket_message_for_ticket(
        self, customer_id: UUID, ticket_id: UUID, message_id: UUID
    ) -> SupportTicketMessage | None:
        stmt = select(SupportTicketMessage).where(
            SupportTicketMessage.id == message_id,
            SupportTicketMessage.ticket_id == ticket_id,
            SupportTicketMessage.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_customer_visible_ticket_messages(
        self, customer_id: UUID, ticket_id: UUID
    ) -> list[SupportTicketMessage]:
        stmt = (
            select(SupportTicketMessage)
            .where(
                SupportTicketMessage.ticket_id == ticket_id,
                SupportTicketMessage.customer_id == customer_id,
                SupportTicketMessage.visibility == "customer_visible",
            )
            .order_by(SupportTicketMessage.created_at.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_ticket_attachments(
        self, customer_id: UUID, ticket_id: UUID
    ) -> list[SupportTicketAttachment]:
        stmt = (
            select(SupportTicketAttachment)
            .where(
                SupportTicketAttachment.ticket_id == ticket_id,
                SupportTicketAttachment.customer_id == customer_id,
            )
            .order_by(SupportTicketAttachment.created_at.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_integration_event(
        self, provider: str, external_reference: str
    ) -> ServiceIntegrationEvent | None:
        stmt = select(ServiceIntegrationEvent).where(
            ServiceIntegrationEvent.provider == provider,
            ServiceIntegrationEvent.external_reference == external_reference,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def add_notification_safe(
        self,
        *,
        customer_id: UUID,
        event_type: str,
        title: str,
        body: str,
        dedup_key: str,
        action_url: str | None = None,
    ) -> None:
        notif = Notification(
            customer_id=customer_id,
            channel="in_app",
            event_type=event_type,
            dedup_key=dedup_key,
            title=title[:150],
            body=body[:500],
            action_url=action_url,
            delivery_status="sent",
            created_at=datetime.now(UTC),
        )
        try:
            async with self.db.begin_nested():
                self.db.add(notif)
                await self.db.flush()
        except IntegrityError:
            # Deduplicated notification; ignore safely
            return

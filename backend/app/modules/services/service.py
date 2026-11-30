"""Business logic for Phase 7 Repair Tracking, Surveyors, Garages, Roadside & Customer Support."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import CurrentPrincipal
from app.modules.insurance.state_machines import mask_identifier
from app.modules.services.models import (
    Garage,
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
from app.modules.services.providers import (
    build_geocoding_provider,
    build_roadside_provider,
    get_map_configuration,
    verify_provider_hmac,
)
from app.modules.services.repository import ServicesRepository
from app.modules.services.schemas import (
    CancelRoadsideRequest,
    ClaimSurveyorSummaryResponse,
    CreateRoadsideRequest,
    CreateSupportTicketRequest,
    CreateSurveyorAppointmentRequest,
    DeliveryAcknowledgeRequest,
    EmergencyContactItem,
    EmergencyContactsResponse,
    GarageSearchResponse,
    GarageServiceResponse,
    GarageSummaryResponse,
    InsurerNetworkStatusResponse,
    InternalAddEstimateRequest,
    InternalAssignSurveyorRequest,
    InternalConfirmAppointmentRequest,
    InternalCreateRepairJobRequest,
    InternalRoadsideDispatchUpdateRequest,
    InternalSupportReplyRequest,
    InternalUpdateApprovalRequest,
    InternalUpdateDeliveryRequest,
    InternalUpdateRepairStatusRequest,
    RepairApprovalResponse,
    RepairEstimateResponse,
    RepairEventResponse,
    RepairJobDetailResponse,
    RepairJobSummaryResponse,
    RescheduleSurveyorAppointmentRequest,
    RoadsideProviderAssignmentResponse,
    RoadsideRequestResponse,
    RoadsideServiceCatalogItem,
    RoadsideServiceEventResponse,
    RoadsideServicesResponse,
    SupportAttachmentLinkRequest,
    SupportAttachmentResponse,
    SupportFeedbackRequest,
    SupportMessageCreateRequest,
    SupportMessageResponse,
    SupportReopenRequest,
    SupportTicketDetailResponse,
    SupportTicketSummaryResponse,
    SurveyorAppointmentResponse,
    SurveyorAssignmentResponse,
    VehicleDeliveryResponse,
)
from app.modules.services.state_machines import (
    ACTIVE_ROADSIDE_STATUSES,
    CUSTOMER_CANCELLABLE_ROADSIDE_STATUSES,
    DELIVERY_TRANSITIONS,
    ESTIMATE_TRANSITIONS,
    REPAIR_JOB_TRANSITIONS,
    ROADSIDE_TRANSITIONS,
    SUPPORT_TICKET_TRANSITIONS,
    SURVEYOR_APPOINTMENT_TRANSITIONS,
    assert_transition,
    can_transition,
    haversine_km,
)

logger = get_logger(__name__)

_VERIFIED_POLICY_STATES = frozenset({"verified", "partner_verified", "manually_reviewed", "ocr_matched"})


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _round_coord(val: float | None) -> float | None:
    return round(val, 3) if val is not None else None


def _validate_timezone(tz_name: str) -> str:
    cleaned = tz_name.strip()
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise AppError(
            "INVALID_TIMEZONE",
            f"Unsupported IANA timezone '{cleaned}'.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc
    return cleaned


class ServicesService:
    def __init__(self, db: AsyncSession, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = ServicesRepository(db)
        self.roadside_provider = build_roadside_provider(self.settings)
        self.geocoder = build_geocoding_provider(self.settings)

    # =======================================================================
    # 1. GARAGE DIRECTORY & LOCATOR
    # =======================================================================
    async def search_garages(
        self,
        *,
        q: str | None = None,
        city: str | None = None,
        postal_code: str | None = None,
        service_type: str | None = None,
        insurer_code: str | None = None,
        cashless_only: bool = False,
        verified_only: bool = False,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_km: float = 50.0,
    ) -> GarageSearchResponse:
        map_cfg = get_map_configuration(self.settings)
        if self.settings.garage_directory_mode == "unavailable":
            return GarageSearchResponse(
                directory_available=False,
                map_available=map_cfg.available,
                map_provider=map_cfg.provider,
                map_tile_url_template=map_cfg.tile_url_template,
                map_attribution=map_cfg.attribution,
                geocoding_available=self.settings.geocoding_provider_mode != "unavailable",
                items=[],
                total=0,
                message="Garage directory service is currently unavailable.",
            )

        # Optional bounded geocoding when customer searches by postal_code without coordinates
        ref_lat = latitude
        ref_lon = longitude
        if (ref_lat is None or ref_lon is None) and postal_code and self.settings.geocoding_provider_mode != "unavailable":
            pt = await self.geocoder.geocode_postal_or_query(postal_code)
            if pt is not None:
                ref_lat, ref_lon = pt.latitude, pt.longitude

        garages = await self.repo.list_garages(
            q=q, city=city, postal_code=postal_code, verified_only=verified_only
        )
        g_ids = [g.id for g in garages]
        services_map = await self.repo.list_services_for_garages(g_ids)
        networks_map = await self.repo.list_networks_for_garages(g_ids)
        now = datetime.now(UTC)

        results: list[GarageSummaryResponse] = []
        for g in garages:
            g_services = services_map.get(g.id, [])
            g_networks = networks_map.get(g.id, [])

            if service_type:
                st = service_type.strip().lower()
                if not any(s.service_type.lower() == st and s.availability_status == "available" for s in g_services):
                    continue

            mapped_networks = [
                self._to_network_response(n, now) for n in g_networks
            ]
            cashless_match = any(
                n.cashless_verified_now
                and (not insurer_code or n.insurer_code.lower() == insurer_code.strip().lower())
                for n in mapped_networks
            )
            if insurer_code and not any(
                n.insurer_code.lower() == insurer_code.strip().lower()
                and n.network_status in ("cashless_verified", "network_affiliated")
                for n in mapped_networks
            ):
                continue
            if cashless_only and not cashless_match:
                continue

            dist: float | None = None
            if ref_lat is not None and ref_lon is not None and g.latitude is not None and g.longitude is not None:
                dist = haversine_km(ref_lat, ref_lon, g.latitude, g.longitude)
                if dist > radius_km:
                    continue

            results.append(
                self._to_garage_response(
                    g,
                    services=g_services,
                    networks=mapped_networks,
                    distance_km=dist,
                    cashless_eligible_for_query=cashless_match,
                )
            )

        if ref_lat is not None and ref_lon is not None:
            results.sort(key=lambda item: (item.distance_km is None, item.distance_km or 999999.0))

        return GarageSearchResponse(
            directory_available=True,
            map_available=map_cfg.available,
            map_provider=map_cfg.provider,
            map_tile_url_template=map_cfg.tile_url_template,
            map_attribution=map_cfg.attribution,
            geocoding_available=self.settings.geocoding_provider_mode != "unavailable",
            items=results,
            total=len(results),
            message=None if results else "No matching garages found in verified directory.",
        )

    async def get_garage_detail(self, garage_id: UUID) -> GarageSummaryResponse:
        g = await self.repo.get_garage_by_id(garage_id)
        if g is None:
            raise AppError("GARAGE_NOT_FOUND", "Garage not found.", status.HTTP_404_NOT_FOUND)
        services = (await self.repo.list_services_for_garages([g.id])).get(g.id, [])
        networks = (await self.repo.list_networks_for_garages([g.id])).get(g.id, [])
        now = datetime.now(UTC)
        mapped_networks = [self._to_network_response(n, now) for n in networks]
        return self._to_garage_response(
            g,
            services=services,
            networks=mapped_networks,
            distance_km=None,
            cashless_eligible_for_query=any(n.cashless_verified_now for n in mapped_networks),
        )

    async def get_garage_network_status(self, garage_id: UUID) -> list[InsurerNetworkStatusResponse]:
        g = await self.repo.get_garage_by_id(garage_id)
        if g is None:
            raise AppError("GARAGE_NOT_FOUND", "Garage not found.", status.HTTP_404_NOT_FOUND)
        networks = (await self.repo.list_networks_for_garages([g.id])).get(g.id, [])
        now = datetime.now(UTC)
        return [self._to_network_response(n, now) for n in networks]

    # =======================================================================
    # 2. REPAIR TRACKING, ESTIMATES, APPROVALS & DELIVERY
    # =======================================================================
    async def list_repairs(self, principal: CurrentPrincipal) -> list[RepairJobSummaryResponse]:
        jobs = await self.repo.list_repair_jobs_for_customer(principal.user_id)
        return [await self._to_repair_summary(j) for j in jobs]

    async def get_repair_detail(
        self, principal: CurrentPrincipal, repair_id: UUID
    ) -> RepairJobDetailResponse:
        job = await self.repo.get_repair_job_for_customer(principal.user_id, repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair record not found.", status.HTTP_404_NOT_FOUND)
        summary = await self._to_repair_summary(job)
        events = await self.repo.list_customer_visible_repair_events(principal.user_id, job.id)
        estimates = await self.repo.list_repair_estimates(principal.user_id, job.id)
        approvals = await self.repo.list_repair_approvals(principal.user_id, job.id)
        delivery = await self.repo.get_vehicle_delivery(principal.user_id, job.id)
        return RepairJobDetailResponse(
            **summary.model_dump(),
            timeline=[self._to_repair_event(e) for e in events],
            estimates=[self._to_estimate_response(est) for est in estimates],
            approvals=[self._to_approval_response(app) for app in approvals],
            delivery=self._to_delivery_response(delivery) if delivery else None,
        )

    async def list_repair_timeline(
        self, principal: CurrentPrincipal, repair_id: UUID
    ) -> list[RepairEventResponse]:
        job = await self.repo.get_repair_job_for_customer(principal.user_id, repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair record not found.", status.HTTP_404_NOT_FOUND)
        events = await self.repo.list_customer_visible_repair_events(principal.user_id, job.id)
        return [self._to_repair_event(e) for e in events]

    async def list_repair_estimates(
        self, principal: CurrentPrincipal, repair_id: UUID
    ) -> list[RepairEstimateResponse]:
        job = await self.repo.get_repair_job_for_customer(principal.user_id, repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair record not found.", status.HTTP_404_NOT_FOUND)
        items = await self.repo.list_repair_estimates(principal.user_id, job.id)
        return [self._to_estimate_response(e) for e in items]

    async def list_repair_approvals(
        self, principal: CurrentPrincipal, repair_id: UUID
    ) -> list[RepairApprovalResponse]:
        job = await self.repo.get_repair_job_for_customer(principal.user_id, repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair record not found.", status.HTTP_404_NOT_FOUND)
        items = await self.repo.list_repair_approvals(principal.user_id, job.id)
        return [self._to_approval_response(a) for a in items]

    async def get_repair_delivery(
        self, principal: CurrentPrincipal, repair_id: UUID
    ) -> VehicleDeliveryResponse:
        job = await self.repo.get_repair_job_for_customer(principal.user_id, repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair record not found.", status.HTTP_404_NOT_FOUND)
        delivery = await self.repo.get_vehicle_delivery(principal.user_id, job.id)
        if delivery is None:
            raise AppError("DELIVERY_NOT_FOUND", "Delivery tracking is not yet initialized for this repair.", status.HTTP_404_NOT_FOUND)
        return self._to_delivery_response(delivery)

    async def acknowledge_delivery(
        self,
        principal: CurrentPrincipal,
        repair_id: UUID,
        payload: DeliveryAcknowledgeRequest,
    ) -> VehicleDeliveryResponse:
        job = await self.repo.get_repair_job_for_customer(principal.user_id, repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair record not found.", status.HTTP_404_NOT_FOUND)
        delivery = await self.repo.get_vehicle_delivery(principal.user_id, job.id)
        if delivery is None:
            raise AppError("DELIVERY_NOT_FOUND", "Delivery record not found.", status.HTTP_404_NOT_FOUND)

        target = "delivered" if payload.action == "confirm_delivered" else "delivery_disputed"
        assert_transition(DELIVERY_TRANSITIONS, delivery.delivery_status, target, "vehicle_delivery")
        now = datetime.now(UTC)
        delivery.delivery_status = target
        delivery.acknowledgement_reference = f"cust_ack_{uuid4().hex[:12]}"
        if target == "delivered":
            delivery.delivered_at = now
            if can_transition(REPAIR_JOB_TRANSITIONS, job.repair_status, "vehicle_delivered"):
                job.repair_status = "vehicle_delivered"
        if payload.notes:
            delivery.handover_notes = payload.notes.strip()

        self.db.add(
            RepairEvent(
                repair_job_id=job.id,
                customer_id=principal.user_id,
                event_type="vehicle_delivered" if target == "delivered" else "delivery_disputed",
                description=(
                    "Customer confirmed vehicle delivery."
                    if target == "delivered"
                    else f"Customer raised a delivery dispute: {payload.notes or 'No notes provided'}"
                ),
                customer_visible=True,
                source="customer_portal",
                actor_type="customer",
                actor_reference=str(principal.user_id),
            )
        )
        await self.db.commit()
        await self.db.refresh(delivery)
        return self._to_delivery_response(delivery)

    # =======================================================================
    # 3. SURVEYOR APPOINTMENTS
    # =======================================================================
    async def get_claim_surveyor(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> ClaimSurveyorSummaryResponse:
        claim = await self.repo.get_claim_for_customer(principal.user_id, claim_id)
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        assignment = await self.repo.get_surveyor_assignment_for_claim(principal.user_id, claim.id)
        appts = await self.repo.list_appointments_for_claim(principal.user_id, claim.id)
        return ClaimSurveyorSummaryResponse(
            claim_id=claim.id,
            assignment=self._to_surveyor_assignment(assignment) if assignment else None,
            appointments=[self._to_surveyor_appointment(a) for a in appts],
        )

    async def list_surveyor_appointments(
        self, principal: CurrentPrincipal
    ) -> list[SurveyorAppointmentResponse]:
        appts = await self.repo.list_appointments_for_customer(principal.user_id)
        return [self._to_surveyor_appointment(a) for a in appts]

    async def request_surveyor_appointment(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        payload: CreateSurveyorAppointmentRequest,
    ) -> SurveyorAppointmentResponse:
        claim = await self.repo.get_claim_for_customer(principal.user_id, claim_id)
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        if claim.customer_status in ("draft", "withdrawn", "closed", "rejected"):
            raise AppError(
                "CLAIM_NOT_ELIGIBLE_FOR_APPOINTMENT",
                "Surveyor appointments can only be requested for active submitted claims.",
                status.HTTP_409_CONFLICT,
            )
        pref_dt = _ensure_utc(payload.preferred_scheduled_at)
        if pref_dt <= datetime.now(UTC):
            raise AppError(
                "INVALID_APPOINTMENT_TIME",
                "Appointment time must be in the future.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        existing = await self.repo.list_appointments_for_claim(principal.user_id, claim.id)
        active_statuses = {"requested", "pending_confirmation", "confirmed", "reschedule_requested", "rescheduled"}
        if any(a.appointment_status in active_statuses for a in existing):
            raise AppError(
                "DUPLICATE_APPOINTMENT_REQUEST",
                "An active surveyor appointment already exists for this claim. Use reschedule instead.",
                status.HTTP_409_CONFLICT,
            )

        assignment = await self.repo.get_surveyor_assignment_for_claim(principal.user_id, claim.id)
        appt = SurveyorAppointment(
            assignment_id=assignment.id if assignment else None,
            claim_id=claim.id,
            customer_id=principal.user_id,
            scheduled_at=pref_dt,
            timezone=_validate_timezone(payload.timezone),
            location=payload.location.strip(),
            appointment_status="requested",
            preparation_checklist_json=[
                "Keep vehicle RC copy and Driving Licence ready.",
                "Ensure clear access around damaged panels for inspection photos.",
                "Keep policy copy and any repair estimate handy.",
            ],
            notes_customer=payload.notes.strip() if payload.notes else None,
        )
        self.db.add(appt)
        await self.db.commit()
        await self.db.refresh(appt)
        return self._to_surveyor_appointment(appt)

    async def request_appointment_reschedule(
        self,
        principal: CurrentPrincipal,
        appointment_id: UUID,
        payload: RescheduleSurveyorAppointmentRequest,
    ) -> SurveyorAppointmentResponse:
        appt = await self.repo.get_appointment_for_customer(principal.user_id, appointment_id)
        if appt is None:
            raise AppError("APPOINTMENT_NOT_FOUND", "Surveyor appointment not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        if _ensure_utc(appt.scheduled_at) <= now and appt.appointment_status in ("confirmed", "rescheduled"):
            raise AppError(
                "APPOINTMENT_PAST_DUE",
                "Cannot reschedule an appointment whose scheduled time has already passed.",
                status.HTTP_409_CONFLICT,
            )
        req_dt = _ensure_utc(payload.requested_scheduled_at)
        if req_dt <= now:
            raise AppError(
                "INVALID_APPOINTMENT_TIME",
                "Requested reschedule time must be in the future.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        assert_transition(
            SURVEYOR_APPOINTMENT_TRANSITIONS,
            appt.appointment_status,
            "reschedule_requested",
            "surveyor_appointment",
        )
        appt.appointment_status = "reschedule_requested"
        appt.scheduled_at = req_dt
        appt.timezone = _validate_timezone(payload.timezone)
        if payload.location:
            appt.location = payload.location.strip()
        appt.reschedule_reference = f"resched_{uuid4().hex[:10]}"
        appt.notes_customer = payload.reason.strip()
        await self.db.commit()
        await self.db.refresh(appt)
        return self._to_surveyor_appointment(appt)

    # =======================================================================
    # 4. ROADSIDE ASSISTANCE & EMERGENCY CONTACTS
    # =======================================================================
    async def get_roadside_services(self) -> RoadsideServicesResponse:
        raw_services = self.roadside_provider.get_supported_services()
        return RoadsideServicesResponse(
            provider_mode=self.roadside_provider.mode,
            live_dispatch_available=self.roadside_provider.available,
            services=[RoadsideServiceCatalogItem(**s) for s in raw_services],
            notice=(
                "Live roadside partner dispatch is connected."
                if self.roadside_provider.available
                else "External roadside dispatch partner is not connected. Submitted requests are recorded in our operations queue without inventing live driver ETAs."
            ),
        )

    async def create_roadside_request(
        self,
        principal: CurrentPrincipal,
        payload: CreateRoadsideRequest,
        *,
        idempotency_key: str,
    ) -> RoadsideRequestResponse:
        idem = idempotency_key.strip()
        if not idem:
            raise AppError("IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key header is required.", status.HTTP_400_BAD_REQUEST)

        existing = await self.repo.get_roadside_by_idempotency(principal.user_id, idem)
        if existing is not None:
            assignment = await self.repo.get_latest_roadside_assignment(existing.id)
            return self._to_roadside_response(existing, assignment)

        vehicle = await self.repo.get_vehicle_for_customer(principal.user_id, payload.vehicle_id)
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)

        active = await self.repo.list_active_roadside_for_vehicle(
            principal.user_id, vehicle.id, ACTIVE_ROADSIDE_STATUSES
        )
        if active:
            raise AppError(
                "ROADSIDE_REQUEST_ACTIVE",
                "An active roadside assistance request already exists for this vehicle.",
                status.HTTP_409_CONFLICT,
            )

        policy = None
        if payload.policy_id is not None:
            policy = await self.repo.get_policy_for_customer(principal.user_id, payload.policy_id)
            if policy is None:
                raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
            if policy.vehicle_id != vehicle.id:
                raise AppError("VEHICLE_POLICY_MISMATCH", "Selected policy does not cover this vehicle.", status.HTTP_409_CONFLICT)

        elig_status, elig_msg = self._evaluate_roadside_eligibility(policy)

        dispatch = await self.roadside_provider.submit_dispatch(
            public_reference="pending",
            assistance_type=payload.assistance_type,
            location_address=payload.location_address.strip(),
        )

        req = RoadsideAssistanceRequest(
            public_request_reference=f"RSA-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
            customer_id=principal.user_id,
            vehicle_id=vehicle.id,
            policy_id=policy.id if policy else None,
            assistance_type=payload.assistance_type,
            request_status=dispatch.request_status,
            coverage_eligibility_status=elig_status,
            eligibility_explanation=elig_msg,
            location_address=payload.location_address.strip(),
            latitude_approx=_round_coord(payload.latitude_approx),
            longitude_approx=_round_coord(payload.longitude_approx),
            contact_phone_masked=mask_identifier(payload.contact_phone.strip()),
            issue_description=payload.issue_description.strip(),
            vehicle_condition=payload.vehicle_condition.strip() if payload.vehicle_condition else None,
            obstructing_traffic=payload.obstructing_traffic,
            provider_reference=dispatch.provider_reference,
            idempotency_key=idem,
        )
        self.db.add(req)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            replay = await self.repo.get_roadside_by_idempotency(principal.user_id, idem)
            if replay is not None:
                return self._to_roadside_response(replay, await self.repo.get_latest_roadside_assignment(replay.id))
            raise AppError("ROADSIDE_CONFLICT", "Duplicate roadside request conflict.", status.HTTP_409_CONFLICT) from exc

        self.db.add(
            RoadsideServiceEvent(
                assistance_request_id=req.id,
                customer_id=principal.user_id,
                event_type="request_submitted",
                description=dispatch.message,
                source="autoinsure_platform",
            )
        )
        await self.repo.add_notification_safe(
            customer_id=principal.user_id,
            event_type="roadside_request_submitted",
            title=f"Roadside request {req.public_request_reference} recorded",
            body=dispatch.message,
            dedup_key=f"rsa_sub_{req.id}",
            action_url=f"/roadside?request={req.id}",
        )
        await self.db.commit()
        await self.db.refresh(req)
        return self._to_roadside_response(req, None)

    async def list_roadside_requests(
        self, principal: CurrentPrincipal
    ) -> list[RoadsideRequestResponse]:
        items = await self.repo.list_roadside_requests_for_customer(principal.user_id)
        out: list[RoadsideRequestResponse] = []
        for req in items:
            assignment = await self.repo.get_latest_roadside_assignment(req.id)
            out.append(self._to_roadside_response(req, assignment))
        return out

    async def get_roadside_request(
        self, principal: CurrentPrincipal, request_id: UUID
    ) -> RoadsideRequestResponse:
        req = await self.repo.get_roadside_request_for_customer(principal.user_id, request_id)
        if req is None:
            raise AppError("ROADSIDE_REQUEST_NOT_FOUND", "Roadside assistance request not found.", status.HTTP_404_NOT_FOUND)
        assignment = await self.repo.get_latest_roadside_assignment(req.id)
        return self._to_roadside_response(req, assignment)

    async def list_roadside_timeline(
        self, principal: CurrentPrincipal, request_id: UUID
    ) -> list[RoadsideServiceEventResponse]:
        req = await self.repo.get_roadside_request_for_customer(principal.user_id, request_id)
        if req is None:
            raise AppError("ROADSIDE_REQUEST_NOT_FOUND", "Roadside assistance request not found.", status.HTTP_404_NOT_FOUND)
        events = await self.repo.list_roadside_events(principal.user_id, req.id)
        return [
            RoadsideServiceEventResponse(
                id=e.id,
                event_type=e.event_type,
                description=e.description,
                source=e.source,
                created_at=e.created_at,
            )
            for e in events
        ]

    async def cancel_roadside_request(
        self,
        principal: CurrentPrincipal,
        request_id: UUID,
        payload: CancelRoadsideRequest,
    ) -> RoadsideRequestResponse:
        req = await self.repo.get_roadside_request_for_customer(principal.user_id, request_id)
        if req is None:
            raise AppError("ROADSIDE_REQUEST_NOT_FOUND", "Roadside assistance request not found.", status.HTTP_404_NOT_FOUND)
        if req.request_status not in CUSTOMER_CANCELLABLE_ROADSIDE_STATUSES:
            raise AppError(
                "ROADSIDE_CANCELLATION_NOT_ALLOWED",
                f"Cannot cancel request once in '{req.request_status}' status.",
                status.HTTP_409_CONFLICT,
            )
        req.request_status = "customer_cancelled"
        self.db.add(
            RoadsideServiceEvent(
                assistance_request_id=req.id,
                customer_id=principal.user_id,
                event_type="customer_cancelled",
                description=f"Customer cancelled request: {payload.reason.strip()}",
                source="customer_portal",
            )
        )
        await self.db.commit()
        await self.db.refresh(req)
        assignment = await self.repo.get_latest_roadside_assignment(req.id)
        return self._to_roadside_response(req, assignment)

    async def get_emergency_contacts(self) -> EmergencyContactsResponse:
        verified_ts = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)
        return EmergencyContactsResponse(
            disclaimer=(
                "AutoInsure AI is NOT a substitute for emergency services. In any life-threatening emergency, "
                "accident with injuries, or immediate physical danger, dial 112 (India National Emergency) immediately."
            ),
            contacts=[
                EmergencyContactItem(
                    category="local_emergency",
                    label="National Emergency Helpline (Police / Ambulance / Fire)",
                    phone="112",
                    jurisdiction="IN",
                    source="Government of India ERSS",
                    last_verified_at=verified_ts,
                    notes="24x7 pan-India emergency response.",
                ),
                EmergencyContactItem(
                    category="local_emergency",
                    label="National Highway Accident Helpline",
                    phone="1073",
                    jurisdiction="IN",
                    source="NHAI / MoRTH",
                    last_verified_at=verified_ts,
                    notes="For National Highway traffic & accident emergencies.",
                ),
                EmergencyContactItem(
                    category="autoinsure_support",
                    label="AutoInsure Customer Support",
                    phone="Support Ticket Portal (/support)",
                    jurisdiction="IN",
                    source="AutoInsure AI Operations",
                    last_verified_at=verified_ts,
                    notes="Use the in-app Support portal for claim, repair, and billing inquiries.",
                ),
            ],
        )

    # =======================================================================
    # 5. CUSTOMER SUPPORT TICKETS
    # =======================================================================
    async def create_support_ticket(
        self,
        principal: CurrentPrincipal,
        payload: CreateSupportTicketRequest,
        *,
        idempotency_key: str,
    ) -> SupportTicketDetailResponse:
        idem = idempotency_key.strip()
        if not idem:
            raise AppError("IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key header is required.", status.HTTP_400_BAD_REQUEST)

        existing = await self.repo.get_ticket_by_idempotency(principal.user_id, idem)
        if existing is not None:
            return await self._to_ticket_detail(principal.user_id, existing)

        if payload.related_claim_id is not None:
            if await self.repo.get_claim_for_customer(principal.user_id, payload.related_claim_id) is None:
                raise AppError("CLAIM_NOT_FOUND", "Related claim not found.", status.HTTP_404_NOT_FOUND)
        if payload.related_policy_id is not None:
            if await self.repo.get_policy_for_customer(principal.user_id, payload.related_policy_id) is None:
                raise AppError("POLICY_NOT_FOUND", "Related policy not found.", status.HTTP_404_NOT_FOUND)
        if payload.related_vehicle_id is not None:
            if await self.repo.get_vehicle_for_customer(principal.user_id, payload.related_vehicle_id) is None:
                raise AppError("VEHICLE_NOT_FOUND", "Related vehicle not found.", status.HTTP_404_NOT_FOUND)
        if payload.related_payment_id is not None:
            if await self.repo.get_payment_for_customer(principal.user_id, payload.related_payment_id) is None:
                raise AppError("PAYMENT_NOT_FOUND", "Related payment not found.", status.HTTP_404_NOT_FOUND)

        ticket = SupportTicket(
            ticket_reference=f"TKT-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
            customer_id=principal.user_id,
            category=payload.category,
            subject=payload.subject.strip(),
            description=payload.description.strip(),
            preferred_contact_method=payload.preferred_contact_method,
            related_claim_id=payload.related_claim_id,
            related_policy_id=payload.related_policy_id,
            related_vehicle_id=payload.related_vehicle_id,
            related_payment_id=payload.related_payment_id,
            status="submitted",
            priority="normal",
            idempotency_key=idem,
        )
        self.db.add(ticket)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            replay = await self.repo.get_ticket_by_idempotency(principal.user_id, idem)
            if replay is not None:
                return await self._to_ticket_detail(principal.user_id, replay)
            raise AppError("TICKET_CONFLICT", "Duplicate support ticket conflict.", status.HTTP_409_CONFLICT) from exc

        self.db.add(
            SupportTicketMessage(
                ticket_id=ticket.id,
                customer_id=principal.user_id,
                sender_type="customer",
                sender_reference=str(principal.user_id),
                message=payload.description.strip(),
                visibility="customer_visible",
            )
        )
        await self.repo.add_notification_safe(
            customer_id=principal.user_id,
            event_type="support_ticket_created",
            title=f"Support ticket {ticket.ticket_reference} submitted",
            body=f"We received your request: {ticket.subject}",
            dedup_key=f"tkt_sub_{ticket.id}",
            action_url=f"/support?ticket={ticket.id}",
        )
        await self.db.commit()
        await self.db.refresh(ticket)
        return await self._to_ticket_detail(principal.user_id, ticket)

    async def list_support_tickets(
        self,
        principal: CurrentPrincipal,
        *,
        category: str | None = None,
        status_filter: str | None = None,
    ) -> list[SupportTicketSummaryResponse]:
        tickets = await self.repo.list_tickets_for_customer(
            principal.user_id, category=category, status_filter=status_filter
        )
        return [self._to_ticket_summary(t) for t in tickets]

    async def get_support_ticket(
        self, principal: CurrentPrincipal, ticket_id: UUID
    ) -> SupportTicketDetailResponse:
        ticket = await self.repo.get_ticket_for_customer(principal.user_id, ticket_id)
        if ticket is None:
            raise AppError("TICKET_NOT_FOUND", "Support ticket not found.", status.HTTP_404_NOT_FOUND)
        return await self._to_ticket_detail(principal.user_id, ticket)

    async def add_customer_message(
        self,
        principal: CurrentPrincipal,
        ticket_id: UUID,
        payload: SupportMessageCreateRequest,
    ) -> SupportMessageResponse:
        ticket = await self.repo.get_ticket_for_customer(principal.user_id, ticket_id)
        if ticket is None:
            raise AppError("TICKET_NOT_FOUND", "Support ticket not found.", status.HTTP_404_NOT_FOUND)
        if ticket.status == "closed":
            raise AppError(
                "TICKET_CLOSED",
                "Closed tickets cannot receive new replies. Request reopen first.",
                status.HTTP_409_CONFLICT,
            )

        msg = SupportTicketMessage(
            ticket_id=ticket.id,
            customer_id=principal.user_id,
            sender_type="customer",
            sender_reference=str(principal.user_id),
            message=payload.message.strip(),
            visibility="customer_visible",
        )
        self.db.add(msg)
        if ticket.status == "awaiting_customer":
            ticket.status = "in_progress"
        await self.db.commit()
        await self.db.refresh(msg)
        return self._to_ticket_message(msg)

    async def attach_document_to_ticket(
        self,
        principal: CurrentPrincipal,
        ticket_id: UUID,
        payload: SupportAttachmentLinkRequest,
    ) -> SupportAttachmentResponse:
        ticket = await self.repo.get_ticket_for_customer(principal.user_id, ticket_id)
        if ticket is None:
            raise AppError("TICKET_NOT_FOUND", "Support ticket not found.", status.HTTP_404_NOT_FOUND)
        if ticket.status == "closed":
            raise AppError("TICKET_CLOSED", "Cannot attach files to a closed ticket.", status.HTTP_409_CONFLICT)

        doc = await self.repo.get_document_for_customer(principal.user_id, payload.document_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Document not found.", status.HTTP_404_NOT_FOUND)
        if doc.upload_status != "uploaded":
            raise AppError(
                "DOCUMENT_NOT_UPLOADED",
                "Only uploaded documents can be attached to support tickets.",
                status.HTTP_409_CONFLICT,
            )
        if doc.malware_scan_status == "infected" or doc.processing_status == "quarantined":
            raise AppError(
                "DOCUMENT_QUARANTINED",
                "Quarantined or infected documents cannot be attached to support tickets.",
                status.HTTP_403_FORBIDDEN,
            )
        if payload.message_id is not None:
            msg_row = await self.repo.get_ticket_message_for_ticket(
                principal.user_id, ticket.id, payload.message_id
            )
            if msg_row is None:
                raise AppError("MESSAGE_NOT_FOUND", "Ticket message not found.", status.HTTP_404_NOT_FOUND)

        att = SupportTicketAttachment(
            ticket_id=ticket.id,
            customer_id=principal.user_id,
            message_id=payload.message_id,
            document_id=doc.id,
            uploaded_by=str(principal.user_id),
        )
        self.db.add(att)
        await self.db.commit()
        await self.db.refresh(att)
        return SupportAttachmentResponse(
            id=att.id,
            ticket_id=att.ticket_id,
            message_id=att.message_id,
            document_id=att.document_id,
            created_at=att.created_at,
        )

    async def escalate_ticket(
        self, principal: CurrentPrincipal, ticket_id: UUID, payload: SupportReopenRequest
    ) -> SupportTicketSummaryResponse:
        ticket = await self.repo.get_ticket_for_customer(principal.user_id, ticket_id)
        if ticket is None:
            raise AppError("TICKET_NOT_FOUND", "Support ticket not found.", status.HTTP_404_NOT_FOUND)
        assert_transition(SUPPORT_TICKET_TRANSITIONS, ticket.status, "escalated", "support_ticket")
        ticket.status = "escalated"
        ticket.priority = "high"
        self.db.add(
            SupportTicketMessage(
                ticket_id=ticket.id,
                customer_id=principal.user_id,
                sender_type="system",
                sender_reference="escalation_workflow",
                message=f"Ticket escalated by customer: {payload.reason.strip()}",
                visibility="customer_visible",
            )
        )
        await self.db.commit()
        await self.db.refresh(ticket)
        return self._to_ticket_summary(ticket)

    async def reopen_ticket(
        self, principal: CurrentPrincipal, ticket_id: UUID, payload: SupportReopenRequest
    ) -> SupportTicketSummaryResponse:
        ticket = await self.repo.get_ticket_for_customer(principal.user_id, ticket_id)
        if ticket is None:
            raise AppError("TICKET_NOT_FOUND", "Support ticket not found.", status.HTTP_404_NOT_FOUND)
        assert_transition(SUPPORT_TICKET_TRANSITIONS, ticket.status, "reopened", "support_ticket")
        ticket.status = "reopened"
        self.db.add(
            SupportTicketMessage(
                ticket_id=ticket.id,
                customer_id=principal.user_id,
                sender_type="customer",
                sender_reference=str(principal.user_id),
                message=f"Reopen requested: {payload.reason.strip()}",
                visibility="customer_visible",
            )
        )
        await self.db.commit()
        await self.db.refresh(ticket)
        return self._to_ticket_summary(ticket)

    async def submit_ticket_feedback(
        self, principal: CurrentPrincipal, ticket_id: UUID, payload: SupportFeedbackRequest
    ) -> SupportTicketSummaryResponse:
        ticket = await self.repo.get_ticket_for_customer(principal.user_id, ticket_id)
        if ticket is None:
            raise AppError("TICKET_NOT_FOUND", "Support ticket not found.", status.HTTP_404_NOT_FOUND)
        if ticket.status not in ("resolved", "closed"):
            raise AppError(
                "TICKET_NOT_RESOLVED",
                "Feedback can only be submitted after the ticket is resolved or closed.",
                status.HTTP_409_CONFLICT,
            )
        ticket.feedback_rating = payload.rating
        ticket.feedback_comment = payload.comment.strip() if payload.comment else None
        await self.db.commit()
        await self.db.refresh(ticket)
        return self._to_ticket_summary(ticket)

    # =======================================================================
    # 6. INTERNAL STAFF & AUTHORIZED PROVIDER OPERATIONS
    # =======================================================================
    async def internal_create_repair_job(
        self, payload: InternalCreateRepairJobRequest
    ) -> RepairJobSummaryResponse:
        claim = await self.repo.get_claim_by_id_internal(payload.claim_id)
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        if payload.initial_status not in REPAIR_JOB_TRANSITIONS:
            raise AppError("INVALID_REPAIR_STATUS", "Unknown repair status.", status.HTTP_422_UNPROCESSABLE_CONTENT)
        if await self.repo.get_active_repair_job_for_claim(claim.id) is not None:
            raise AppError(
                "REPAIR_JOB_ALREADY_EXISTS",
                "An active repair job already exists for this claim.",
                status.HTTP_409_CONFLICT,
            )
        if payload.garage_id is not None:
            if await self.repo.get_garage_by_id(payload.garage_id) is None:
                raise AppError("GARAGE_NOT_FOUND", "Garage not found.", status.HTTP_404_NOT_FOUND)

        job = RepairJob(
            claim_id=claim.id,
            customer_id=claim.customer_id,
            vehicle_id=claim.vehicle_id,
            policy_id=claim.policy_id,
            garage_id=payload.garage_id,
            repair_reference=f"REP-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
            repair_status=payload.initial_status,
            estimated_completion_date=payload.estimated_completion_date,
            estimated_completion_source=payload.estimated_completion_source,
        )
        self.db.add(job)
        await self.db.flush()
        self.db.add(
            RepairEvent(
                repair_job_id=job.id,
                customer_id=claim.customer_id,
                event_type=payload.initial_status,
                description="Repair job initialized by authorized operations.",
                customer_visible=True,
                source="authorized_staff",
                actor_type="staff",
                actor_reference=payload.actor_reference,
            )
        )
        self.db.add(
            VehicleDelivery(
                repair_job_id=job.id,
                customer_id=claim.customer_id,
                delivery_status="repair_not_completed",
                quality_check_status="pending",
            )
        )
        await self.db.commit()
        await self.db.refresh(job)
        return await self._to_repair_summary(job)

    async def internal_update_repair_status(
        self, repair_id: UUID, payload: InternalUpdateRepairStatusRequest
    ) -> RepairJobSummaryResponse:
        job = await self.repo.get_repair_job_by_id_internal(repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair job not found.", status.HTTP_404_NOT_FOUND)
        assert_transition(REPAIR_JOB_TRANSITIONS, job.repair_status, payload.target_status, "repair_job")
        if payload.garage_id is not None:
            if await self.repo.get_garage_by_id(payload.garage_id) is None:
                raise AppError("GARAGE_NOT_FOUND", "Garage not found.", status.HTTP_404_NOT_FOUND)
            job.garage_id = payload.garage_id
        job.repair_status = payload.target_status
        if payload.delay_reason_customer is not None:
            job.delay_reason_customer = payload.delay_reason_customer.strip()
        if payload.estimated_completion_date is not None:
            job.estimated_completion_date = payload.estimated_completion_date
            job.estimated_completion_source = payload.estimated_completion_source or "authorized_garage"
        if payload.target_status == "repair_in_progress" and job.start_date is None:
            job.start_date = datetime.now(UTC)
        if payload.target_status == "repair_completed":
            job.completed_at = datetime.now(UTC)

        self.db.add(
            RepairEvent(
                repair_job_id=job.id,
                customer_id=job.customer_id,
                event_type=payload.target_status,
                description=payload.description.strip(),
                customer_visible=payload.customer_visible,
                source="authorized_staff",
                actor_type="staff",
                actor_reference=payload.actor_reference,
            )
        )
        if payload.customer_visible:
            await self.repo.add_notification_safe(
                customer_id=job.customer_id,
                event_type="repair_status_updated",
                title=f"Repair {job.repair_reference}: {payload.target_status.replace('_', ' ')}",
                body=payload.description.strip(),
                dedup_key=f"rep_st_{job.id}_{payload.target_status}_{uuid4().hex[:6]}",
                action_url=f"/repairs?id={job.id}",
            )
        await self.db.commit()
        await self.db.refresh(job)
        return await self._to_repair_summary(job)

    async def internal_add_estimate(
        self, repair_id: UUID, payload: InternalAddEstimateRequest
    ) -> RepairEstimateResponse:
        job = await self.repo.get_repair_job_by_id_internal(repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair job not found.", status.HTTP_404_NOT_FOUND)
        existing = await self.repo.list_repair_estimates(job.customer_id, job.id)
        for prev in existing:
            if prev.estimate_status == "pending":
                prev.estimate_status = "superseded"

        gross_paise = payload.parts_paise + payload.labour_paise + payload.tax_paise
        if payload.discount_paise > gross_paise:
            raise AppError(
                "INVALID_ESTIMATE_AMOUNT",
                "Discount cannot exceed total parts, labour, and tax.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        total_paise = gross_paise - payload.discount_paise
        est = RepairEstimate(
            repair_job_id=job.id,
            customer_id=job.customer_id,
            estimate_reference=payload.estimate_reference.strip(),
            estimate_version=len(existing) + 1,
            submitted_by=payload.submitted_by,
            parts_paise=payload.parts_paise,
            labour_paise=payload.labour_paise,
            tax_paise=payload.tax_paise,
            discount_paise=payload.discount_paise,
            estimate_amount_paise=total_paise,
            currency="INR",
            line_items_json=payload.line_items,
            estimate_status="pending",
            document_reference=payload.document_reference,
        )
        self.db.add(est)
        if can_transition(REPAIR_JOB_TRANSITIONS, job.repair_status, "estimate_submitted"):
            job.repair_status = "estimate_submitted"
        self.db.add(
            RepairEvent(
                repair_job_id=job.id,
                customer_id=job.customer_id,
                event_type="estimate_submitted",
                description=f"Repair estimate v{est.estimate_version} ({est.estimate_reference}) submitted.",
                customer_visible=True,
                source=payload.submitted_by,
                actor_type="provider",
            )
        )
        await self.db.commit()
        await self.db.refresh(est)
        return self._to_estimate_response(est)

    async def internal_update_approval(
        self, repair_id: UUID, payload: InternalUpdateApprovalRequest
    ) -> RepairApprovalResponse:
        job = await self.repo.get_repair_job_by_id_internal(repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair job not found.", status.HTTP_404_NOT_FOUND)
        if payload.estimate_id is not None:
            est = await self.repo.get_repair_estimate_for_job(job.id, payload.estimate_id)
            if est is None:
                raise AppError(
                    "ESTIMATE_NOT_FOUND",
                    "Referenced repair estimate does not belong to this repair job.",
                    status.HTTP_404_NOT_FOUND,
                )
            if can_transition(ESTIMATE_TRANSITIONS, est.estimate_status, payload.approval_status):
                est.estimate_status = payload.approval_status
        approval = RepairApproval(
            repair_job_id=job.id,
            customer_id=job.customer_id,
            estimate_id=payload.estimate_id,
            approval_status=payload.approval_status,
            approved_scope=payload.approved_scope,
            approved_amount_paise=payload.approved_amount_paise,
            currency="INR",
            conditions_customer=payload.conditions_customer,
            authorization_source=payload.authorization_source,
            approved_by_reference=payload.approved_by_reference,
        )
        self.db.add(approval)
        target_job_status = {
            "approved": "repair_approved",
            "partially_approved": "repair_partially_approved",
            "rejected": "repair_rejected",
        }.get(payload.approval_status)
        if target_job_status and can_transition(REPAIR_JOB_TRANSITIONS, job.repair_status, target_job_status):
            job.repair_status = target_job_status
        self.db.add(
            RepairEvent(
                repair_job_id=job.id,
                customer_id=job.customer_id,
                event_type=f"approval_{payload.approval_status}",
                description=f"Repair approval status updated to {payload.approval_status}.",
                customer_visible=True,
                source=payload.authorization_source,
                actor_type="staff",
                actor_reference=payload.approved_by_reference,
            )
        )
        await self.db.commit()
        await self.db.refresh(approval)
        return self._to_approval_response(approval)

    async def internal_update_delivery(
        self, repair_id: UUID, payload: InternalUpdateDeliveryRequest
    ) -> VehicleDeliveryResponse:
        job = await self.repo.get_repair_job_by_id_internal(repair_id)
        if job is None:
            raise AppError("REPAIR_NOT_FOUND", "Repair job not found.", status.HTTP_404_NOT_FOUND)
        delivery = await self.repo.get_vehicle_delivery_internal(job.id)
        if delivery is None:
            delivery = VehicleDelivery(
                repair_job_id=job.id,
                customer_id=job.customer_id,
                delivery_status="repair_not_completed",
                quality_check_status="pending",
            )
            self.db.add(delivery)
            await self.db.flush()

        assert_transition(DELIVERY_TRANSITIONS, delivery.delivery_status, payload.delivery_status, "vehicle_delivery")
        delivery.delivery_status = payload.delivery_status
        if payload.quality_check_status is not None:
            delivery.quality_check_status = payload.quality_check_status
        if payload.pickup_location is not None:
            delivery.pickup_location = payload.pickup_location
        if payload.handover_notes is not None:
            delivery.handover_notes = payload.handover_notes
        if payload.final_invoice_reference is not None:
            delivery.final_invoice_reference = payload.final_invoice_reference
        if payload.scheduled_at is not None:
            delivery.scheduled_at = payload.scheduled_at
        await self.db.commit()
        await self.db.refresh(delivery)
        return self._to_delivery_response(delivery)

    async def internal_assign_surveyor(
        self, claim_id: UUID, payload: InternalAssignSurveyorRequest
    ) -> SurveyorAssignmentResponse:
        claim = await self.repo.get_claim_by_id_internal(claim_id)
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        assignment = SurveyorAssignment(
            claim_id=claim.id,
            customer_id=claim.customer_id,
            surveyor_display_name=payload.surveyor_display_name.strip(),
            surveyor_reference=payload.surveyor_reference.strip(),
            organization_reference=payload.organization_reference,
            assignment_status="assigned",
            contact_instructions=payload.contact_instructions,
        )
        self.db.add(assignment)
        await self.db.commit()
        await self.db.refresh(assignment)
        return self._to_surveyor_assignment(assignment)

    async def internal_confirm_appointment(
        self, appointment_id: UUID, payload: InternalConfirmAppointmentRequest
    ) -> SurveyorAppointmentResponse:
        appt = await self.repo.get_appointment_by_id_internal(appointment_id)
        if appt is None:
            raise AppError("APPOINTMENT_NOT_FOUND", "Appointment not found.", status.HTTP_404_NOT_FOUND)
        assert_transition(
            SURVEYOR_APPOINTMENT_TRANSITIONS,
            appt.appointment_status,
            payload.target_status,
            "surveyor_appointment",
        )
        appt.appointment_status = payload.target_status
        if payload.scheduled_at is not None:
            appt.scheduled_at = _ensure_utc(payload.scheduled_at)
        if payload.location is not None:
            appt.location = payload.location.strip()
        if payload.notes_customer is not None:
            appt.notes_customer = payload.notes_customer.strip()
        await self.db.commit()
        await self.db.refresh(appt)
        return self._to_surveyor_appointment(appt)

    async def internal_update_roadside_dispatch(
        self, request_id: UUID, payload: InternalRoadsideDispatchUpdateRequest
    ) -> RoadsideRequestResponse:
        req = await self.repo.get_roadside_request_by_id_internal(request_id)
        if req is None:
            raise AppError("ROADSIDE_REQUEST_NOT_FOUND", "Roadside request not found.", status.HTTP_404_NOT_FOUND)
        assert_transition(ROADSIDE_TRANSITIONS, req.request_status, payload.target_status, "roadside_request")
        req.request_status = payload.target_status
        now = datetime.now(UTC)
        if payload.target_status == "accepted" and req.accepted_at is None:
            req.accepted_at = now
        if payload.target_status == "completed" and req.completed_at is None:
            req.completed_at = now

        assignment = await self.repo.get_latest_roadside_assignment(req.id)
        if payload.provider_name:
            if assignment is None:
                assignment = RoadsideProviderAssignment(
                    assistance_request_id=req.id,
                    customer_id=req.customer_id,
                    provider_name=payload.provider_name.strip(),
                    assigned_resource_reference=payload.assigned_resource_reference,
                    assignment_status=payload.target_status,
                    estimated_arrival_at=payload.estimated_arrival_at,
                    accepted_at=now if payload.target_status == "accepted" else None,
                )
                self.db.add(assignment)
            else:
                assignment.provider_name = payload.provider_name.strip()
                if payload.assigned_resource_reference is not None:
                    assignment.assigned_resource_reference = payload.assigned_resource_reference
                assignment.assignment_status = payload.target_status
                if payload.estimated_arrival_at is not None:
                    assignment.estimated_arrival_at = payload.estimated_arrival_at

        self.db.add(
            RoadsideServiceEvent(
                assistance_request_id=req.id,
                customer_id=req.customer_id,
                event_type=payload.target_status,
                description=payload.description.strip(),
                source="authorized_provider",
            )
        )
        await self.repo.add_notification_safe(
            customer_id=req.customer_id,
            event_type="roadside_status_updated",
            title=f"Roadside {req.public_request_reference}: {payload.target_status.replace('_', ' ')}",
            body=payload.description.strip(),
            dedup_key=f"rsa_st_{req.id}_{payload.target_status}_{uuid4().hex[:6]}",
            action_url=f"/roadside?request={req.id}",
        )
        await self.db.commit()
        await self.db.refresh(req)
        if assignment is not None:
            await self.db.refresh(assignment)
        return self._to_roadside_response(req, assignment)

    async def internal_reply_support_ticket(
        self, ticket_id: UUID, payload: InternalSupportReplyRequest
    ) -> SupportTicketDetailResponse:
        ticket = await self.repo.get_ticket_by_id_internal(ticket_id)
        if ticket is None:
            raise AppError("TICKET_NOT_FOUND", "Support ticket not found.", status.HTTP_404_NOT_FOUND)
        if payload.target_status is not None and payload.target_status != ticket.status:
            assert_transition(SUPPORT_TICKET_TRANSITIONS, ticket.status, payload.target_status, "support_ticket")
            ticket.status = payload.target_status
            if payload.target_status == "resolved":
                ticket.resolved_at = datetime.now(UTC)
        if payload.assigned_team is not None:
            ticket.assigned_team = payload.assigned_team
        if payload.resolution_summary is not None:
            ticket.resolution_summary = payload.resolution_summary.strip()

        self.db.add(
            SupportTicketMessage(
                ticket_id=ticket.id,
                customer_id=ticket.customer_id,
                sender_type="staff",
                sender_reference=payload.staff_reference.strip(),
                message=payload.message.strip(),
                visibility=payload.visibility,
            )
        )
        if payload.visibility == "customer_visible":
            await self.repo.add_notification_safe(
                customer_id=ticket.customer_id,
                event_type="support_ticket_reply",
                title=f"Update on ticket {ticket.ticket_reference}",
                body=payload.message.strip()[:200],
                dedup_key=f"tkt_rep_{ticket.id}_{uuid4().hex[:8]}",
                action_url=f"/support?ticket={ticket.id}",
            )
        await self.db.commit()
        await self.db.refresh(ticket)
        return await self._to_ticket_detail(ticket.customer_id, ticket)

    async def process_provider_webhook(
        self,
        *,
        provider: str,
        raw_body: bytes,
        signature: str,
        external_reference: str | None,
    ) -> dict[str, Any]:
        if provider not in ("roadside", "repair"):
            raise AppError("PROVIDER_NOT_FOUND", "Unknown service webhook provider.", status.HTTP_404_NOT_FOUND)
        secret = (
            self.settings.roadside_webhook_secret
            if provider == "roadside"
            else self.settings.repair_webhook_secret
        )
        if not secret:
            raise AppError(
                "PROVIDER_WEBHOOK_UNAVAILABLE",
                "Service provider webhook integration is not configured.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if not verify_provider_hmac(raw_body, signature, secret):
            raise AppError("INVALID_WEBHOOK_SIGNATURE", "Invalid provider webhook signature.", status.HTTP_400_BAD_REQUEST)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AppError("MALFORMED_WEBHOOK_PAYLOAD", "Malformed JSON webhook payload.", status.HTTP_400_BAD_REQUEST) from exc
        if not isinstance(payload, dict):
            raise AppError("MALFORMED_WEBHOOK_PAYLOAD", "Invalid webhook object.", status.HTTP_400_BAD_REQUEST)

        sha = hashlib.sha256(raw_body).hexdigest()
        ext_ref = (external_reference or str(payload.get("event_id") or "")).strip() or f"sha_{sha[:20]}"
        existing = await self.repo.get_integration_event(provider, ext_ref)
        if existing is not None and existing.processing_status != "failed":
            return {"accepted": True, "external_reference": ext_ref, "processing_status": "ignored_duplicate"}

        evt = existing or ServiceIntegrationEvent(
            provider=provider,
            external_reference=ext_ref,
            event_type=str(payload.get("event_type") or "unknown"),
            signature_verification_status="verified",
            processing_status="processed",
            payload_sha256=sha,
            processed_at=datetime.now(UTC),
        )
        if existing is None:
            self.db.add(evt)
        else:
            evt.processing_status = "processed"
            evt.processed_at = datetime.now(UTC)
        await self.db.commit()
        return {"accepted": True, "external_reference": ext_ref, "processing_status": "processed"}

    # =======================================================================
    # PRIVATE MAPPERS & ELIGIBILITY HELPERS
    # =======================================================================
    def _evaluate_roadside_eligibility(self, policy: Any | None) -> tuple[str, str]:
        if policy is None:
            return (
                "eligibility_unknown",
                "No policy selected; service may require direct payment subject to provider confirmation.",
            )
        if policy.verification_status not in _VERIFIED_POLICY_STATES:
            return (
                "covered_subject_to_verification",
                "Policy is not yet verified; roadside coverage is subject to policy verification.",
            )
        now = datetime.now(UTC)
        if policy.status != "active" or (policy.effective_to and _ensure_utc(policy.effective_to) < now):
            return (
                "not_available",
                "Selected policy is not active or has expired; paid roadside service may still be requested.",
            )
        cov = policy.coverage_summary_json or {}
        if cov.get("roadside_assist") is True or cov.get("rsa_addon") is True:
            return (
                "included_in_policy",
                "Roadside assistance add-on is verified on this active policy (subject to policy terms).",
            )
        return (
            "paid_service",
            "Active policy verified, but roadside assistance add-on is not listed; service may incur charges.",
        )

    def _to_network_response(self, n: InsurerGarageNetwork, now: datetime) -> InsurerNetworkStatusResponse:
        eff_from = _ensure_utc(n.effective_from)
        eff_to = _ensure_utc(n.effective_to) if n.effective_to else None
        is_cashless_active = (
            n.network_status == "cashless_verified"
            and eff_from <= now
            and (eff_to is None or eff_to >= now)
        )
        return InsurerNetworkStatusResponse(
            id=n.id,
            insurer_code=n.insurer_code,
            insurer_name=n.insurer_name,
            network_status=n.network_status,
            cashless_verified_now=is_cashless_active,
            eligible_product_types=list(n.eligible_product_types_json or []),
            vehicle_categories=list(n.vehicle_categories_json or []),
            effective_from=n.effective_from,
            effective_to=n.effective_to,
            verification_source=n.verification_source,
            last_verified_at=n.last_verified_at,
        )

    def _to_garage_response(
        self,
        g: Garage,
        *,
        services: list[Any],
        networks: list[InsurerNetworkStatusResponse],
        distance_km: float | None,
        cashless_eligible_for_query: bool,
    ) -> GarageSummaryResponse:
        return GarageSummaryResponse(
            id=g.id,
            name=g.name,
            address=g.address,
            city=g.city,
            state=g.state,
            postal_code=g.postal_code,
            country=g.country,
            latitude=g.latitude,
            longitude=g.longitude,
            distance_km=distance_km,
            verified_phone=g.verified_phone,
            opening_hours_text=g.opening_hours_text,
            website=g.website,
            garage_status=g.garage_status,
            verification_status=g.verification_status,
            data_source=g.data_source,
            last_verified_at=g.last_verified_at,
            services=[
                GarageServiceResponse(
                    id=s.id,
                    service_type=s.service_type,
                    vehicle_categories=list(s.vehicle_categories_json or []),
                    availability_status=s.availability_status,
                    source=s.source,
                    verified_at=s.verified_at,
                )
                for s in services
            ],
            network_affiliations=networks,
            cashless_eligible_for_query=cashless_eligible_for_query,
        )

    async def _to_repair_summary(self, job: RepairJob) -> RepairJobSummaryResponse:
        claim = await self.repo.get_claim_for_customer(job.customer_id, job.claim_id)
        vehicle = await self.repo.get_vehicle_for_customer(job.customer_id, job.vehicle_id)
        garage_resp: GarageSummaryResponse | None = None
        if job.garage_id is not None:
            g = await self.repo.get_garage_by_id(job.garage_id)
            if g is not None:
                garage_resp = await self.get_garage_detail(g.id)
        return RepairJobSummaryResponse(
            id=job.id,
            repair_reference=job.repair_reference,
            claim_id=job.claim_id,
            claim_number=claim.claim_number if claim else None,
            vehicle_id=job.vehicle_id,
            vehicle_label=(
                f"{vehicle.make} {vehicle.model} ({vehicle.registration_number})"
                if vehicle
                else None
            ),
            policy_id=job.policy_id,
            garage=garage_resp,
            repair_status=job.repair_status,
            delay_reason_customer=job.delay_reason_customer,
            outstanding_info_note=job.outstanding_info_note,
            start_date=job.start_date,
            estimated_completion_date=job.estimated_completion_date,
            estimated_completion_source=job.estimated_completion_source,
            completed_at=job.completed_at,
            updated_at=job.updated_at,
        )

    def _to_repair_event(self, e: RepairEvent) -> RepairEventResponse:
        return RepairEventResponse(
            id=e.id,
            repair_job_id=e.repair_job_id,
            event_type=e.event_type,
            description=e.description,
            source=e.source,
            actor_type=e.actor_type,
            actor_reference=e.actor_reference,
            attachment_document_id=e.attachment_document_id,
            created_at=e.created_at,
        )

    def _to_estimate_response(self, e: RepairEstimate) -> RepairEstimateResponse:
        return RepairEstimateResponse(
            id=e.id,
            repair_job_id=e.repair_job_id,
            estimate_reference=e.estimate_reference,
            estimate_version=e.estimate_version,
            submitted_by=e.submitted_by,
            parts_paise=e.parts_paise,
            labour_paise=e.labour_paise,
            tax_paise=e.tax_paise,
            discount_paise=e.discount_paise,
            estimate_amount_paise=e.estimate_amount_paise,
            currency=e.currency,
            line_items=list(e.line_items_json or []),
            estimate_status=e.estimate_status,
            document_reference=e.document_reference,
            submitted_at=e.submitted_at,
        )

    def _to_approval_response(self, a: RepairApproval) -> RepairApprovalResponse:
        return RepairApprovalResponse(
            id=a.id,
            repair_job_id=a.repair_job_id,
            estimate_id=a.estimate_id,
            approval_status=a.approval_status,
            approved_scope=a.approved_scope,
            approved_amount_paise=a.approved_amount_paise,
            currency=a.currency,
            conditions_customer=a.conditions_customer,
            authorization_source=a.authorization_source,
            reference_document=a.reference_document,
            approved_at=a.approved_at,
        )

    def _to_delivery_response(self, d: VehicleDelivery) -> VehicleDeliveryResponse:
        return VehicleDeliveryResponse(
            id=d.id,
            repair_job_id=d.repair_job_id,
            delivery_status=d.delivery_status,
            quality_check_status=d.quality_check_status,
            pickup_location=d.pickup_location,
            handover_notes=d.handover_notes,
            final_invoice_reference=d.final_invoice_reference,
            scheduled_at=d.scheduled_at,
            delivered_at=d.delivered_at,
            acknowledgement_reference=d.acknowledgement_reference,
            updated_at=d.updated_at,
        )

    def _to_surveyor_assignment(self, a: SurveyorAssignment) -> SurveyorAssignmentResponse:
        return SurveyorAssignmentResponse(
            id=a.id,
            claim_id=a.claim_id,
            surveyor_display_name=a.surveyor_display_name,
            surveyor_reference=a.surveyor_reference,
            organization_reference=a.organization_reference,
            assignment_status=a.assignment_status,
            contact_instructions=a.contact_instructions,
            created_at=a.created_at,
        )

    def _to_surveyor_appointment(self, a: SurveyorAppointment) -> SurveyorAppointmentResponse:
        return SurveyorAppointmentResponse(
            id=a.id,
            assignment_id=a.assignment_id,
            claim_id=a.claim_id,
            scheduled_at=a.scheduled_at,
            timezone=a.timezone,
            location=a.location,
            appointment_status=a.appointment_status,
            preparation_checklist=list(a.preparation_checklist_json or []),
            reschedule_reference=a.reschedule_reference,
            notes_customer=a.notes_customer,
            created_at=a.created_at,
            updated_at=a.updated_at,
        )

    def _to_roadside_response(
        self,
        req: RoadsideAssistanceRequest,
        assignment: RoadsideProviderAssignment | None,
    ) -> RoadsideRequestResponse:
        return RoadsideRequestResponse(
            id=req.id,
            public_request_reference=req.public_request_reference,
            vehicle_id=req.vehicle_id,
            policy_id=req.policy_id,
            assistance_type=req.assistance_type,
            request_status=req.request_status,
            coverage_eligibility_status=req.coverage_eligibility_status,
            eligibility_explanation=req.eligibility_explanation,
            location_address=req.location_address,
            latitude_approx=req.latitude_approx,
            longitude_approx=req.longitude_approx,
            contact_phone_masked=req.contact_phone_masked,
            issue_description=req.issue_description,
            vehicle_condition=req.vehicle_condition,
            obstructing_traffic=req.obstructing_traffic,
            provider_reference=req.provider_reference,
            assignment=(
                RoadsideProviderAssignmentResponse(
                    id=assignment.id,
                    provider_name=assignment.provider_name,
                    assigned_resource_reference=assignment.assigned_resource_reference,
                    assignment_status=assignment.assignment_status,
                    estimated_arrival_at=assignment.estimated_arrival_at,
                    accepted_at=assignment.accepted_at,
                    updated_at=assignment.updated_at,
                )
                if assignment
                else None
            ),
            submitted_at=req.submitted_at,
            accepted_at=req.accepted_at,
            completed_at=req.completed_at,
            updated_at=req.updated_at,
        )

    def _to_ticket_summary(self, t: SupportTicket) -> SupportTicketSummaryResponse:
        return SupportTicketSummaryResponse(
            id=t.id,
            ticket_reference=t.ticket_reference,
            category=t.category,
            subject=t.subject,
            status=t.status,
            priority=t.priority,
            assigned_team=t.assigned_team,
            preferred_contact_method=t.preferred_contact_method,
            related_claim_id=t.related_claim_id,
            related_policy_id=t.related_policy_id,
            related_vehicle_id=t.related_vehicle_id,
            related_payment_id=t.related_payment_id,
            resolution_summary=t.resolution_summary,
            feedback_rating=t.feedback_rating,
            created_at=t.created_at,
            updated_at=t.updated_at,
            resolved_at=t.resolved_at,
        )

    def _to_ticket_message(self, m: SupportTicketMessage) -> SupportMessageResponse:
        return SupportMessageResponse(
            id=m.id,
            ticket_id=m.ticket_id,
            sender_type=m.sender_type,
            sender_reference=m.sender_reference,
            message=m.message,
            created_at=m.created_at,
        )

    async def _to_ticket_detail(
        self, customer_id: UUID, t: SupportTicket
    ) -> SupportTicketDetailResponse:
        msgs = await self.repo.list_customer_visible_ticket_messages(customer_id, t.id)
        atts = await self.repo.list_ticket_attachments(customer_id, t.id)
        return SupportTicketDetailResponse(
            **self._to_ticket_summary(t).model_dump(),
            description=t.description,
            feedback_comment=t.feedback_comment,
            messages=[self._to_ticket_message(m) for m in msgs],
            attachments=[
                SupportAttachmentResponse(
                    id=a.id,
                    ticket_id=a.ticket_id,
                    message_id=a.message_id,
                    document_id=a.document_id,
                    created_at=a.created_at,
                )
                for a in atts
            ],
        )

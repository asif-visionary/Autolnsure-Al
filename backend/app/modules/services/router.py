"""FastAPI routers for Phase 7 Repair Tracking, Surveyors, Garages, Roadside & Support."""

from __future__ import annotations

import hmac
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.services.schemas import (
    CancelRoadsideRequest,
    ClaimSurveyorSummaryResponse,
    CreateRoadsideRequest,
    CreateSupportTicketRequest,
    CreateSurveyorAppointmentRequest,
    DeliveryAcknowledgeRequest,
    EmergencyContactsResponse,
    GarageSearchResponse,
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
    RoadsideRequestResponse,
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
from app.modules.services.service import ServicesService

router = APIRouter(tags=["Phase 7 Services & Support"])


def _verify_internal_token(x_internal_service_token: str | None) -> None:
    expected = get_settings().internal_service_token
    if not expected or not x_internal_service_token or not hmac.compare_digest(
        expected, x_internal_service_token
    ):
        raise AppError(
            "FORBIDDEN_INTERNAL_ACCESS",
            "Valid internal service token required.",
            status.HTTP_403_FORBIDDEN,
        )


# ---------------------------------------------------------------------------
# 1. Repair Tracking
# ---------------------------------------------------------------------------
@router.get("/customer/repairs", response_model=list[RepairJobSummaryResponse])
async def list_repairs(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[RepairJobSummaryResponse]:
    return await ServicesService(db).list_repairs(principal)


@router.get("/customer/repairs/{repair_id}", response_model=RepairJobDetailResponse)
async def get_repair_detail(
    repair_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RepairJobDetailResponse:
    return await ServicesService(db).get_repair_detail(principal, repair_id)


@router.get("/customer/repairs/{repair_id}/timeline", response_model=list[RepairEventResponse])
async def list_repair_timeline(
    repair_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[RepairEventResponse]:
    return await ServicesService(db).list_repair_timeline(principal, repair_id)


@router.get("/customer/repairs/{repair_id}/estimates", response_model=list[RepairEstimateResponse])
async def list_repair_estimates(
    repair_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[RepairEstimateResponse]:
    return await ServicesService(db).list_repair_estimates(principal, repair_id)


@router.get("/customer/repairs/{repair_id}/approvals", response_model=list[RepairApprovalResponse])
async def list_repair_approvals(
    repair_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[RepairApprovalResponse]:
    return await ServicesService(db).list_repair_approvals(principal, repair_id)


@router.get("/customer/repairs/{repair_id}/delivery", response_model=VehicleDeliveryResponse)
async def get_repair_delivery(
    repair_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDeliveryResponse:
    return await ServicesService(db).get_repair_delivery(principal, repair_id)


@router.post("/customer/repairs/{repair_id}/delivery/acknowledge", response_model=VehicleDeliveryResponse)
async def acknowledge_repair_delivery(
    repair_id: UUID,
    payload: DeliveryAcknowledgeRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> VehicleDeliveryResponse:
    return await ServicesService(db).acknowledge_delivery(principal, repair_id, payload)


# ---------------------------------------------------------------------------
# 2. Surveyor Appointments
# ---------------------------------------------------------------------------
@router.get("/customer/claims/{claim_id}/surveyor", response_model=ClaimSurveyorSummaryResponse)
async def get_claim_surveyor(
    claim_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ClaimSurveyorSummaryResponse:
    return await ServicesService(db).get_claim_surveyor(principal, claim_id)


@router.get("/customer/surveyor-appointments", response_model=list[SurveyorAppointmentResponse])
async def list_surveyor_appointments(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[SurveyorAppointmentResponse]:
    return await ServicesService(db).list_surveyor_appointments(principal)


@router.post(
    "/customer/claims/{claim_id}/surveyor-appointment-requests",
    response_model=SurveyorAppointmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def request_surveyor_appointment(
    claim_id: UUID,
    payload: CreateSurveyorAppointmentRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SurveyorAppointmentResponse:
    rate_limiter.check_and_consume(f"surv-appt:{principal.user_id}", limit=15, window_seconds=600)
    return await ServicesService(db).request_surveyor_appointment(principal, claim_id, payload)


@router.post(
    "/customer/surveyor-appointments/{appointment_id}/reschedule-requests",
    response_model=SurveyorAppointmentResponse,
)
async def reschedule_surveyor_appointment(
    appointment_id: UUID,
    payload: RescheduleSurveyorAppointmentRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SurveyorAppointmentResponse:
    rate_limiter.check_and_consume(f"surv-resched:{principal.user_id}", limit=15, window_seconds=600)
    return await ServicesService(db).request_appointment_reschedule(principal, appointment_id, payload)


# ---------------------------------------------------------------------------
# 3. Garage Locator
# ---------------------------------------------------------------------------
@router.get("/customer/garages", response_model=GarageSearchResponse)
async def search_garages(
    q: str | None = Query(default=None, max_length=120),
    city: str | None = Query(default=None, max_length=80),
    postal_code: str | None = Query(default=None, max_length=20),
    service_type: str | None = Query(default=None, max_length=64),
    insurer_code: str | None = Query(default=None, max_length=64),
    cashless_only: bool = Query(default=False),
    verified_only: bool = Query(default=False),
    _principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GarageSearchResponse:
    return await ServicesService(db).search_garages(
        q=q,
        city=city,
        postal_code=postal_code,
        service_type=service_type,
        insurer_code=insurer_code,
        cashless_only=cashless_only,
        verified_only=verified_only,
    )


@router.get("/customer/garages/nearby", response_model=GarageSearchResponse)
async def search_nearby_garages(
    latitude: float | None = Query(default=None, ge=-90.0, le=90.0),
    longitude: float | None = Query(default=None, ge=-180.0, le=180.0),
    radius_km: float = Query(default=25.0, ge=1.0, le=200.0),
    postal_code: str | None = Query(default=None, max_length=20),
    insurer_code: str | None = Query(default=None, max_length=64),
    cashless_only: bool = Query(default=False),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GarageSearchResponse:
    # P7-AUD-04: Rate-limit nearby coordinate/geocoding queries per customer
    rate_limiter.check_and_consume(f"garage-nearby:{principal.user_id}", limit=60, window_seconds=60)
    return await ServicesService(db).search_garages(
        postal_code=postal_code,
        insurer_code=insurer_code,
        cashless_only=cashless_only,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
    )


@router.get("/customer/garages/{garage_id}", response_model=GarageSummaryResponse)
async def get_garage_detail(
    garage_id: UUID,
    _principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GarageSummaryResponse:
    return await ServicesService(db).get_garage_detail(garage_id)


@router.get("/customer/garages/{garage_id}/network-status", response_model=list[InsurerNetworkStatusResponse])
async def get_garage_network_status(
    garage_id: UUID,
    _principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[InsurerNetworkStatusResponse]:
    return await ServicesService(db).get_garage_network_status(garage_id)


# ---------------------------------------------------------------------------
# 4. Roadside Assistance & Emergency Information
# ---------------------------------------------------------------------------
@router.get("/customer/roadside-assistance/services", response_model=RoadsideServicesResponse)
async def get_roadside_services(
    _principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RoadsideServicesResponse:
    return await ServicesService(db).get_roadside_services()


@router.post(
    "/customer/roadside-assistance/requests",
    response_model=RoadsideRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_roadside_request(
    payload: CreateRoadsideRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RoadsideRequestResponse:
    rate_limiter.check_and_consume(f"rsa-create:{principal.user_id}", limit=10, window_seconds=600)
    return await ServicesService(db).create_roadside_request(
        principal, payload, idempotency_key=idempotency_key
    )


@router.get("/customer/roadside-assistance/requests", response_model=list[RoadsideRequestResponse])
async def list_roadside_requests(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[RoadsideRequestResponse]:
    return await ServicesService(db).list_roadside_requests(principal)


@router.get("/customer/roadside-assistance/requests/{request_id}", response_model=RoadsideRequestResponse)
async def get_roadside_request(
    request_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RoadsideRequestResponse:
    return await ServicesService(db).get_roadside_request(principal, request_id)


@router.get(
    "/customer/roadside-assistance/requests/{request_id}/timeline",
    response_model=list[RoadsideServiceEventResponse],
)
async def list_roadside_timeline(
    request_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[RoadsideServiceEventResponse]:
    return await ServicesService(db).list_roadside_timeline(principal, request_id)


@router.post(
    "/customer/roadside-assistance/requests/{request_id}/cancellation-requests",
    response_model=RoadsideRequestResponse,
)
async def cancel_roadside_request(
    request_id: UUID,
    payload: CancelRoadsideRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RoadsideRequestResponse:
    return await ServicesService(db).cancel_roadside_request(principal, request_id, payload)


@router.get("/customer/emergency-contacts", response_model=EmergencyContactsResponse)
async def get_emergency_contacts(
    _principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> EmergencyContactsResponse:
    return await ServicesService(db).get_emergency_contacts()


@router.get("/customer/support/contact-information", response_model=EmergencyContactsResponse)
async def get_support_contact_information(
    _principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> EmergencyContactsResponse:
    return await ServicesService(db).get_emergency_contacts()


# ---------------------------------------------------------------------------
# 5. Customer Support Tickets
# ---------------------------------------------------------------------------
@router.post(
    "/customer/support/tickets",
    response_model=SupportTicketDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_support_ticket(
    payload: CreateSupportTicketRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketDetailResponse:
    rate_limiter.check_and_consume(f"tkt-create:{principal.user_id}", limit=15, window_seconds=600)
    return await ServicesService(db).create_support_ticket(
        principal, payload, idempotency_key=idempotency_key
    )


@router.get("/customer/support/tickets", response_model=list[SupportTicketSummaryResponse])
async def list_support_tickets(
    category: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[SupportTicketSummaryResponse]:
    return await ServicesService(db).list_support_tickets(
        principal, category=category, status_filter=status_filter
    )


@router.get("/customer/support/tickets/{ticket_id}", response_model=SupportTicketDetailResponse)
async def get_support_ticket(
    ticket_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketDetailResponse:
    return await ServicesService(db).get_support_ticket(principal, ticket_id)


@router.post(
    "/customer/support/tickets/{ticket_id}/messages",
    response_model=SupportMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_support_message(
    ticket_id: UUID,
    payload: SupportMessageCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SupportMessageResponse:
    rate_limiter.check_and_consume(f"tkt-msg:{principal.user_id}", limit=40, window_seconds=600)
    return await ServicesService(db).add_customer_message(principal, ticket_id, payload)


@router.post(
    "/customer/support/tickets/{ticket_id}/attachments",
    response_model=SupportAttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def attach_support_document(
    ticket_id: UUID,
    payload: SupportAttachmentLinkRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SupportAttachmentResponse:
    return await ServicesService(db).attach_document_to_ticket(principal, ticket_id, payload)


@router.post(
    "/customer/support/tickets/{ticket_id}/escalate",
    response_model=SupportTicketSummaryResponse,
)
async def escalate_support_ticket(
    ticket_id: UUID,
    payload: SupportReopenRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketSummaryResponse:
    return await ServicesService(db).escalate_ticket(principal, ticket_id, payload)


@router.post(
    "/customer/support/tickets/{ticket_id}/reopen-requests",
    response_model=SupportTicketSummaryResponse,
)
async def reopen_support_ticket(
    ticket_id: UUID,
    payload: SupportReopenRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketSummaryResponse:
    return await ServicesService(db).reopen_ticket(principal, ticket_id, payload)


@router.post(
    "/customer/support/tickets/{ticket_id}/feedback",
    response_model=SupportTicketSummaryResponse,
)
async def submit_support_feedback(
    ticket_id: UUID,
    payload: SupportFeedbackRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketSummaryResponse:
    return await ServicesService(db).submit_ticket_feedback(principal, ticket_id, payload)


# ---------------------------------------------------------------------------
# 6. Provider Webhooks & Internal Operations Endpoints
# ---------------------------------------------------------------------------
@router.post("/webhooks/services/{provider}")
async def service_provider_webhook(
    provider: str,
    request: Request,
    x_provider_signature: str = Header(default="", alias="X-Provider-Signature"),
    x_provider_event_id: str | None = Header(default=None, alias="X-Provider-Event-Id"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"webhook-svc:{client_ip}", limit=300, window_seconds=60)
    raw_body = await request.body()
    return await ServicesService(db).process_provider_webhook(
        provider=provider,
        raw_body=raw_body,
        signature=x_provider_signature,
        external_reference=x_provider_event_id,
    )


@router.post("/internal/services/repairs", response_model=RepairJobSummaryResponse, status_code=status.HTTP_201_CREATED)
async def internal_create_repair_job(
    payload: InternalCreateRepairJobRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> RepairJobSummaryResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_create_repair_job(payload)


@router.post("/internal/services/repairs/{repair_id}/status", response_model=RepairJobSummaryResponse)
async def internal_update_repair_status(
    repair_id: UUID,
    payload: InternalUpdateRepairStatusRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> RepairJobSummaryResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_update_repair_status(repair_id, payload)


@router.post("/internal/services/repairs/{repair_id}/estimates", response_model=RepairEstimateResponse, status_code=status.HTTP_201_CREATED)
async def internal_add_estimate(
    repair_id: UUID,
    payload: InternalAddEstimateRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> RepairEstimateResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_add_estimate(repair_id, payload)


@router.post("/internal/services/repairs/{repair_id}/approvals", response_model=RepairApprovalResponse, status_code=status.HTTP_201_CREATED)
async def internal_update_approval(
    repair_id: UUID,
    payload: InternalUpdateApprovalRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> RepairApprovalResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_update_approval(repair_id, payload)


@router.post("/internal/services/repairs/{repair_id}/delivery", response_model=VehicleDeliveryResponse)
async def internal_update_delivery(
    repair_id: UUID,
    payload: InternalUpdateDeliveryRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> VehicleDeliveryResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_update_delivery(repair_id, payload)


@router.post("/internal/services/claims/{claim_id}/surveyor", response_model=SurveyorAssignmentResponse, status_code=status.HTTP_201_CREATED)
async def internal_assign_surveyor(
    claim_id: UUID,
    payload: InternalAssignSurveyorRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> SurveyorAssignmentResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_assign_surveyor(claim_id, payload)


@router.post("/internal/services/surveyor-appointments/{appointment_id}/status", response_model=SurveyorAppointmentResponse)
async def internal_confirm_appointment(
    appointment_id: UUID,
    payload: InternalConfirmAppointmentRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> SurveyorAppointmentResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_confirm_appointment(appointment_id, payload)


@router.post("/internal/services/roadside/{request_id}/dispatch", response_model=RoadsideRequestResponse)
async def internal_update_roadside_dispatch(
    request_id: UUID,
    payload: InternalRoadsideDispatchUpdateRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> RoadsideRequestResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_update_roadside_dispatch(request_id, payload)


@router.post("/internal/services/support/tickets/{ticket_id}/reply", response_model=SupportTicketDetailResponse)
async def internal_reply_support_ticket(
    ticket_id: UUID,
    payload: InternalSupportReplyRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketDetailResponse:
    _verify_internal_token(x_internal_service_token)
    return await ServicesService(db).internal_reply_support_ticket(ticket_id, payload)

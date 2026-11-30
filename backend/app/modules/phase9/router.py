"""Phase 9 FastAPI Routes: Notifications, Grievances, Education, Settings & Privacy."""

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.phase9.education_service import EducationService
from app.modules.phase9.grievances_service import GrievancesService
from app.modules.phase9.notifications_service import NotificationsService
from app.modules.phase9.privacy_settings_service import PrivacySettingsService
from app.modules.phase9.schemas import (
    AccidentGuidanceStepResponse,
    AccountDeletionRequestCreate,
    CustomerSettingsResponse,
    CustomerSettingsUpdateRequest,
    GlossaryEntryResponse,
    GrievanceAttachmentCreateRequest,
    GrievanceCreateRequest,
    GrievanceDetailResponse,
    GrievanceEscalateRequest,
    GrievanceFeedbackRequest,
    GrievanceListResponse,
    GrievanceMessageCreateRequest,
    MarkAllReadResponse,
    NotificationCenterResponse,
    NotificationDetailResponse,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdateRequest,
    NotificationWebhookAckResponse,
    PolicyComparisonRequest,
    PolicyComparisonResponse,
    PrivacyOverviewResponse,
    PrivacyRequestCreate,
    PrivacyRequestResponse,
)

router = APIRouter(tags=["Phase 9: Communications, Grievances, Education & Privacy"])


# ---------------------------------------------------------------------------
# Notifications & Preferences
# ---------------------------------------------------------------------------
@router.get("/customer/notifications", response_model=NotificationCenterResponse)
async def list_customer_notifications(
    unread_only: bool = Query(default=False),
    channel: str | None = Query(default=None, max_length=24),
    event_type: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> NotificationCenterResponse:
    return await NotificationsService(db).list_notifications(
        principal,
        unread_only=unread_only,
        channel=channel,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )


@router.get("/customer/notifications/preferences", response_model=NotificationPreferenceResponse)
async def get_notification_preferences(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferenceResponse:
    return await NotificationsService(db).get_preferences_response(principal)


@router.patch("/customer/notifications/preferences", response_model=NotificationPreferenceResponse)
async def update_notification_preferences(
    payload: NotificationPreferenceUpdateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferenceResponse:
    return await NotificationsService(db).update_preferences(principal, payload)


@router.post("/customer/notifications/mark-all-read", response_model=MarkAllReadResponse)
async def mark_all_notifications_read(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> MarkAllReadResponse:
    return await NotificationsService(db).mark_all_read(principal)


@router.get("/customer/notifications/{notification_id}", response_model=NotificationDetailResponse)
async def get_notification_detail(
    notification_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> NotificationDetailResponse:
    return await NotificationsService(db).get_notification_detail(principal, notification_id)


@router.post("/webhooks/notifications/{provider_name}", response_model=NotificationWebhookAckResponse)
async def receive_notification_webhook(
    provider_name: str,
    request: Request,
    x_notification_signature: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> NotificationWebhookAckResponse:
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise AppError("INVALID_JSON", "Invalid JSON webhook payload.", status.HTTP_400_BAD_REQUEST) from exc
    if not isinstance(payload, dict):
        raise AppError("INVALID_JSON", "Webhook payload must be a JSON object.", status.HTTP_400_BAD_REQUEST)

    return await NotificationsService(db).process_delivery_webhook(
        provider_name=provider_name,
        raw_body=raw_body,
        signature_header=x_notification_signature,
        payload=payload,
    )


# ---------------------------------------------------------------------------
# Grievances & Escalations
# ---------------------------------------------------------------------------
@router.get("/customer/grievances", response_model=GrievanceListResponse)
async def list_grievances(
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GrievanceListResponse:
    return await GrievancesService(db).list_grievances(
        principal, status_filter=status_filter, limit=limit, offset=offset
    )


@router.post(
    "/customer/grievances",
    response_model=GrievanceDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_grievance(
    payload: GrievanceCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GrievanceDetailResponse:
    rate_limiter.check_and_consume(f"grievance_create:{principal.user_id}", limit=10, window_seconds=300)
    return await GrievancesService(db).create_grievance(principal, payload)


@router.get("/customer/grievances/{grievance_id}", response_model=GrievanceDetailResponse)
async def get_grievance_detail(
    grievance_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GrievanceDetailResponse:
    return await GrievancesService(db).get_grievance_detail(principal, grievance_id)


@router.post("/customer/grievances/{grievance_id}/messages", response_model=GrievanceDetailResponse)
async def add_grievance_message(
    grievance_id: UUID,
    payload: GrievanceMessageCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GrievanceDetailResponse:
    return await GrievancesService(db).add_message(principal, grievance_id, payload)


@router.post("/customer/grievances/{grievance_id}/attachments", response_model=GrievanceDetailResponse)
async def add_grievance_attachment(
    grievance_id: UUID,
    payload: GrievanceAttachmentCreateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GrievanceDetailResponse:
    return await GrievancesService(db).add_attachment(principal, grievance_id, payload)


@router.post("/customer/grievances/{grievance_id}/escalate", response_model=GrievanceDetailResponse)
async def escalate_grievance(
    grievance_id: UUID,
    payload: GrievanceEscalateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GrievanceDetailResponse:
    return await GrievancesService(db).escalate_grievance(principal, grievance_id, payload)


@router.post("/customer/grievances/{grievance_id}/reopen", response_model=GrievanceDetailResponse)
async def reopen_grievance(
    grievance_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GrievanceDetailResponse:
    return await GrievancesService(db).reopen_grievance(principal, grievance_id)


@router.post("/customer/grievances/{grievance_id}/feedback", response_model=GrievanceDetailResponse)
async def submit_grievance_feedback(
    grievance_id: UUID,
    payload: GrievanceFeedbackRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GrievanceDetailResponse:
    return await GrievancesService(db).submit_feedback(principal, grievance_id, payload)


# ---------------------------------------------------------------------------
# Insurance Education (Glossary, Accident Guidance, Policy Comparison)
# ---------------------------------------------------------------------------
@router.get("/education/glossary", response_model=list[GlossaryEntryResponse])
async def list_glossary(
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=40),
    db: AsyncSession = Depends(get_db),
) -> list[GlossaryEntryResponse]:
    return EducationService(db).list_glossary(query=q, category=category)


@router.get("/education/accident-guidance", response_model=list[AccidentGuidanceStepResponse])
async def get_accident_guidance(
    db: AsyncSession = Depends(get_db),
) -> list[AccidentGuidanceStepResponse]:
    return EducationService(db).get_accident_guidance()


@router.post("/customer/education/policy-compare", response_model=PolicyComparisonResponse)
async def compare_customer_policies(
    payload: PolicyComparisonRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PolicyComparisonResponse:
    return await EducationService(db).compare_policies(principal, payload)


# ---------------------------------------------------------------------------
# Customer Language & Accessibility Settings
# ---------------------------------------------------------------------------
@router.get("/customer/settings", response_model=CustomerSettingsResponse)
async def get_customer_settings(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerSettingsResponse:
    return await PrivacySettingsService(db).get_settings_response(principal)


@router.patch("/customer/settings", response_model=CustomerSettingsResponse)
async def update_customer_settings(
    payload: CustomerSettingsUpdateRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> CustomerSettingsResponse:
    return await PrivacySettingsService(db).update_settings(principal, payload)


# ---------------------------------------------------------------------------
# Privacy, Consent Overview & Account Deletion Requests
# ---------------------------------------------------------------------------
@router.get("/customer/privacy/overview", response_model=PrivacyOverviewResponse)
async def get_privacy_overview(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PrivacyOverviewResponse:
    return await PrivacySettingsService(db).get_privacy_overview(principal)


@router.post(
    "/customer/privacy/requests",
    response_model=PrivacyRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_privacy_request(
    payload: PrivacyRequestCreate,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PrivacyRequestResponse:
    return await PrivacySettingsService(db).create_privacy_request(principal, payload)


@router.post(
    "/customer/privacy/deletion-request",
    response_model=PrivacyRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_account_deletion_request(
    request: Request,
    payload: AccountDeletionRequestCreate,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PrivacyRequestResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await PrivacySettingsService(db).create_account_deletion_request(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.post(
    "/customer/privacy/deletion-request/{request_id}/cancel",
    response_model=PrivacyRequestResponse,
)
async def cancel_account_deletion_request(
    request_id: UUID,
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PrivacyRequestResponse:
    client_ip = request.client.host if request.client else "unknown"
    return await PrivacySettingsService(db).cancel_deletion_request(
        principal, request_id, ip_hash=hash_ip(client_ip)
    )

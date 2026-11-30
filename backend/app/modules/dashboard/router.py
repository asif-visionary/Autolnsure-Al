"""Customer Dashboard, Activity Feed, and Notifications Preview API Routes."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentPrincipal, require_roles
from app.modules.dashboard.schemas import (
    ActivityFeedPageResponse,
    DashboardSummaryResponse,
    MarkNotificationReadResponse,
    NotificationsPreviewSection,
)
from app.modules.dashboard.service import DashboardService

router = APIRouter(prefix="/customer", tags=["Customer Dashboard & Notifications"])


@router.get("/dashboard", response_model=DashboardSummaryResponse)
async def get_customer_dashboard(
    request: Request,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryResponse:
    api_origin = str(request.base_url).rstrip("/")
    return await DashboardService(db, api_origin=api_origin).get_dashboard(principal)


@router.get("/activities", response_model=ActivityFeedPageResponse)
async def list_customer_activities(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=50),
    event_type: str | None = Query(default=None, max_length=64),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ActivityFeedPageResponse:
    return await DashboardService(db).list_activities(
        principal,
        cursor=cursor,
        limit=limit,
        event_type=event_type,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/notifications/preview", response_model=NotificationsPreviewSection)
async def get_notifications_preview(
    limit: int = Query(default=5, ge=1, le=20),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> NotificationsPreviewSection:
    return await DashboardService(db).get_notifications_preview(principal, limit=limit)


@router.patch("/notifications/{notification_id}/read", response_model=MarkNotificationReadResponse)
async def mark_notification_read(
    notification_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> MarkNotificationReadResponse:
    return await DashboardService(db).mark_notification_read(principal, notification_id)

"""FastAPI routes for System-Wide Notifications, Templates, and Admin Delivery Monitoring."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentPrincipal, get_current_principal
from app.modules.phase9.system_notifications_service import SystemNotificationService
from app.modules.phase9.system_schemas import (
    AdminDeliveryOverviewResponse,
    AdminOutboxDeliveryItem,
    NotificationTemplateCreateRequest,
    NotificationTemplateItem,
    NotificationTemplateUpdateRequest,
    SystemEventDispatchRequest,
    SystemEventDispatchResponse,
    SystemNotificationListResponse,
    UnreadCountResponse,
)
from app.modules.staff.rbac import StaffPrincipal, require_staff_permissions

router = APIRouter(tags=["System Notifications"])


@router.get("/notifications", response_model=SystemNotificationListResponse)
async def list_my_system_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> SystemNotificationListResponse:
    return await SystemNotificationService(db).list_my_notifications(
        principal, unread_only=unread_only, limit=limit
    )


@router.get("/notifications/unread-count", response_model=UnreadCountResponse)
async def get_my_unread_count(
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> UnreadCountResponse:
    cnt = await SystemNotificationService(db).get_unread_count(principal)
    return UnreadCountResponse(unread_count=cnt)


@router.patch("/notifications/{notification_id}/read")
async def mark_system_notification_read(
    notification_id: UUID,
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await SystemNotificationService(db).mark_read(principal, notification_id)
    return {"status": "read"}


@router.patch("/notifications/read-all")
async def mark_all_system_notifications_read(
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    count = await SystemNotificationService(db).mark_all_read(principal)
    return {"marked_count": count}


@router.get("/admin/notifications", response_model=AdminDeliveryOverviewResponse)
@router.get("/admin/notifications/delivery-status", response_model=AdminDeliveryOverviewResponse)
async def get_admin_notification_delivery_status(
    limit: int = Query(default=50, ge=1, le=200),
    _staff: StaffPrincipal = Depends(require_staff_permissions("notifications.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminDeliveryOverviewResponse:
    return await SystemNotificationService(db).get_delivery_overview(limit=limit)


@router.get("/admin/notifications/failed", response_model=list[AdminOutboxDeliveryItem])
async def list_failed_notifications(
    _staff: StaffPrincipal = Depends(require_staff_permissions("notifications.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[AdminOutboxDeliveryItem]:
    return await SystemNotificationService(db).list_failed_deliveries()


@router.post("/admin/notifications/{outbox_id}/retry", response_model=AdminOutboxDeliveryItem)
async def retry_failed_notification(
    outbox_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("notifications.manage")),
    db: AsyncSession = Depends(get_db),
) -> AdminOutboxDeliveryItem:
    return await SystemNotificationService(db).retry_outbox_delivery(staff, outbox_id)


@router.post("/admin/notifications/dispatch", response_model=SystemEventDispatchResponse)
async def dispatch_system_notification_event(
    payload: SystemEventDispatchRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("notifications.manage")),
    db: AsyncSession = Depends(get_db),
) -> SystemEventDispatchResponse:
    return await SystemNotificationService(db).dispatch_system_event(staff, payload)


@router.get("/admin/notification-templates", response_model=list[NotificationTemplateItem])
async def list_notification_templates(
    _staff: StaffPrincipal = Depends(require_staff_permissions("notifications.templates.manage")),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationTemplateItem]:
    return await SystemNotificationService(db).list_templates()


@router.post(
    "/admin/notification-templates",
    response_model=NotificationTemplateItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_notification_template(
    payload: NotificationTemplateCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("notifications.templates.manage")),
    db: AsyncSession = Depends(get_db),
) -> NotificationTemplateItem:
    return await SystemNotificationService(db).create_template(staff, payload)


@router.patch(
    "/admin/notification-templates/{template_id}",
    response_model=NotificationTemplateItem,
)
async def update_notification_template(
    template_id: UUID,
    payload: NotificationTemplateUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("notifications.templates.manage")),
    db: AsyncSession = Depends(get_db),
) -> NotificationTemplateItem:
    return await SystemNotificationService(db).update_template(staff, template_id, payload)

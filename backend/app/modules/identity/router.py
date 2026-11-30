"""Identity & Auth REST API Routes (/api/v1/auth/* and /api/v1/admin/*)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import (
    AuthenticatedClaims,
    CurrentPrincipal,
    get_current_principal,
    require_aal2,
    require_roles,
    verify_jwt_claims,
)
from app.modules.identity.repository import IdentityRepository
from app.modules.identity.schemas import (
    AdminRoleAssignRequest,
    AdminRoleAssignResponse,
    AuthAuditEventResponse,
    AuthContextResponse,
    AuthEventCreateRequest,
    AuthStatusResponse,
    LogoutAllResponse,
    SecurityActivityResponse,
    SessionSyncRequest,
)
from app.modules.identity.service import IdentityService

router = APIRouter(tags=["Identity & Auth"])


@router.post("/auth/session-sync", response_model=AuthContextResponse)
async def session_sync(
    request: Request,
    payload: SessionSyncRequest | None = None,
    claims: AuthenticatedClaims = Depends(verify_jwt_claims),
    db: AsyncSession = Depends(get_db),
) -> AuthContextResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"session_sync:{client_ip}", limit=30, window_seconds=60)
    service = IdentityService(db)
    return await service.sync_session(
        claims=claims,
        payload=payload,
        ip_hash=hash_ip(client_ip),
        user_agent=request.headers.get("user-agent"),
    )


@router.get("/auth/me", response_model=AuthContextResponse)
async def get_me(
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AuthContextResponse:
    service = IdentityService(db)
    return await service.get_context(principal)


@router.get("/auth/status", response_model=AuthStatusResponse)
async def get_auth_status(
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AuthStatusResponse:
    service = IdentityService(db)
    return await service.get_status(principal)


@router.post("/auth/events", status_code=status.HTTP_202_ACCEPTED)
async def record_auth_event(
    request: Request,
    payload: AuthEventCreateRequest,
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    rate_limiter.check_and_consume(f"auth_events:{principal.user_id}", limit=20, window_seconds=60)
    client_ip = request.client.host if request.client else "unknown"
    service = IdentityService(db)
    await service.record_client_auth_event(
        principal=principal,
        payload=payload,
        ip_hash=hash_ip(client_ip),
        user_agent=request.headers.get("user-agent"),
    )
    return {"status": "recorded"}


@router.get("/auth/security/activity", response_model=SecurityActivityResponse)
async def get_auth_security_activity(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> SecurityActivityResponse:
    repo = IdentityRepository(db)
    events, total = await repo.list_customer_audit_events(
        principal.user_id, limit=limit, offset=offset
    )
    return SecurityActivityResponse(
        items=[
            AuthAuditEventResponse(
                id=e.id,
                event_type=e.event_type,
                provider=e.provider,
                event_time=e.event_time,
                outcome=e.outcome,
                safe_metadata=e.safe_metadata,
            )
            for e in events
        ],
        total_items=total,
    )


@router.post("/auth/logout-all", response_model=LogoutAllResponse)
async def logout_all(
    request: Request,
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> LogoutAllResponse:
    rate_limiter.check_and_consume(f"logout_all:{principal.user_id}", limit=5, window_seconds=60)
    client_ip = request.client.host if request.client else "unknown"
    service = IdentityService(db)
    return await service.logout_all_sessions(
        principal=principal,
        ip_hash=hash_ip(client_ip),
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/admin/users/{user_id}/role", response_model=AdminRoleAssignResponse)
async def assign_user_role(
    user_id: UUID,
    request: Request,
    payload: AdminRoleAssignRequest,
    admin_principal: CurrentPrincipal = Depends(require_roles("admin")),
    _aal2: CurrentPrincipal = Depends(require_aal2),
    db: AsyncSession = Depends(get_db),
) -> AdminRoleAssignResponse:
    client_ip = request.client.host if request.client else "unknown"
    service = IdentityService(db)
    return await service.assign_role_as_admin(
        admin_principal=admin_principal,
        target_user_id=user_id,
        payload=payload,
        ip_hash=hash_ip(client_ip),
        user_agent=request.headers.get("user-agent"),
    )

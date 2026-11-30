"""Policy Linking REST API Routes (/api/v1/customer/policy-links/*)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import hash_ip
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_verified_email
from app.modules.policy_links.schemas import (
    PolicyLinkCreateRequest,
    PolicyLinkListResponse,
    PolicyLinkResponse,
    PolicyLinkVerificationChallengeRequest,
)
from app.modules.policy_links.service import PolicyLinkService

router = APIRouter(prefix="/customer/policy-links", tags=["Existing Policy Linking"])


@router.post("", response_model=PolicyLinkResponse, status_code=status.HTTP_201_CREATED)
async def create_policy_link_request(
    request: Request,
    payload: PolicyLinkCreateRequest,
    principal: CurrentPrincipal = Depends(require_verified_email),
    db: AsyncSession = Depends(get_db),
) -> PolicyLinkResponse:
    rate_limiter.check_and_consume(f"policy_link:{principal.user_id}", limit=10, window_seconds=600)
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyLinkService(db).create_link_request(
        principal, payload, ip_hash=hash_ip(client_ip)
    )


@router.get("", response_model=PolicyLinkListResponse)
async def list_policy_link_requests(
    principal: CurrentPrincipal = Depends(require_verified_email),
    db: AsyncSession = Depends(get_db),
) -> PolicyLinkListResponse:
    return await PolicyLinkService(db).list_link_requests(principal)


@router.get("/{request_id}", response_model=PolicyLinkResponse)
async def get_policy_link_request(
    request_id: UUID,
    principal: CurrentPrincipal = Depends(require_verified_email),
    db: AsyncSession = Depends(get_db),
) -> PolicyLinkResponse:
    return await PolicyLinkService(db).get_link_request(principal, request_id)


@router.post("/{request_id}/verification", response_model=PolicyLinkResponse)
async def verify_policy_link_challenge(
    request_id: UUID,
    request: Request,
    payload: PolicyLinkVerificationChallengeRequest,
    principal: CurrentPrincipal = Depends(require_verified_email),
    db: AsyncSession = Depends(get_db),
) -> PolicyLinkResponse:
    rate_limiter.check_and_consume(
        f"policy_link_verify:{principal.user_id}", limit=10, window_seconds=600
    )
    client_ip = request.client.host if request.client else "unknown"
    return await PolicyLinkService(db).submit_verification_challenge(
        principal, request_id, payload, ip_hash=hash_ip(client_ip)
    )

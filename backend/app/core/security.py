"""Supabase JWT verification (JWKS RS256/ES256), role enforcement, and auth dependencies."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import apply_postgres_rls_context, get_db
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)

ALLOWED_JWT_ALGORITHMS = ["RS256", "ES256"]
STAFF_ROLES = {
    "claims_officer",
    "underwriter",
    "document_verifier",
    "fraud_investigator",
    "customer_support",
    "finance_manager",
    "operations_supervisor",
    "admin",
    "super_admin",
}
VALID_ROLES = {"customer"} | STAFF_ROLES

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedClaims:
    user_id: UUID
    email: str | None
    email_verified: bool
    phone: str | None
    aal: str
    amr_methods: tuple[str, ...]
    iat: datetime | None
    session_id: str | None
    raw_claims: dict[str, Any]


@dataclass(frozen=True)
class CurrentPrincipal:
    user_id: UUID
    role: str
    account_status: str
    email: str | None
    email_verified: bool
    phone_e164: str | None
    phone_verified: bool
    aal: str
    mfa_enrolled: bool
    onboarding_completed: bool
    claims: AuthenticatedClaims


@lru_cache(maxsize=4)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True, lifespan=300)


def _extract_email_verified(payload: dict[str, Any]) -> bool:
    # NEVER trust user-mutable user_metadata for verification status!
    if isinstance(payload.get("email_verified"), bool):
        return bool(payload["email_verified"])
    app_meta = payload.get("app_metadata")
    if isinstance(app_meta, dict) and isinstance(app_meta.get("email_verified"), bool):
        return bool(app_meta["email_verified"])
    return False


def _extract_amr(payload: dict[str, Any]) -> tuple[str, ...]:
    amr = payload.get("amr")
    if not isinstance(amr, list):
        return ()
    methods: list[str] = []
    for item in amr:
        if isinstance(item, dict) and isinstance(item.get("method"), str):
            methods.append(item["method"])
        elif isinstance(item, str):
            methods.append(item)
    return tuple(methods)


def decode_and_verify_supabase_jwt(token: str) -> AuthenticatedClaims:
    """Verify Supabase JWT locally via JWKS (RS256/ES256) or test public key."""
    settings = get_settings()

    try:
        unverified_header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise AppError(
            code="INVALID_TOKEN",
            message="Invalid authentication token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    alg = unverified_header.get("alg")
    if alg not in ALLOWED_JWT_ALGORITHMS:
        raise AppError(
            code="INVALID_TOKEN_ALGORITHM",
            message="Unsupported token signing algorithm.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        if settings.test_jwt_public_key_pem and settings.app_env in {"local", "test"}:
            verification_key: Any = settings.test_jwt_public_key_pem
        else:
            jwk_client = _get_jwks_client(settings.effective_jwks_url)
            verification_key = jwk_client.get_signing_key_from_jwt(token).key

        payload: dict[str, Any] = jwt.decode(
            token,
            verification_key,
            algorithms=ALLOWED_JWT_ALGORITHMS,
            audience=settings.supabase_jwt_audience,
            issuer=settings.effective_jwt_issuer,
            leeway=timedelta(seconds=30),
            options={
                "require": ["sub", "exp", "aud", "iss"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_aud": True,
                "verify_iss": True,
            },
        )
    except jwt.ExpiredSignatureError as exc:
        logger.warning("jwt_verification_failed", code="TOKEN_EXPIRED", error_type=type(exc).__name__)
        raise AppError(
            code="TOKEN_EXPIRED",
            message="Your session has expired. Please sign in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc
    except jwt.PyJWKClientError as exc:
        logger.warning("jwt_jwks_unavailable", code="AUTH_PROVIDER_UNAVAILABLE", error_type=type(exc).__name__)
        raise AppError(
            code="AUTH_PROVIDER_UNAVAILABLE",
            message="Unable to verify authentication signing key.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc
    except jwt.InvalidTokenError as exc:
        logger.warning("jwt_verification_failed", code="INVALID_TOKEN", error_type=type(exc).__name__)
        raise AppError(
            code="INVALID_TOKEN",
            message="Could not validate authentication credentials.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    sub = payload.get("sub")
    try:
        user_id = UUID(str(sub))
    except (ValueError, TypeError) as exc:
        raise AppError(
            code="INVALID_TOKEN_SUBJECT",
            message="Token subject is invalid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    iat_raw = payload.get("iat")
    iat_dt: datetime | None = None
    if isinstance(iat_raw, (int, float)):
        iat_dt = datetime.fromtimestamp(iat_raw, tz=UTC)

    email = payload.get("email")
    normalized_email = str(email).strip().lower() if isinstance(email, str) and email.strip() else None

    phone = payload.get("phone")
    normalized_phone = str(phone).strip() if isinstance(phone, str) and phone.strip() else None

    aal = str(payload.get("aal") or "aal1")
    session_id = str(payload["session_id"]) if payload.get("session_id") else None

    return AuthenticatedClaims(
        user_id=user_id,
        email=normalized_email,
        email_verified=_extract_email_verified(payload),
        phone=normalized_phone,
        aal=aal,
        amr_methods=_extract_amr(payload),
        iat=iat_dt,
        session_id=session_id,
        raw_claims=payload,
    )


def verify_jwt_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedClaims:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AppError(
            code="NOT_AUTHENTICATED",
            message="Authentication credentials were not provided.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return decode_and_verify_supabase_jwt(credentials.credentials)


async def get_current_principal(
    request: Request,
    claims: AuthenticatedClaims = Depends(verify_jwt_claims),
    db: AsyncSession = Depends(get_db),
) -> CurrentPrincipal:
    """Resolve authoritative profile + DB role + revocation status for the verified JWT."""
    from app.modules.identity.models import CustomerProfile, UserRole

    profile_res = await db.execute(
        select(CustomerProfile).where(CustomerProfile.id == claims.user_id)
    )
    profile = profile_res.scalar_one_or_none()
    if profile is None:
        raise AppError(
            code="PROFILE_NOT_PROVISIONED",
            message="Customer session has not been synchronized yet.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if profile.account_status != "active":
        raise AppError(
            code="ACCOUNT_INACTIVE",
            message="This account is currently inactive. Contact support for assistance.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if profile.sessions_revoked_after is not None:
        revoked_after = profile.sessions_revoked_after.replace(microsecond=0)
        if revoked_after.tzinfo is None:
            revoked_after = revoked_after.replace(tzinfo=UTC)
        if claims.iat is None or claims.iat <= revoked_after:
            raise AppError(
                code="SESSION_REVOKED",
                message="Your session has been revoked. Please sign in again.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

    role_res = await db.execute(
        select(UserRole).where(UserRole.user_id == claims.user_id)
    )
    user_role = role_res.scalar_one_or_none()
    if user_role is None or user_role.role not in VALID_ROLES:
        raise AppError(
            code="ROLE_NOT_ASSIGNED",
            message="Account permissions are not initialized.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    await apply_postgres_rls_context(db, claims.user_id, user_role.role)
    request.state.user_id = str(claims.user_id)

    return CurrentPrincipal(
        user_id=claims.user_id,
        role=user_role.role,
        account_status=profile.account_status,
        email=claims.email,
        email_verified=claims.email_verified,
        phone_e164=profile.phone_e164 or claims.phone,
        phone_verified=bool(profile.phone_verified_at is not None or claims.phone),
        aal=claims.aal,
        mfa_enrolled=profile.mfa_enrolled,
        onboarding_completed=profile.onboarding_completed_at is not None,
        claims=claims,
    )


def require_roles(
    *allowed_roles: str,
    enforce_mfa_if_enrolled: bool = True,
) -> Callable[[CurrentPrincipal], Awaitable[CurrentPrincipal]]:
    """Dependency factory enforcing authoritative database role membership and enrolled MFA."""

    async def _checker(
        principal: CurrentPrincipal = Depends(get_current_principal),
    ) -> CurrentPrincipal:
        if principal.role not in allowed_roles:
            raise AppError(
                code="FORBIDDEN_ROLE",
                message="You do not have permission to perform this action.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if enforce_mfa_if_enrolled and principal.mfa_enrolled and principal.aal != "aal2":
            raise AppError(
                code="MFA_REQUIRED",
                message="Multi-factor authentication verification (AAL2) is required.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return principal

    return _checker


def require_verified_email(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
) -> CurrentPrincipal:
    if not principal.email_verified:
        raise AppError(
            code="EMAIL_NOT_VERIFIED",
            message="Please verify your email address before continuing.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return principal


def require_completed_onboarding(
    principal: CurrentPrincipal = Depends(require_verified_email),
) -> CurrentPrincipal:
    if not principal.onboarding_completed:
        raise AppError(
            code="ONBOARDING_INCOMPLETE",
            message="Please complete customer onboarding before accessing this feature.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return principal


def require_aal2(
    principal: CurrentPrincipal = Depends(require_roles(*VALID_ROLES)),
) -> CurrentPrincipal:
    """Enforce MFA (AAL2) when performing high-sensitivity actions."""
    if principal.aal != "aal2":
        raise AppError(
            code="MFA_REQUIRED",
            message="Multi-factor authentication verification is required for this operation.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return principal

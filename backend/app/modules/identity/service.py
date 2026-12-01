"""Identity & Role Management Service."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import VALID_ROLES, AuthenticatedClaims, CurrentPrincipal
from app.modules.identity.models import CustomerProfile, UserRole
from app.modules.identity.repository import IdentityRepository
from app.modules.identity.schemas import (
    AdminRoleAssignRequest,
    AdminRoleAssignResponse,
    AuthContextResponse,
    AuthEventCreateRequest,
    AuthStatusResponse,
    LogoutAllResponse,
    SessionSyncRequest,
)

logger = get_logger(__name__)


class IdentityService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = IdentityRepository(db)

    async def sync_session(
        self,
        claims: AuthenticatedClaims,
        payload: SessionSyncRequest | None = None,
        ip_hash: str | None = None,
        user_agent: str | None = None,
    ) -> AuthContextResponse:
        # Handle GitHub/OAuth missing email (EC-AUTH-13) without creating partial broken rows
        if not claims.email:
            await self.repo.add_audit_event(
                user_id=None,
                event_type="auth.session_sync_blocked_missing_email",
                outcome="blocked",
                provider=payload.provider if payload else None,
                ip_hash=ip_hash,
                user_agent=user_agent,
            )
            await self.db.commit()
            raise AppError(
                code="EMAIL_REQUIRED_FOR_ONBOARDING",
                message=(
                    "Your sign-in provider did not share an email address. "
                    "Please verify a primary email address to continue."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        # Block OAuth provisioning/login if provider did not verify email (prevents pre-hijacking)
        oauth_providers = {"google", "github", "azure", "microsoft"}
        if payload and payload.provider and payload.provider.lower() in oauth_providers:
            if not claims.email_verified:
                await self.repo.add_audit_event(
                    user_id=None,
                    event_type="auth.oauth_unverified_email_blocked",
                    outcome="blocked",
                    provider=payload.provider,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                )
                await self.db.commit()
                raise AppError(
                    code="UNVERIFIED_OAUTH_EMAIL",
                    message=(
                        "Your OAuth provider has not verified your email address. "
                        "Verify your email with the provider or sign in with email and password."
                    ),
                    status_code=status.HTTP_403_FORBIDDEN,
                )

        logger.info(
            "auth.session_sync_started",
            user_id=str(claims.user_id),
            provider=payload.provider if payload else None,
        )
        profile = await self.repo.get_profile(claims.user_id)
        role_row = await self.repo.get_role(claims.user_id)
        created_new_profile = profile is None

        if profile is None:
            phone_candidate = payload.phone_e164 if payload else None
            if phone_candidate:
                existing_phone = await self.repo.get_profile_by_phone(phone_candidate)
                if existing_phone is not None:
                    # Do not expose existing user; ignore pre-fill or raise conflict
                    raise AppError(
                        code="PHONE_IN_USE",
                        message="This mobile number is already associated with another account.",
                        status_code=status.HTTP_409_CONFLICT,
                    )
            display_name = payload.display_name if payload else None
            if not display_name:
                meta = claims.raw_claims.get("user_metadata")
                if isinstance(meta, dict):
                    raw_name = meta.get("full_name") or meta.get("name")
                    if isinstance(raw_name, str) and raw_name.strip():
                        display_name = raw_name.strip()[:150]

            lang = payload.preferred_language if payload and payload.preferred_language else "en"
            phone_verified_at = datetime.now(UTC) if claims.phone else None

            try:
                profile, role_row = await self.repo.create_profile_and_default_role(
                    user_id=claims.user_id,
                    display_name=display_name,
                    preferred_language=lang,
                    phone_e164=claims.phone or phone_candidate,
                    phone_verified_at=phone_verified_at,
                )
                if payload and payload.accepted_terms_version:
                    await self.repo.add_consent(
                        user_id=claims.user_id,
                        consent_type="terms_of_service",
                        consent_version=payload.accepted_terms_version,
                        granted=True,
                        collection_context="registration",
                        ip_hash=ip_hash,
                    )
                if payload and payload.accepted_privacy_version:
                    await self.repo.add_consent(
                        user_id=claims.user_id,
                        consent_type="privacy_policy",
                        consent_version=payload.accepted_privacy_version,
                        granted=True,
                        collection_context="registration",
                        ip_hash=ip_hash,
                    )
            except IntegrityError:
                await self.db.rollback()
                profile = await self.repo.get_profile(claims.user_id)
                role_row = await self.repo.get_role(claims.user_id)
                if profile is None or role_row is None:
                    raise AppError(
                        code="PROFILE_PROVISION_CONFLICT",
                        message="Unable to initialize customer profile. Please retry.",
                        status_code=status.HTTP_409_CONFLICT,
                    ) from None
        else:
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
            if claims.aal == "aal2" and not profile.mfa_enrolled:
                profile.mfa_enrolled = True
            if not profile.display_name:
                meta = claims.raw_claims.get("user_metadata")
                if isinstance(meta, dict):
                    raw_name = meta.get("full_name") or meta.get("name")
                    if isinstance(raw_name, str) and raw_name.strip():
                        profile.display_name = raw_name.strip()[:150]
            if claims.phone and profile.phone_e164 != claims.phone:
                conflict = await self.repo.get_profile_by_phone(claims.phone)
                if conflict is not None and conflict.id != profile.id:
                    await self.repo.add_audit_event(
                        user_id=claims.user_id,
                        event_type="auth.phone_conflict_blocked",
                        outcome="blocked",
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                    )
                    await self.db.commit()
                    raise AppError(
                        code="PHONE_IN_USE",
                        message="This mobile number is already associated with another account.",
                        status_code=status.HTTP_409_CONFLICT,
                    )
                profile.phone_e164 = claims.phone
                profile.phone_verified_at = datetime.now(UTC)

        if role_row is None:
            role_row = UserRole(user_id=claims.user_id, role="customer", assigned_by=None)
            self.db.add(role_row)
            await self.db.flush()

        await self.repo.add_audit_event(
            user_id=claims.user_id,
            event_type="auth.session_synced",
            outcome="success",
            provider=payload.provider if payload else None,
            ip_hash=ip_hash,
            user_agent=user_agent,
            safe_metadata={"aal": claims.aal},
        )
        try:
            await self.db.commit()
            await self.db.refresh(profile)
        except SQLAlchemyError as exc:
            await self.db.rollback()
            logger.error(
                "auth.session_sync_db_error",
                user_id=str(claims.user_id),
                error_type=type(exc).__name__,
            )
            raise AppError(
                code="PROFILE_SYNC_FAILED",
                message="Unable to synchronize customer profile right now. Please retry.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

        logger.info(
            "auth.session_sync_completed",
            user_id=str(claims.user_id),
            created_profile=created_new_profile,
            onboarding_completed=profile.onboarding_completed_at is not None,
        )
        return self._build_auth_context(profile, role_row, claims)

    async def get_context(self, principal: CurrentPrincipal) -> AuthContextResponse:
        profile = await self.repo.get_profile(principal.user_id)
        role_row = await self.repo.get_role(principal.user_id)
        if profile is None or role_row is None:
            raise AppError(
                code="PROFILE_NOT_FOUND",
                message="Customer profile has not been synchronized yet.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return self._build_auth_context(profile, role_row, principal.claims)

    async def get_status(self, principal: CurrentPrincipal) -> AuthStatusResponse:
        return AuthStatusResponse(
            authenticated=True,
            user_id=principal.user_id,
            role=principal.role,
            email_verified=principal.email_verified,
            phone_verified=principal.phone_verified,
            aal=principal.aal,
            account_status=principal.account_status,
            onboarding_completed=principal.onboarding_completed,
        )

    async def record_client_auth_event(
        self,
        principal: CurrentPrincipal,
        payload: AuthEventCreateRequest,
        ip_hash: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)

        # Enforce JWT claim truth before trusting security milestone events
        if payload.event_type == "mfa_challenge_passed" and principal.aal != "aal2":
            raise AppError("MFA_REQUIRED", "AAL2 verification required.", status.HTTP_403_FORBIDDEN)
        if payload.event_type == "email_verified" and not principal.email_verified:
            raise AppError("EMAIL_NOT_VERIFIED", "Email is not verified in token.", status.HTTP_403_FORBIDDEN)
        if payload.event_type == "phone_verified":
            if not principal.claims.phone:
                raise AppError("PHONE_NOT_VERIFIED", "Phone is not verified in token.", status.HTTP_403_FORBIDDEN)
            profile.phone_e164 = principal.claims.phone
            profile.phone_verified_at = datetime.now(UTC)
        if payload.event_type == "mfa_enrolled":
            if principal.aal != "aal2":
                raise AppError("MFA_REQUIRED", "Verify TOTP enrollment (AAL2) first.", status.HTTP_403_FORBIDDEN)
            profile.mfa_enrolled = True
        if payload.event_type == "mfa_unenrolled":
            if principal.aal != "aal2":
                raise AppError("MFA_REQUIRED", "AAL2 reauthentication required to unenroll MFA.", status.HTTP_403_FORBIDDEN)
            profile.mfa_enrolled = False

        await self.repo.add_audit_event(
            user_id=principal.user_id,
            event_type=f"auth.{payload.event_type}",
            outcome=payload.outcome,
            provider=payload.provider,
            ip_hash=ip_hash,
            user_agent=user_agent,
            safe_metadata=payload.safe_metadata,
        )
        await self.db.commit()

    async def logout_all_sessions(
        self,
        principal: CurrentPrincipal,
        ip_hash: str | None = None,
        user_agent: str | None = None,
    ) -> LogoutAllResponse:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)
        now = datetime.now(UTC).replace(microsecond=0)
        profile.sessions_revoked_after = now
        await self.repo.add_audit_event(
            user_id=principal.user_id,
            event_type="auth.logout_all",
            outcome="success",
            ip_hash=ip_hash,
            user_agent=user_agent,
        )
        await self.db.commit()
        return LogoutAllResponse(
            revoked_at=now,
            message="All active sessions have been revoked.",
        )

    async def assign_role_as_admin(
        self,
        admin_principal: CurrentPrincipal,
        target_user_id: UUID,
        payload: AdminRoleAssignRequest,
        ip_hash: str | None = None,
        user_agent: str | None = None,
    ) -> AdminRoleAssignResponse:
        if payload.role not in VALID_ROLES:
            raise AppError("INVALID_ROLE", "Unsupported role.", status.HTTP_422_UNPROCESSABLE_ENTITY)

        profile = await self.repo.get_profile(target_user_id)
        if profile is None:
            raise AppError("USER_NOT_FOUND", "Target user profile not found.", status.HTTP_404_NOT_FOUND)

        role_row = await self.repo.get_role(target_user_id)
        now = datetime.now(UTC)
        old_role = role_row.role if role_row else "none"
        if role_row is None:
            role_row = UserRole(
                user_id=target_user_id,
                role=payload.role,
                assigned_by=admin_principal.user_id,
                assigned_at=now,
            )
            self.db.add(role_row)
        else:
            role_row.role = payload.role
            role_row.assigned_by = admin_principal.user_id
            role_row.assigned_at = now

        await self.repo.add_audit_event(
            user_id=target_user_id,
            event_type="internal.role_assigned",
            outcome="success",
            ip_hash=ip_hash,
            user_agent=user_agent,
            safe_metadata={
                "old_role": old_role,
                "new_role": payload.role,
                "assigned_by": str(admin_principal.user_id),
                "reason": payload.reason,
            },
        )
        await self.db.commit()
        return AdminRoleAssignResponse(
            user_id=target_user_id,
            role=role_row.role,
            assigned_by=admin_principal.user_id,
            assigned_at=now,
        )

    @staticmethod
    def _build_auth_context(
        profile: CustomerProfile, role_row: UserRole, claims: AuthenticatedClaims
    ) -> AuthContextResponse:
        return AuthContextResponse(
            user_id=profile.id,
            email=claims.email,
            email_verified=claims.email_verified,
            phone_e164=profile.phone_e164 or claims.phone,
            phone_verified=bool(profile.phone_verified_at is not None or claims.phone),
            role=role_row.role,
            account_status=profile.account_status,
            aal=claims.aal,
            onboarding_step=profile.onboarding_step,
            onboarding_completed=profile.onboarding_completed_at is not None,
            onboarding_completed_at=profile.onboarding_completed_at,
            preferred_language=profile.preferred_language,
            display_name=profile.display_name,
        )

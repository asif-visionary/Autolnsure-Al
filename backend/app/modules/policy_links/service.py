"""Policy Link Request Service with ownership verification, anti-enumeration, and audit logging."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import CustomerActivityEvent
from app.modules.identity.models import CustomerProfile, PolicyLinkRequest
from app.modules.identity.repository import IdentityRepository
from app.modules.policy_links.crypto import (
    compute_policy_ref_hmac,
    encrypt_policy_reference,
    mask_policy_number,
)
from app.modules.policy_links.provider import (
    PolicyVerificationProvider,
    get_policy_verification_provider,
)
from app.modules.policy_links.schemas import (
    PolicyLinkCreateRequest,
    PolicyLinkListResponse,
    PolicyLinkResponse,
    PolicyLinkVerificationChallengeRequest,
)

MAX_POLICY_LINK_ATTEMPTS = 5


class PolicyLinkService:
    def __init__(
        self,
        db: AsyncSession,
        provider_client: PolicyVerificationProvider | None = None,
    ) -> None:
        self.db = db
        self.identity_repo = IdentityRepository(db)
        self.provider_client = provider_client or get_policy_verification_provider()

    async def create_link_request(
        self,
        principal: CurrentPrincipal,
        payload: PolicyLinkCreateRequest,
        ip_hash: str | None = None,
    ) -> PolicyLinkResponse:
        ref_hash = compute_policy_ref_hmac(payload.provider, payload.policy_number)

        # Check whether another customer already holds a verified link for this policy
        existing_verified_res = await self.db.execute(
            select(PolicyLinkRequest).where(
                PolicyLinkRequest.secure_policy_reference_hash == ref_hash,
                PolicyLinkRequest.verification_status == "verified",
            )
        )
        existing_verified = existing_verified_res.scalar_one_or_none()
        if existing_verified is not None:
            if existing_verified.user_id == principal.user_id:
                raise AppError(
                    code="POLICY_ALREADY_LINKED",
                    message="This policy is already linked to your account.",
                    status_code=status.HTTP_409_CONFLICT,
                )
            await self.identity_repo.add_audit_event(
                user_id=principal.user_id,
                event_type="policy_link.conflict_blocked",
                outcome="blocked",
                provider=payload.provider,
                ip_hash=ip_hash,
                safe_metadata={"reason": "already_linked_to_another_account"},
            )
            await self.db.commit()
            # Generic conflict message prevents enumerating another customer's identity
            raise AppError(
                code="POLICY_LINK_UNABLE_TO_VERIFY",
                message=(
                    "This policy cannot be automatically linked. "
                    "Please contact customer support with your policy schedule for ownership verification."
                ),
                status_code=status.HTTP_409_CONFLICT,
            )

        # Check existing pending/rejected request for THIS user on same policy ref
        own_existing_res = await self.db.execute(
            select(PolicyLinkRequest).where(
                PolicyLinkRequest.user_id == principal.user_id,
                PolicyLinkRequest.secure_policy_reference_hash == ref_hash,
            )
        )
        own_existing = own_existing_res.scalar_one_or_none()
        if own_existing is not None and own_existing.attempt_count >= MAX_POLICY_LINK_ATTEMPTS:
            raise AppError(
                code="POLICY_LINK_ATTEMPTS_EXCEEDED",
                message="Maximum verification attempts reached for this policy. Contact support.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        profile = await self.identity_repo.get_profile(principal.user_id)
        dob = payload.holder_dob or (profile.date_of_birth if profile else None)

        result = await self.provider_client.request_verification(
            provider=payload.provider,
            policy_number=payload.policy_number,
            vehicle_registration_normalized=payload.vehicle_registration_number,
            customer_phone_e164=principal.phone_e164,
            customer_dob=dob,
        )

        now = datetime.now(UTC)
        summary: dict[str, object] = {
            "is_sandbox_fixture": result.is_sandbox_fixture,
            "policy_status": result.policy_status,
            "provider_message": result.message,
        }

        if own_existing is not None:
            own_existing.attempt_count += 1
            own_existing.vehicle_registration_normalized = payload.vehicle_registration_number
            own_existing.verification_status = result.status
            own_existing.failure_category = result.failure_category
            own_existing.verified_at = now if result.status == "verified" else None
            own_existing.provider_summary_json = summary
            link_row = own_existing
        else:
            link_row = PolicyLinkRequest(
                user_id=principal.user_id,
                provider=payload.provider.strip(),
                secure_policy_reference_hash=ref_hash,
                encrypted_policy_reference=encrypt_policy_reference(payload.policy_number),
                policy_number_masked=mask_policy_number(payload.policy_number),
                vehicle_registration_normalized=payload.vehicle_registration_number,
                verification_status=result.status,
                attempt_count=1,
                requested_at=now,
                expires_at=now + timedelta(days=7),
                verified_at=now if result.status == "verified" else None,
                failure_category=result.failure_category,
                provider_summary_json=summary,
            )
            self.db.add(link_row)

        if result.status == "verified":
            self.db.add(
                CustomerActivityEvent(
                    customer_id=principal.user_id,
                    event_type="policy_linked",
                    description=f"Verified policy link request for {payload.provider.strip()} ({link_row.policy_number_masked}).",
                    related_resource_type="policy_link",
                    related_resource_id=link_row.id,
                    occurred_at=now,
                )
            )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="policy_link.requested",
            outcome="success" if result.status == "verified" else "blocked",
            provider=payload.provider,
            ip_hash=ip_hash,
            safe_metadata={
                "verification_status": result.status,
                "failure_category": result.failure_category,
                "is_sandbox_fixture": result.is_sandbox_fixture,
            },
        )
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise AppError(
                code="POLICY_LINK_UNABLE_TO_VERIFY",
                message=(
                    "This policy cannot be automatically linked. "
                    "Please contact customer support with your policy schedule for ownership verification."
                ),
                status_code=status.HTTP_409_CONFLICT,
            ) from None
        await self.db.refresh(link_row)
        return self._to_response(link_row, result.message)

    async def list_link_requests(self, principal: CurrentPrincipal) -> PolicyLinkListResponse:
        res = await self.db.execute(
            select(PolicyLinkRequest)
            .where(PolicyLinkRequest.user_id == principal.user_id)
            .order_by(PolicyLinkRequest.requested_at.desc())
        )
        items = list(res.scalars().all())
        return PolicyLinkListResponse(
            items=[self._to_response(item) for item in items],
            total_items=len(items),
        )

    async def get_link_request(
        self, principal: CurrentPrincipal, request_id: UUID
    ) -> PolicyLinkResponse:
        res = await self.db.execute(
            select(PolicyLinkRequest).where(
                PolicyLinkRequest.id == request_id,
                PolicyLinkRequest.user_id == principal.user_id,
            )
        )
        row = res.scalar_one_or_none()
        if row is None:
            raise AppError("POLICY_LINK_NOT_FOUND", "Policy link request not found.", status.HTTP_404_NOT_FOUND)
        return self._to_response(row)

    async def submit_verification_challenge(
        self,
        principal: CurrentPrincipal,
        request_id: UUID,
        payload: PolicyLinkVerificationChallengeRequest,
        ip_hash: str | None = None,
    ) -> PolicyLinkResponse:
        res = await self.db.execute(
            select(PolicyLinkRequest).where(
                PolicyLinkRequest.id == request_id,
                PolicyLinkRequest.user_id == principal.user_id,
            )
        )
        row = res.scalar_one_or_none()
        if row is None:
            raise AppError("POLICY_LINK_NOT_FOUND", "Policy link request not found.", status.HTTP_404_NOT_FOUND)

        if row.verification_status == "verified":
            return self._to_response(row, "Policy is already verified.")

        now = datetime.now(UTC)
        if row.expires_at is not None:
            exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=UTC)
            if now > exp:
                raise AppError(
                    code="POLICY_LINK_EXPIRED",
                    message="This verification request has expired. Please submit a new link request.",
                    status_code=status.HTTP_410_GONE,
                )

        if row.attempt_count >= MAX_POLICY_LINK_ATTEMPTS:
            raise AppError(
                code="POLICY_LINK_ATTEMPTS_EXCEEDED",
                message="Maximum verification attempts reached. Please contact support.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        row.attempt_count += 1
        from app.modules.policy_links.crypto import _get_fernet

        plain_policy = _get_fernet().decrypt(row.encrypted_policy_reference.encode()).decode()
        profile: CustomerProfile | None = await self.identity_repo.get_profile(principal.user_id)

        result = await self.provider_client.confirm_ownership(
            provider=row.provider,
            policy_number=plain_policy,
            vehicle_registration_normalized=row.vehicle_registration_normalized,
            challenge_value=payload.verification_code,
            customer_phone_e164=principal.phone_e164,
            customer_dob=profile.date_of_birth if profile else None,
        )

        now = datetime.now(UTC)
        row.verification_status = result.status
        row.failure_category = result.failure_category
        if result.status == "verified":
            row.verified_at = now
        row.provider_summary_json = {
            "is_sandbox_fixture": result.is_sandbox_fixture,
            "policy_status": result.policy_status,
            "provider_message": result.message,
        }

        if result.status == "verified":
            self.db.add(
                CustomerActivityEvent(
                    customer_id=principal.user_id,
                    event_type="policy_linked",
                    description=f"Verified policy link request for {row.provider} ({row.policy_number_masked}).",
                    related_resource_type="policy_link",
                    related_resource_id=row.id,
                    occurred_at=now,
                )
            )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="policy_link.challenge_submitted",
            outcome="success" if result.status == "verified" else "failure",
            provider=row.provider,
            ip_hash=ip_hash,
            safe_metadata={"verification_status": result.status},
        )
        await self.db.commit()
        await self.db.refresh(row)
        return self._to_response(row, result.message)

    @staticmethod
    def _to_response(row: PolicyLinkRequest, message: str | None = None) -> PolicyLinkResponse:
        msg = message
        if msg is None and isinstance(row.provider_summary_json, dict):
            raw_msg = row.provider_summary_json.get("provider_message")
            if isinstance(raw_msg, str):
                msg = raw_msg
        return PolicyLinkResponse(
            id=row.id,
            provider=row.provider,
            policy_number_masked=row.policy_number_masked,
            vehicle_registration_normalized=row.vehicle_registration_normalized,
            verification_status=row.verification_status,
            attempt_count=row.attempt_count,
            requested_at=row.requested_at,
            expires_at=row.expires_at,
            verified_at=row.verified_at,
            failure_category=row.failure_category,
            provider_summary_json=row.provider_summary_json,
            message=msg,
        )

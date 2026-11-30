"""Customer Profile, Multi-Step Onboarding, and Consent Service."""

from datetime import UTC, datetime

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.customers.avatar_service import AvatarService
from app.modules.customers.schemas import (
    ConsentItemInput,
    ConsentRecordResponse,
    CustomerProfileResponse,
    CustomerProfileUpdateRequest,
    OnboardingCompleteRequest,
    OnboardingStatusResponse,
    OnboardingStepRequest,
    ProfileCompletionSummary,
    ProfileFieldRequirement,
    SecuritySettingsResponse,
)
from app.modules.dashboard.models import CustomerActivityEvent
from app.modules.dashboard.status_mappings import MANDATORY_PROFILE_FIELDS
from app.modules.identity.models import CustomerProfile
from app.modules.identity.repository import IdentityRepository


class CustomerService:
    def __init__(self, db: AsyncSession, api_origin: str = "") -> None:
        self.db = db
        self.repo = IdentityRepository(db)
        self.api_origin = api_origin

    async def get_profile(self, principal: CurrentPrincipal) -> CustomerProfileResponse:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)
        avatar_url, avatar_expires = await AvatarService(self.db, api_origin=self.api_origin).resolve_avatar_url(
            profile
        )
        return self._to_profile_response(profile, principal, avatar_url=avatar_url, avatar_expires_at=avatar_expires)

    async def update_profile(
        self,
        principal: CurrentPrincipal,
        payload: CustomerProfileUpdateRequest,
        ip_hash: str | None = None,
    ) -> CustomerProfileResponse:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)

        updates = payload.model_dump(exclude_unset=True)
        expected_updated_at = updates.pop("expected_updated_at", None)
        if expected_updated_at is not None and profile.updated_at is not None:
            exp_utc = (
                expected_updated_at.replace(tzinfo=UTC)
                if expected_updated_at.tzinfo is None
                else expected_updated_at.astimezone(UTC)
            ).replace(microsecond=0)
            cur_utc = (
                profile.updated_at.replace(tzinfo=UTC)
                if profile.updated_at.tzinfo is None
                else profile.updated_at.astimezone(UTC)
            ).replace(microsecond=0)
            if exp_utc != cur_utc:
                raise AppError(
                    code="PROFILE_CONFLICT",
                    message="Profile was modified in another session. Reload the latest details and try again.",
                    status_code=status.HTTP_409_CONFLICT,
                )

        # Enforce Indian 6-digit PIN rule against target country_code
        effective_country = (updates.get("country_code") or profile.country_code or "IN").upper()
        if "postal_code" in updates:
            pin = updates["postal_code"]
            if pin is not None:
                if effective_country == "IN" and (not pin.isdigit() or len(pin) != 6):
                    raise AppError(
                        "INVALID_POSTAL_CODE",
                        "Indian PIN code must be exactly 6 digits.",
                        status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                if effective_country != "IN" and len(pin) < 4:
                    raise AppError(
                        "INVALID_POSTAL_CODE",
                        "Postal code must be at least 4 characters.",
                        status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )

        # Reject empty required values when explicitly passed
        for req_field in ("first_name", "last_name", "address_line_1", "city", "state", "postal_code"):
            if req_field in updates and updates[req_field] is None:
                raise AppError(
                    "INVALID_PROFILE_FIELD",
                    f"{req_field.replace('_', ' ').capitalize()} cannot be cleared to empty.",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        for field_name, value in updates.items():
            setattr(profile, field_name, value)

        if (profile.first_name or profile.last_name) and not updates.get("display_name"):
            full = " ".join(p for p in [profile.first_name, profile.last_name] if p).strip()
            if full:
                profile.display_name = full[:150]

        now = datetime.now(UTC)
        if updates:
            self.db.add(
                CustomerActivityEvent(
                    customer_id=principal.user_id,
                    event_type="profile_updated",
                    description="Updated personal profile information.",
                    related_resource_type="profile",
                    related_resource_id=principal.user_id,
                    occurred_at=now,
                )
            )

        await self.repo.add_audit_event(
            user_id=principal.user_id,
            event_type="customer.profile_updated",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"fields": sorted(updates.keys())},
        )
        await self.db.commit()
        await self.db.refresh(profile)
        avatar_url, avatar_expires = await AvatarService(self.db, api_origin=self.api_origin).resolve_avatar_url(
            profile
        )
        return self._to_profile_response(profile, principal, avatar_url=avatar_url, avatar_expires_at=avatar_expires)

    async def get_onboarding_status(self, principal: CurrentPrincipal) -> OnboardingStatusResponse:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)
        missing = self._compute_missing_required(profile, principal)
        avatar_url, avatar_expires = await AvatarService(self.db, api_origin=self.api_origin).resolve_avatar_url(
            profile
        )
        return OnboardingStatusResponse(
            onboarding_step=profile.onboarding_step,
            onboarding_completed=profile.onboarding_completed_at is not None,
            onboarding_completed_at=profile.onboarding_completed_at,
            email_verified=principal.email_verified,
            phone_verified=principal.phone_verified,
            missing_required_fields=missing,
            profile=self._to_profile_response(
                profile, principal, avatar_url=avatar_url, avatar_expires_at=avatar_expires
            ),
        )

    async def save_onboarding_step(
        self,
        principal: CurrentPrincipal,
        payload: OnboardingStepRequest,
        ip_hash: str | None = None,
    ) -> OnboardingStatusResponse:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)

        if payload.step == 1:
            if not (payload.first_name and payload.last_name):
                raise AppError(
                    "ONBOARDING_STEP_INVALID",
                    "First name and last name are required for Step 1.",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            profile.first_name = payload.first_name.strip()
            profile.last_name = payload.last_name.strip()
            profile.display_name = (
                payload.display_name.strip()
                if payload.display_name
                else f"{profile.first_name} {profile.last_name}".strip()
            )
            if payload.date_of_birth is not None:
                profile.date_of_birth = payload.date_of_birth
            if payload.preferred_language is not None:
                profile.preferred_language = payload.preferred_language
            profile.onboarding_step = max(profile.onboarding_step, 2)

        elif payload.step == 2:
            if not principal.email_verified:
                raise AppError(
                    "EMAIL_NOT_VERIFIED",
                    "Please verify your email address before advancing.",
                    status.HTTP_403_FORBIDDEN,
                )
            if not principal.phone_verified:
                raise AppError(
                    "PHONE_NOT_VERIFIED",
                    "Please verify your mobile number via OTP before advancing.",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            if principal.claims.phone:
                profile.phone_e164 = principal.claims.phone
                if profile.phone_verified_at is None:
                    profile.phone_verified_at = datetime.now(UTC)
            profile.onboarding_step = max(profile.onboarding_step, 3)

        elif payload.step == 3:
            if not (payload.address_line_1 and payload.city and payload.state and payload.postal_code):
                raise AppError(
                    "ONBOARDING_STEP_INVALID",
                    "Address line 1, city, state, and postal code are required for Step 3.",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            country = (payload.country_code or profile.country_code or "IN").upper()
            if country == "IN" and (not payload.postal_code.isdigit() or len(payload.postal_code) != 6):
                raise AppError(
                    "INVALID_POSTAL_CODE",
                    "Indian PIN code must be 6 digits.",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            profile.address_line_1 = payload.address_line_1.strip()
            profile.address_line_2 = payload.address_line_2.strip() if payload.address_line_2 else None
            profile.city = payload.city.strip()
            profile.state = payload.state.strip()
            profile.postal_code = payload.postal_code.strip()
            profile.country_code = country
            profile.onboarding_step = max(profile.onboarding_step, 4)

        elif payload.step == 4:
            profile.onboarding_step = max(profile.onboarding_step, 5)

        await self.repo.add_audit_event(
            user_id=principal.user_id,
            event_type="customer.onboarding_step_saved",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"step": payload.step},
        )
        await self.db.commit()
        await self.db.refresh(profile)
        return await self.get_onboarding_status(principal)

    async def complete_onboarding(
        self,
        principal: CurrentPrincipal,
        payload: OnboardingCompleteRequest,
        ip_hash: str | None = None,
    ) -> OnboardingStatusResponse:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)

        if profile.onboarding_completed_at is not None:
            return await self.get_onboarding_status(principal)

        missing = self._compute_missing_required(profile, principal)
        if missing:
            raise AppError(
                code="ONBOARDING_INCOMPLETE",
                message="Mandatory onboarding steps must be completed first.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                details=[{"field": m, "issue": "Required before completing onboarding"} for m in missing],
            )

        consent_map = {c.consent_type: c for c in payload.consents}
        for required_type in ("terms_of_service", "privacy_policy"):
            item = consent_map.get(required_type)
            if item is None or not item.granted:
                raise AppError(
                    code="MANDATORY_CONSENT_REQUIRED",
                    message="Terms of Service and Privacy Policy acceptance are required.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        for item in payload.consents:
            await self.repo.add_consent(
                user_id=principal.user_id,
                consent_type=item.consent_type,
                consent_version=item.consent_version,
                granted=item.granted,
                collection_context="onboarding",
                ip_hash=ip_hash,
            )

        now = datetime.now(UTC)
        profile.onboarding_step = 5
        profile.onboarding_completed_at = now
        self.db.add(
            CustomerActivityEvent(
                customer_id=principal.user_id,
                event_type="onboarding_completed",
                description="Completed customer account onboarding and consent setup.",
                related_resource_type="profile",
                related_resource_id=principal.user_id,
                dedup_key="onboarding_completed",
                occurred_at=now,
            )
        )
        await self.repo.add_audit_event(
            user_id=principal.user_id,
            event_type="customer.onboarding_completed",
            outcome="success",
            ip_hash=ip_hash,
        )
        await self.db.commit()
        await self.db.refresh(profile)
        return await self.get_onboarding_status(principal)

    async def record_consent(
        self,
        principal: CurrentPrincipal,
        item: ConsentItemInput,
        ip_hash: str | None = None,
    ) -> ConsentRecordResponse:
        record = await self.repo.add_consent(
            user_id=principal.user_id,
            consent_type=item.consent_type,
            consent_version=item.consent_version,
            granted=item.granted,
            collection_context="security_settings",
            ip_hash=ip_hash,
        )
        await self.db.commit()
        return ConsentRecordResponse(
            id=record.id,
            consent_type=record.consent_type,
            consent_version=record.consent_version,
            granted=record.granted,
            granted_at=record.granted_at,
            revoked_at=record.revoked_at,
            collection_context=record.collection_context,
        )

    async def get_security_settings(self, principal: CurrentPrincipal) -> SecuritySettingsResponse:
        profile = await self.repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)
        consents = await self.repo.list_consents(principal.user_id)
        return SecuritySettingsResponse(
            user_id=principal.user_id,
            email=principal.email,
            email_verified=principal.email_verified,
            phone_e164=profile.phone_e164 or principal.phone_e164,
            phone_verified=principal.phone_verified,
            aal=principal.aal,
            mfa_recommended=True,
            role=principal.role,
            account_status=profile.account_status,
            onboarding_completed=profile.onboarding_completed_at is not None,
            sessions_revoked_after=profile.sessions_revoked_after,
            consents=[
                ConsentRecordResponse(
                    id=c.id,
                    consent_type=c.consent_type,
                    consent_version=c.consent_version,
                    granted=c.granted,
                    granted_at=c.granted_at,
                    revoked_at=c.revoked_at,
                    collection_context=c.collection_context,
                )
                for c in consents
            ],
        )

    @staticmethod
    def compute_profile_completion(
        profile: CustomerProfile, principal: CurrentPrincipal
    ) -> ProfileCompletionSummary:
        status_map = {
            "first_name": bool(profile.first_name),
            "last_name": bool(profile.last_name),
            "email_verified": bool(principal.email_verified),
            "phone_verified": bool(principal.phone_verified),
            "address_line_1": bool(profile.address_line_1),
            "city": bool(profile.city),
            "state": bool(profile.state),
            "postal_code": bool(profile.postal_code),
        }
        items = [
            ProfileFieldRequirement(
                field=key,
                label=label,
                completed=status_map[key],
                reason=reason,
            )
            for key, label, reason in MANDATORY_PROFILE_FIELDS
        ]
        completed_count = sum(1 for item in items if item.completed)
        total = len(items)
        pct = round((completed_count / total) * 100) if total else 100
        return ProfileCompletionSummary(
            percentage=pct,
            completed_count=completed_count,
            total_required_count=total,
            is_complete=completed_count == total,
            missing_fields=[i for i in items if not i.completed],
        )

    @staticmethod
    def _compute_missing_required(profile: CustomerProfile, principal: CurrentPrincipal) -> list[str]:
        summary = CustomerService.compute_profile_completion(profile, principal)
        return [item.field for item in summary.missing_fields]

    @staticmethod
    def _to_profile_response(
        profile: CustomerProfile,
        principal: CurrentPrincipal,
        *,
        avatar_url: str | None = None,
        avatar_expires_at: datetime | None = None,
    ) -> CustomerProfileResponse:
        return CustomerProfileResponse(
            id=profile.id,
            email=principal.email,
            email_verified=principal.email_verified,
            first_name=profile.first_name,
            last_name=profile.last_name,
            display_name=profile.display_name,
            date_of_birth=profile.date_of_birth,
            phone_e164=profile.phone_e164 or principal.phone_e164,
            phone_verified=principal.phone_verified,
            phone_verified_at=profile.phone_verified_at,
            address_line_1=profile.address_line_1,
            address_line_2=profile.address_line_2,
            city=profile.city,
            state=profile.state,
            postal_code=profile.postal_code,
            country_code=profile.country_code,
            preferred_language=profile.preferred_language,
            has_avatar=bool(profile.avatar_path),
            avatar_url=avatar_url,
            avatar_url_expires_at=avatar_expires_at,
            avatar_updated_at=profile.avatar_updated_at,
            account_status=profile.account_status,
            onboarding_step=profile.onboarding_step,
            onboarding_completed=profile.onboarding_completed_at is not None,
            onboarding_completed_at=profile.onboarding_completed_at,
            profile_completion=CustomerService.compute_profile_completion(profile, principal),
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )

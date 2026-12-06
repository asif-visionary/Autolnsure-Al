"""Phase 4 Claims Lifecycle, Drafts, Evidence Vault, Idempotent Submission, Timeline & Workflows Service."""

from datetime import UTC, datetime, timedelta
from math import ceil
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import CurrentPrincipal
from app.modules.claims.models import (
    ClaimCorrectionRequest,
    ClaimDamageDetail,
    ClaimDocument,
    ClaimEvent,
    ClaimInformationRequest,
    ClaimInformationResponse,
    ClaimProviderEvent,
)
from app.modules.claims.provider import (
    InsuranceClaimsProvider,
    get_insurance_claims_provider,
    verify_claims_webhook_hmac,
)
from app.modules.claims.repository import ClaimsRepository
from app.modules.claims.schemas import (
    ClaimAssessmentResponse,
    ClaimCorrectionCreateRequest,
    ClaimCorrectionResponse,
    ClaimDamageInput,
    ClaimDamageResponse,
    ClaimDecisionResponse,
    ClaimDocumentCompleteRequest,
    ClaimDocumentDownloadResponse,
    ClaimDocumentResponse,
    ClaimDocumentUploadUrlRequest,
    ClaimDocumentUploadUrlResponse,
    ClaimDraftCreateRequest,
    ClaimDraftUpdateRequest,
    ClaimEventResponse,
    ClaimInfoRequestResponse,
    ClaimInfoResponseCreateRequest,
    ClaimInfoResponseRecord,
    ClaimSettlementResponse,
    ClaimStatusProjectionResponse,
    ClaimSubmitRequest,
    ClaimWithdrawRequest,
    CustomerClaimDetailResponse,
    CustomerClaimListResponse,
    CustomerClaimSummaryResponse,
    MotorClaimDirectSubmitRequest,
)
from app.modules.claims.state_machine import (
    WITHDRAWABLE_INTERNAL_STATES,
    assert_valid_claim_transition,
    generate_platform_claim_number,
    project_customer_claim_status,
)
from app.modules.dashboard.models import Claim, CustomerActivityEvent, Policy, Vehicle
from app.modules.dashboard.status_mappings import AUTHORIZED_POLICY_SOURCES, mask_policy_number
from app.modules.identity.repository import IdentityRepository
from app.modules.vehicles.document_storage import (
    LocalDevDocumentStorage,
    get_document_storage,
    sanitize_doc_filename,
    validate_document_bytes,
    verify_doc_hmac,
)

logger = get_logger(__name__)


def _registration_notice(status_str: str, insurer_ref: str | None) -> str:
    if status_str == "registered" and insurer_ref:
        return f"Registered with insurer under reference {insurer_ref}."
    if status_str == "registration_pending":
        return "Submitted to AutoInsure AI; awaiting insurer registration confirmation."
    if status_str == "registration_failed":
        return "Insurer registration attempt did not complete; pending authorized retry."
    return "Your claim has been received by AutoInsure AI. Insurer registration has not yet been confirmed."


class ClaimsService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings | None = None,
        api_origin: str = "",
        provider: InsuranceClaimsProvider | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = ClaimsRepository(db)
        self.identity_repo = IdentityRepository(db)
        self.storage = get_document_storage(self.settings, api_origin=api_origin)
        self.provider = provider or get_insurance_claims_provider(self.settings)

    def _validate_timezone(self, tz_name: str) -> str:
        try:
            ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            raise AppError(
                "INVALID_TIMEZONE",
                "Unrecognized accident timezone identifier.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            ) from None
        return tz_name

    def _evaluate_eligibility(
        self, vehicle: Vehicle, policy: Policy, accident_at: datetime
    ) -> tuple[str, str]:
        now = datetime.now(UTC)
        acc_utc = accident_at.replace(tzinfo=UTC) if accident_at.tzinfo is None else accident_at.astimezone(UTC)
        if acc_utc > now + timedelta(minutes=5):
            raise AppError(
                "FUTURE_ACCIDENT_DATE",
                "Accident date and time cannot be in the future.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        if policy.cancelled_at is not None or policy.status == "cancelled":
            raise AppError(
                "POLICY_CANCELLED_FOR_CLAIM",
                "Claims cannot be filed against a cancelled insurance policy.",
                status.HTTP_409_CONFLICT,
            )

        notes: list[str] = []
        if policy.source_type not in AUTHORIZED_POLICY_SOURCES or policy.verification_status not in (
            "verified",
            "manually_reviewed",
        ):
            notes.append("Policy verification is not yet confirmed by an authorized insurer source.")

        if policy.status in ("expired", "lapsed", "pending_verification", "suspended"):
            notes.append(f"Selected policy status is '{policy.status}'; requires authorized coverage review.")

        eff_from = policy.effective_from.replace(tzinfo=UTC) if policy.effective_from.tzinfo is None else policy.effective_from
        if acc_utc < eff_from:
            notes.append("Accident timestamp precedes policy effective start date.")
        if policy.effective_to is not None:
            eff_to = policy.effective_to.replace(tzinfo=UTC) if policy.effective_to.tzinfo is None else policy.effective_to
            if acc_utc > eff_to:
                notes.append("Accident timestamp is after policy expiry date.")

        if vehicle.verification_status not in ("verified", "partner_verified", "manually_reviewed"):
            notes.append("Vehicle ownership verification is still pending.")

        if notes:
            return "manual_review_required", " ".join(notes)
        return "preliminary_eligible", "Policy period and verification checks satisfied; subject to final insurer review."

    async def create_draft(
        self,
        principal: CurrentPrincipal,
        payload: ClaimDraftCreateRequest,
        *,
        ip_hash: str | None = None,
    ) -> CustomerClaimDetailResponse:
        verified = await self.repo.verify_vehicle_policy_ownership(
            principal.user_id, payload.vehicle_id, payload.policy_id
        )
        if verified is None:
            raise AppError(
                "VEHICLE_OR_POLICY_NOT_FOUND",
                "Selected vehicle or policy was not found in your account.",
                status.HTTP_404_NOT_FOUND,
            )
        vehicle, policy, associated = verified
        if not associated:
            raise AppError(
                "POLICY_VEHICLE_MISMATCH",
                "Selected insurance policy is not associated with the chosen vehicle.",
                status.HTTP_409_CONFLICT,
            )

        now = datetime.now(UTC)
        tz = self._validate_timezone(payload.accident_timezone)
        acc_at = payload.accident_at or now
        elig_status, elig_notes = self._evaluate_eligibility(vehicle, policy, acc_at)

        claim = Claim(
            claim_number=generate_platform_claim_number(now),
            customer_id=principal.user_id,
            policy_id=policy.id,
            vehicle_id=vehicle.id,
            insurer_id=policy.insurer_id,
            insurer_registration_status="not_registered",
            claim_type=payload.claim_type,
            internal_status="draft",
            customer_status="draft",
            accident_at=acc_at,
            accident_timezone=tz,
            accident_type=payload.accident_type,
            accident_description=payload.accident_description,
            accident_location_address=payload.accident_location_address,
            accident_city=payload.accident_city,
            accident_state=payload.accident_state,
            accident_postal_code=payload.accident_postal_code,
            accident_country=payload.accident_country.upper(),
            latitude=payload.latitude if payload.location_consent_granted else None,
            longitude=payload.longitude if payload.location_consent_granted else None,
            location_consent_granted=payload.location_consent_granted,
            circumstances_json=payload.circumstances.model_dump() if payload.circumstances else None,
            third_party_details_json=(
                payload.third_party_details.model_dump() if payload.third_party_details else None
            ),
            eligibility_evaluation_status=elig_status,
            eligibility_notes=elig_notes,
            customer_estimated_amount_paise=payload.customer_estimated_amount_paise,
            draft_step=payload.draft_step,
            version=1,
        )
        self.db.add(claim)
        await self.db.flush()

        for dmg in payload.damages:
            self.db.add(
                ClaimDamageDetail(
                    claim_id=claim.id,
                    customer_id=principal.user_id,
                    damage_category=dmg.damage_category,
                    damage_location=dmg.damage_location,
                    description=dmg.description,
                    customer_estimated_repair_paise=dmg.customer_estimated_repair_paise,
                )
            )

        self.db.add(
            ClaimEvent(
                claim_id=claim.id,
                customer_id=principal.user_id,
                event_type="claim_draft_created",
                previous_status=None,
                new_status="draft",
                actor_type="customer",
                actor_id=principal.user_id,
                is_customer_visible=True,
                description="Claim draft initialized.",
                source="platform",
                dedup_key=f"draft_created:{claim.id}",
                created_at=now,
            )
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="claim.draft_created",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"claim_type": claim.claim_type},
        )
        await self.db.commit()
        return await self.get_claim_detail(principal, claim.id)

    async def update_draft(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        payload: ClaimDraftUpdateRequest,
    ) -> CustomerClaimDetailResponse:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, vehicle, policy = found
        if claim.internal_status != "draft":
            raise AppError(
                "CLAIM_ALREADY_SUBMITTED",
                "Submitted claims cannot be edited directly. Submit an amendment/correction request instead.",
                status.HTTP_409_CONFLICT,
            )
        if payload.expected_version is not None and payload.expected_version != claim.version:
            raise AppError(
                "CLAIM_DRAFT_CONFLICT",
                "Claim draft was modified in another session. Reload the latest draft before saving.",
                status.HTTP_409_CONFLICT,
            )

        new_veh_id = payload.vehicle_id or claim.vehicle_id
        new_pol_id = payload.policy_id or claim.policy_id
        if payload.vehicle_id is not None or payload.policy_id is not None:
            verified = await self.repo.verify_vehicle_policy_ownership(
                principal.user_id, new_veh_id, new_pol_id
            )
            if verified is None:
                raise AppError("VEHICLE_OR_POLICY_NOT_FOUND", "Vehicle or policy not found.", status.HTTP_404_NOT_FOUND)
            vehicle, policy, associated = verified
            if not associated:
                raise AppError(
                    "POLICY_VEHICLE_MISMATCH",
                    "Selected policy is not associated with the selected vehicle.",
                    status.HTTP_409_CONFLICT,
                )
            claim.vehicle_id = vehicle.id
            claim.policy_id = policy.id
            claim.insurer_id = policy.insurer_id

        if payload.accident_timezone is not None:
            claim.accident_timezone = self._validate_timezone(payload.accident_timezone)
        if payload.accident_at is not None:
            claim.accident_at = payload.accident_at
        if payload.claim_type is not None:
            claim.claim_type = payload.claim_type
        if payload.accident_type is not None:
            claim.accident_type = payload.accident_type
        if payload.accident_description is not None:
            claim.accident_description = payload.accident_description
        if payload.accident_location_address is not None:
            claim.accident_location_address = payload.accident_location_address
        if payload.accident_city is not None:
            claim.accident_city = payload.accident_city
        if payload.accident_state is not None:
            claim.accident_state = payload.accident_state
        if payload.accident_postal_code is not None:
            claim.accident_postal_code = payload.accident_postal_code
        if payload.accident_country is not None:
            claim.accident_country = payload.accident_country.upper()
        if payload.location_consent_granted is not None:
            claim.location_consent_granted = payload.location_consent_granted
            if not payload.location_consent_granted:
                claim.latitude = None
                claim.longitude = None
        if claim.location_consent_granted:
            if payload.latitude is not None:
                claim.latitude = payload.latitude
            if payload.longitude is not None:
                claim.longitude = payload.longitude
        if payload.circumstances is not None:
            claim.circumstances_json = payload.circumstances.model_dump()
        if payload.third_party_details is not None:
            claim.third_party_details_json = payload.third_party_details.model_dump()
        if payload.customer_estimated_amount_paise is not None:
            claim.customer_estimated_amount_paise = payload.customer_estimated_amount_paise
        if payload.draft_step is not None:
            claim.draft_step = payload.draft_step

        elig_status, elig_notes = self._evaluate_eligibility(vehicle, policy, claim.accident_at)
        claim.eligibility_evaluation_status = elig_status
        claim.eligibility_notes = elig_notes
        claim.version += 1

        if payload.damages is not None:
            await self.db.execute(
                delete(ClaimDamageDetail).where(
                    ClaimDamageDetail.claim_id == claim.id,
                    ClaimDamageDetail.customer_id == principal.user_id,
                )
            )
            for dmg in payload.damages:
                self._add_damage_row(claim.id, principal.user_id, dmg)

        await self.db.commit()
        return await self.get_claim_detail(principal, claim.id)

    def _add_damage_row(self, claim_id: UUID, customer_id: UUID, dmg: ClaimDamageInput) -> None:
        self.db.add(
            ClaimDamageDetail(
                claim_id=claim_id,
                customer_id=customer_id,
                damage_category=dmg.damage_category,
                damage_location=dmg.damage_location,
                description=dmg.description,
                customer_estimated_repair_paise=dmg.customer_estimated_repair_paise,
            )
        )

    async def delete_draft(self, principal: CurrentPrincipal, claim_id: UUID) -> None:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim draft not found.", status.HTTP_404_NOT_FOUND)
        claim, _, _ = found
        if claim.internal_status != "draft":
            raise AppError(
                "CANNOT_DELETE_SUBMITTED_CLAIM",
                "Submitted claims cannot be deleted. Use claim withdrawal where eligible.",
                status.HTTP_409_CONFLICT,
            )
        docs = await self.repo.list_documents(principal.user_id, claim.id)
        keys = [d.storage_object_key for d in docs]
        await self.db.delete(claim)
        await self.db.commit()
        for key in keys:
            try:
                await self.storage.delete_object(object_key=key)
            except Exception:  # noqa: BLE001
                logger.warning("claim_draft_doc_cleanup_failed", claim_id=str(claim_id))

    async def submit_claim(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        payload: ClaimSubmitRequest,
        *,
        idempotency_key: str | None = None,
        ip_hash: str | None = None,
    ) -> CustomerClaimDetailResponse:
        if idempotency_key:
            existing = (
                await self.db.execute(
                    select(Claim).where(
                        Claim.customer_id == principal.user_id,
                        Claim.idempotency_key == idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return await self.get_claim_detail(principal, existing.id)

        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, vehicle, policy = found

        if claim.internal_status != "draft":
            if idempotency_key and claim.idempotency_key == idempotency_key:
                return await self.get_claim_detail(principal, claim.id)
            raise AppError(
                "CLAIM_ALREADY_SUBMITTED",
                f"Claim {claim.claim_number} has already been submitted.",
                status.HTTP_409_CONFLICT,
            )

        if not claim.accident_description or len(claim.accident_description.strip()) < 10:
            raise AppError(
                "ACCIDENT_DESCRIPTION_REQUIRED",
                "Provide at least 10 characters describing the accident before submitting.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if not claim.accident_location_address or len(claim.accident_location_address.strip()) < 3:
            raise AppError(
                "ACCIDENT_LOCATION_REQUIRED",
                "Provide the accident location address before submitting.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        elig_status, elig_notes = self._evaluate_eligibility(vehicle, policy, claim.accident_at)
        now = datetime.now(UTC)

        # Call insurer claims registration provider boundary safely
        reg_outcome = await self.provider.register_claim(
            claim_number=claim.claim_number,
            policy_number=policy.policy_number,
            registration_normalized=vehicle.registration_number,
            accident_type=claim.accident_type,
        )

        target_internal = "insurer_registered" if reg_outcome.registered else "awaiting_insurer_registration"
        # Validate the actual target internal status (not a placeholder "submitted" label)
        assert_valid_claim_transition("draft", target_internal)

        claim.internal_status = target_internal
        claim.customer_status = project_customer_claim_status(target_internal)
        claim.insurer_registration_status = reg_outcome.insurer_registration_status
        claim.insurer_claim_reference = reg_outcome.insurer_claim_reference
        claim.eligibility_evaluation_status = elig_status
        claim.eligibility_notes = elig_notes
        claim.declaration_accepted = True
        claim.declaration_version = payload.declaration_version
        claim.declaration_accepted_at = now
        claim.reported_at = now
        claim.submitted_at = now
        claim.idempotency_key = idempotency_key
        claim.version += 1

        # Lock existing uploaded evidence documents so submitted evidence cannot be silently deleted
        await self.db.execute(
            update(ClaimDocument)
            .where(
                ClaimDocument.claim_id == claim.id,
                ClaimDocument.customer_id == principal.user_id,
                ClaimDocument.processing_status.in_(("uploaded", "verified")),
            )
            .values(retention_locked=True)
        )

        self.db.add(
            ClaimEvent(
                claim_id=claim.id,
                customer_id=principal.user_id,
                event_type="claim_submitted",
                previous_status="draft",
                new_status=claim.customer_status,
                actor_type="customer",
                actor_id=principal.user_id,
                is_customer_visible=True,
                description=f"Claim {claim.claim_number} submitted to AutoInsure AI.",
                source="platform",
                dedup_key=f"submitted:{claim.id}",
                created_at=now,
            )
        )
        self.db.add(
            ClaimEvent(
                claim_id=claim.id,
                customer_id=principal.user_id,
                event_type="insurer_registration_status",
                previous_status=claim.customer_status,
                new_status=claim.customer_status,
                actor_type="provider" if reg_outcome.registered else "system",
                actor_id=None,
                is_customer_visible=True,
                description=reg_outcome.message,
                source="insurer_provider" if reg_outcome.registered else "platform",
                provider_event_reference=reg_outcome.provider_reference,
                dedup_key=f"reg_init:{claim.id}",
                created_at=now,
            )
        )
        self.db.add(
            CustomerActivityEvent(
                customer_id=principal.user_id,
                event_type="claim_submitted",
                description=f"Submitted motor claim {claim.claim_number}.",
                related_resource_type="claim",
                related_resource_id=claim.id,
                occurred_at=now,
            )
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="claim.submitted",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={
                "claim_number": claim.claim_number,
                "insurer_reg_status": claim.insurer_registration_status,
            },
        )
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            if idempotency_key:
                existing = (
                    await self.db.execute(
                        select(Claim).where(
                            Claim.customer_id == principal.user_id,
                            Claim.idempotency_key == idempotency_key,
                        )
                    )
                ).scalar_one_or_none()
                if existing is not None:
                    return await self.get_claim_detail(principal, existing.id)
            raise AppError(
                "CLAIM_SUBMISSION_CONFLICT",
                "Concurrent claim submission conflict detected. Refresh your claims list.",
                status.HTTP_409_CONFLICT,
            ) from None

        try:
            from app.modules.staff.assignment_service import StaffAssignmentService

            await StaffAssignmentService(self.db).assign_motor_claim(claim_id=claim.id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("claim_auto_assignment_deferred", claim_id=str(claim.id), err=type(exc).__name__)

        try:
            from app.modules.phase9.notifications_service import NotificationsService

            await NotificationsService(self.db).dispatch_customer_notification(
                customer_id=principal.user_id,
                event_type="claim_submitted",
                category="claims",
                dedup_key=f"claim_submitted:{claim.id}",
                title=f"Claim {claim.claim_number} Submitted",
                body=f"Your motor claim {claim.claim_number} has been registered for review.",
                why_received_reason=f"Triggered by your claim submission {claim.claim_number}.",
                source_reference_type="claim",
                source_reference_id=claim.id,
                action_url=f"/claims/{claim.id}",
                channels=("in_app", "email", "sms", "whatsapp"),
                recipient_email=principal.email,
                recipient_phone=principal.phone_e164,
            )
        except Exception:  # noqa: BLE001
            logger.warning("claim_notification_dispatch_failed", claim_id=str(claim.id))

        return await self.get_claim_detail(principal, claim.id)

    async def create_evidence_upload_url(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        payload: ClaimDocumentUploadUrlRequest,
        *,
        ip_hash: str | None = None,
    ) -> ClaimDocumentUploadUrlResponse:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, _, _ = found
        if payload.file_size_bytes > self.settings.document_max_bytes:
            raise AppError(
                "DOCUMENT_TOO_LARGE",
                f"Evidence file exceeds {self.settings.document_max_bytes // (1024 * 1024)} MB maximum.",
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        safe_name, canonical_ext = sanitize_doc_filename(payload.filename, payload.mime_type)
        doc_id = uuid4()
        object_key = f"{principal.user_id}/claims/{claim_id}/{uuid4().hex}.{canonical_ext}"
        signed = await self.storage.create_signed_upload(
            doc_id=doc_id,
            customer_id=principal.user_id,
            object_key=object_key,
            mime_type=payload.mime_type,
            max_bytes=self.settings.document_max_bytes,
            ttl_seconds=300,
            resource_type="claim",
        )
        # expires_at MUST always be set; treat None as a storage misconfiguration (fail-safe)
        if signed.expires_at is None:
            raise AppError(
                "STORAGE_MISCONFIGURATION",
                "Document storage did not return a valid upload URL expiry. Contact support.",
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        doc = ClaimDocument(
            id=doc_id,
            claim_id=claim_id,
            customer_id=principal.user_id,
            evidence_category=payload.evidence_category,
            storage_object_key=object_key,
            original_filename=safe_name,
            content_type=payload.mime_type,
            file_size=payload.file_size_bytes,
            submission_version=claim.version,
            processing_status="upload_pending",
            verification_status="pending_review",
            retention_locked=claim.internal_status != "draft",
            expires_at=signed.expires_at,
        )
        self.db.add(doc)
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="claim.document_upload_initiated",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"evidence_category": payload.evidence_category},
        )
        await self.db.commit()
        return ClaimDocumentUploadUrlResponse(
            document_id=doc_id,
            upload_url=signed.upload_url,
            expires_at=signed.expires_at,
            max_size_bytes=self.settings.document_max_bytes,
            required_headers=signed.required_headers,
        )

    async def handle_local_claim_doc_upload(
        self, *, doc_id: UUID, exp: int, sig: str, content_type: str, raw_bytes: bytes
    ) -> None:
        if not isinstance(self.storage, LocalDevDocumentStorage):
            raise AppError("UNSUPPORTED_STORAGE_MODE", "Direct upload proxy is disabled.", status.HTTP_404_NOT_FOUND)
        if int(datetime.now(UTC).timestamp()) > exp:
            raise AppError("UPLOAD_URL_EXPIRED", "Document upload URL expired.", status.HTTP_410_GONE)
        doc = (await self.db.execute(select(ClaimDocument).where(ClaimDocument.id == doc_id))).scalar_one_or_none()
        if doc is None or doc.deleted_at is not None:
            raise AppError("DOCUMENT_NOT_FOUND", "Upload session not found.", status.HTTP_404_NOT_FOUND)
        expected_payload = (
            f"doc-up:{doc.id}:{doc.customer_id}:{doc.storage_object_key}:{self.settings.document_max_bytes}:{exp}"
        )
        if not verify_doc_hmac(self.settings.document_signing_secret, expected_payload, sig):
            raise AppError("INVALID_UPLOAD_SIGNATURE", "Invalid upload signature.", status.HTTP_403_FORBIDDEN)
        if doc.processing_status != "upload_pending":
            raise AppError("UPLOAD_SESSION_CONSUMED", "Upload session already used.", status.HTTP_409_CONFLICT)
        if len(raw_bytes) == 0 or len(raw_bytes) > self.settings.document_max_bytes:
            raise AppError("DOCUMENT_TOO_LARGE", "Document size out of bounds.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        if not content_type or content_type.split(";")[0].strip().lower() != doc.content_type:
            raise AppError("MIME_MISMATCH", "Content-Type does not match upload session.", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
        self.storage.write_quarantine_bytes(object_key=doc.storage_object_key, data=raw_bytes)

    async def complete_evidence_upload(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        payload: ClaimDocumentCompleteRequest,
        *,
        ip_hash: str | None = None,
    ) -> ClaimDocumentResponse:
        doc = await self.repo.get_document(principal.user_id, claim_id, payload.document_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Claim evidence document not found.", status.HTTP_404_NOT_FOUND)
        if doc.processing_status != "upload_pending":
            raise AppError("UPLOAD_SESSION_CONSUMED", "Evidence upload already finalized.", status.HTTP_409_CONFLICT)

        now = datetime.now(UTC)
        if doc.expires_at is not None:
            exp = doc.expires_at.replace(tzinfo=UTC) if doc.expires_at.tzinfo is None else doc.expires_at
            if now > exp:
                doc.processing_status = "rejected"
                await self.db.commit()
                raise AppError("UPLOAD_URL_EXPIRED", "Upload URL expired before completion.", status.HTTP_410_GONE)

        try:
            raw_bytes = await self.storage.read_object_bytes(object_key=doc.storage_object_key)
            checksum = validate_document_bytes(
                raw_bytes=raw_bytes,
                declared_mime=doc.content_type,
                max_bytes=self.settings.document_max_bytes,
            )
            from app.modules.documents.service import scan_bytes_clamav

            scan_status, _scan_msg = scan_bytes_clamav(raw_bytes, self.settings)
            if scan_status == "infected":
                raise AppError(
                    "MALWARE_DETECTED",
                    "Uploaded evidence failed malware screening.",
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                )
            await self.storage.promote_to_verified(
                object_key=doc.storage_object_key, data=raw_bytes, mime_type=doc.content_type
            )
        except AppError:
            doc.processing_status = "rejected"
            await self.storage.delete_object(object_key=doc.storage_object_key)
            await self.db.commit()
            raise

        claim_res = await self.db.execute(
            update(ClaimDocument)
            .where(
                ClaimDocument.id == doc.id,
                ClaimDocument.customer_id == principal.user_id,
                ClaimDocument.processing_status == "upload_pending",
            )
            .values(
                processing_status="uploaded",
                verification_status="pending_review",
                sha256_checksum=checksum,
                file_size=len(raw_bytes),
                uploaded_at=now,
            )
        )
        if (getattr(claim_res, "rowcount", 0) or 0) != 1:
            raise AppError("UPLOAD_SESSION_CONSUMED", "Evidence upload already finalized.", status.HTTP_409_CONFLICT)

        self.db.add(
            ClaimEvent(
                claim_id=claim_id,
                customer_id=principal.user_id,
                event_type="evidence_uploaded",
                actor_type="customer",
                actor_id=principal.user_id,
                is_customer_visible=True,
                description=f"Uploaded {doc.evidence_category.replace('_', ' ')} ({doc.original_filename}).",
                source="platform",
                dedup_key=f"ev_up:{doc.id}",
                created_at=now,
            )
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="claim.document_uploaded",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"evidence_category": doc.evidence_category, "sha256": checksum[:16]},
        )
        await self.db.commit()
        await self.db.refresh(doc)
        return self._to_doc_response(doc)

    async def get_evidence_download_url(
        self, principal: CurrentPrincipal, claim_id: UUID, doc_id: UUID
    ) -> ClaimDocumentDownloadResponse:
        doc = await self.repo.get_document(principal.user_id, claim_id, doc_id)
        if doc is None or doc.processing_status in ("upload_pending", "rejected", "deleted"):
            raise AppError("DOCUMENT_NOT_FOUND", "Available evidence document not found.", status.HTTP_404_NOT_FOUND)
        signed = await self.storage.create_signed_download_url(
            customer_id=principal.user_id,
            doc_id=doc.id,
            object_key=doc.storage_object_key,
            ttl_seconds=self.settings.document_signed_url_ttl_seconds,
            resource_type="claim",
        )
        return ClaimDocumentDownloadResponse(
            document_id=doc.id,
            download_url=signed.download_url,
            expires_at=signed.expires_at,
            original_filename=doc.original_filename,
            content_type=doc.content_type,
        )

    async def delete_evidence(
        self, principal: CurrentPrincipal, claim_id: UUID, doc_id: UUID
    ) -> None:
        doc = await self.repo.get_document(principal.user_id, claim_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Evidence document not found.", status.HTTP_404_NOT_FOUND)
        if doc.retention_locked:
            raise AppError(
                "EVIDENCE_LOCKED_AFTER_SUBMISSION",
                "Submitted claim evidence cannot be deleted. Submit a correction request or additional evidence instead.",
                status.HTTP_409_CONFLICT,
            )
        old_key = doc.storage_object_key
        doc.processing_status = "deleted"
        doc.deleted_at = datetime.now(UTC)
        await self.db.commit()
        try:
            await self.storage.delete_object(object_key=old_key)
        except Exception:  # noqa: BLE001
            logger.warning("claim_doc_storage_cleanup_failed", doc_id=str(doc.id))

    async def list_claims(
        self,
        principal: CurrentPrincipal,
        *,
        include_drafts: bool = False,
        only_drafts: bool = False,
        status_filter: str | None = None,
        vehicle_id: UUID | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort: str = "-updated_at",
        page: int = 1,
        page_size: int = 20,
    ) -> CustomerClaimListResponse:
        rows, total = await self.repo.list_claims(
            principal.user_id,
            include_drafts=include_drafts,
            only_drafts=only_drafts,
            status_filter=status_filter,
            vehicle_id=vehicle_id,
            search=search,
            date_from=date_from,
            date_to=date_to,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        items: list[CustomerClaimSummaryResponse] = []
        # Batch-fetch open info request counts to avoid N+1 query per claim
        claim_ids = [clm.id for clm, _, _ in rows]
        open_counts = await self.repo.batch_count_open_info_requests(principal.user_id, claim_ids)
        for clm, veh, pol in rows:
            items.append(self._to_summary(clm, veh, pol, has_pending_info=open_counts.get(clm.id, 0) > 0))
        total_pages = max(1, ceil(total / page_size)) if total else 1
        return CustomerClaimListResponse(
            items=items,
            total_items=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_claim_detail(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> CustomerClaimDetailResponse:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, vehicle, policy = found
        damages = await self.repo.list_damages(principal.user_id, claim_id)
        docs = await self.repo.list_documents(principal.user_id, claim_id)
        open_cnt = await self.repo.count_open_info_requests(principal.user_id, claim_id)
        return CustomerClaimDetailResponse(
            claim=self._to_summary(claim, vehicle, policy, has_pending_info=open_cnt > 0),
            accident_description=claim.accident_description,
            accident_location_address=claim.accident_location_address,
            accident_postal_code=claim.accident_postal_code,
            accident_country=claim.accident_country,
            latitude=float(claim.latitude) if claim.latitude is not None else None,
            longitude=float(claim.longitude) if claim.longitude is not None else None,
            location_consent_granted=claim.location_consent_granted,
            circumstances=claim.circumstances_json,
            third_party_details=claim.third_party_details_json,
            eligibility_notes=claim.eligibility_notes,
            declaration_accepted=claim.declaration_accepted,
            declaration_version=claim.declaration_version,
            declaration_accepted_at=claim.declaration_accepted_at,
            damages=[
                ClaimDamageResponse(
                    id=d.id,
                    damage_category=d.damage_category,
                    damage_location=d.damage_location,
                    description=d.description,
                    customer_estimated_repair_paise=d.customer_estimated_repair_paise,
                )
                for d in damages
            ],
            documents=[self._to_doc_response(doc) for doc in docs],
            open_info_requests_count=open_cnt,
        )

    async def get_claim_timeline(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> list[ClaimEventResponse]:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        events = await self.repo.list_customer_visible_events(principal.user_id, claim_id)
        return [
            ClaimEventResponse(
                id=ev.id,
                event_type=ev.event_type,
                previous_status=ev.previous_status,
                new_status=ev.new_status,
                actor_type=ev.actor_type,
                description=ev.description,
                source=ev.source,
                provider_event_reference=ev.provider_event_reference,
                created_at=ev.created_at,
            )
            for ev in events
        ]

    async def get_claim_status(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> ClaimStatusProjectionResponse:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, _, _ = found
        return ClaimStatusProjectionResponse(
            claim_id=claim.id,
            claim_number=claim.claim_number,
            customer_status=claim.customer_status,
            insurer_registration_status=claim.insurer_registration_status,
            insurer_claim_reference=claim.insurer_claim_reference,
            insurer_registration_notice=_registration_notice(
                claim.insurer_registration_status, claim.insurer_claim_reference
            ),
            updated_at=claim.updated_at,
        )

    async def list_info_requests(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> list[ClaimInfoRequestResponse]:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        reqs = await self.repo.list_info_requests(principal.user_id, claim_id)
        # Batch-fetch all responses to avoid N+1 round-trips per request
        req_ids = [req.id for req in reqs]
        all_resps = await self.repo.batch_list_info_responses(principal.user_id, req_ids)
        out: list[ClaimInfoRequestResponse] = []
        for req in reqs:
            out.append(self._to_info_req_response(req, all_resps.get(req.id, [])))
        return out

    async def get_info_request(
        self, principal: CurrentPrincipal, claim_id: UUID, request_id: UUID
    ) -> ClaimInfoRequestResponse:
        req = await self.repo.get_info_request(principal.user_id, claim_id, request_id)
        if req is None:
            raise AppError("INFO_REQUEST_NOT_FOUND", "Information request not found.", status.HTTP_404_NOT_FOUND)
        resps = await self.repo.list_info_responses(principal.user_id, req.id)
        return self._to_info_req_response(req, resps)

    async def submit_info_response(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        request_id: UUID,
        payload: ClaimInfoResponseCreateRequest,
    ) -> ClaimInfoRequestResponse:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, _, _ = found

        req = await self.repo.get_info_request(principal.user_id, claim_id, request_id)
        if req is None:
            raise AppError("INFO_REQUEST_NOT_FOUND", "Information request not found.", status.HTTP_404_NOT_FOUND)

        if req.status not in ("open", "in_progress", "additional_information_requested"):
            raise AppError(
                "INFO_REQUEST_NOT_ACTIONABLE",
                f"This information request is in '{req.status}' state and cannot accept new responses.",
                status.HTTP_409_CONFLICT,
            )

        # Verify every attached document belongs to this customer and claim
        for doc_id in payload.attached_document_ids:
            doc = await self.repo.get_document(principal.user_id, claim_id, doc_id)
            if doc is None:
                raise AppError("DOCUMENT_NOT_FOUND", "Attached document not found for this claim.", status.HTTP_404_NOT_FOUND)
            doc.retention_locked = True

        existing_resps = await self.repo.list_info_responses(principal.user_id, req.id)
        next_ver = len(existing_resps) + 1
        now = datetime.now(UTC)

        resp_row = ClaimInformationResponse(
            request_id=req.id,
            claim_id=claim.id,
            customer_id=principal.user_id,
            response_text=payload.response_text.strip(),
            attached_document_ids=[str(x) for x in payload.attached_document_ids],
            submission_version=next_ver,
            review_status="submitted",
            submitted_at=now,
        )
        self.db.add(resp_row)
        req.status = "response_submitted"

        if claim.internal_status in ("additional_info_requested", "additional_information_required", "documents_pending"):
            assert_valid_claim_transition(claim.internal_status, "additional_information_submitted")
            prev_cust = claim.customer_status
            claim.internal_status = "additional_information_submitted"
            claim.customer_status = project_customer_claim_status("additional_information_submitted")
            self.db.add(
                ClaimEvent(
                    claim_id=claim.id,
                    customer_id=principal.user_id,
                    event_type="additional_info_submitted",
                    previous_status=prev_cust,
                    new_status=claim.customer_status,
                    actor_type="customer",
                    actor_id=principal.user_id,
                    is_customer_visible=True,
                    description=f"Customer submitted response #{next_ver} for request {req.request_reference}.",
                    source="platform",
                    dedup_key=f"info_resp:{req.id}:v{next_ver}",
                    created_at=now,
                )
            )
        else:
            self.db.add(
                ClaimEvent(
                    claim_id=claim.id,
                    customer_id=principal.user_id,
                    event_type="additional_info_submitted",
                    actor_type="customer",
                    actor_id=principal.user_id,
                    is_customer_visible=True,
                    description=f"Customer submitted response #{next_ver} for request {req.request_reference}.",
                    source="platform",
                    dedup_key=f"info_resp:{req.id}:v{next_ver}",
                    created_at=now,
                )
            )
        await self.db.commit()
        return await self.get_info_request(principal, claim_id, request_id)

    async def get_assessments(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> list[ClaimAssessmentResponse]:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        rows = await self.repo.list_assessments(principal.user_id, claim_id)
        return [
            ClaimAssessmentResponse(
                id=a.id,
                assessment_type=a.assessment_type,
                is_preliminary_ai=(a.assessment_type == "ai_indicative"),
                assessment_source=a.assessment_source,
                assessment_status=a.assessment_status,
                assessed_amount_paise=a.assessed_amount_paise,
                currency=a.currency,
                summary_text=a.summary_text,
                created_at=a.created_at,
                completed_at=a.completed_at,
            )
            for a in rows
        ]

    async def get_decision(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> list[ClaimDecisionResponse]:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        rows = await self.repo.list_decisions(principal.user_id, claim_id)
        return [
            ClaimDecisionResponse(
                id=d.id,
                decision_type=d.decision_type,
                decided_by_type=d.decided_by_type,
                authorized_source=d.authorized_source,
                customer_visible_reason=d.customer_visible_reason,
                conditions_or_deductions=d.conditions_or_deductions,
                approved_amount_paise=d.approved_amount_paise,
                currency=d.currency,
                decision_reference=d.decision_reference,
                decision_date=d.decision_date,
            )
            for d in rows
        ]

    async def get_settlement(
        self, principal: CurrentPrincipal, claim_id: UUID
    ) -> list[ClaimSettlementResponse]:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        rows = await self.repo.list_settlements(principal.user_id, claim_id)
        return [
            ClaimSettlementResponse(
                id=s.id,
                settlement_reference=s.settlement_reference,
                gross_amount_paise=s.gross_amount_paise,
                deductible_paise=s.deductible_paise,
                other_deductions_paise=s.other_deductions_paise,
                net_payable_paise=s.net_payable_paise,
                currency=s.currency,
                settlement_method=s.settlement_method,
                settlement_status=s.settlement_status,
                payment_reference=s.payment_reference,
                paid_at=s.paid_at,
                created_at=s.created_at,
            )
            for s in rows
        ]

    async def withdraw_claim(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        payload: ClaimWithdrawRequest,
        *,
        ip_hash: str | None = None,
    ) -> CustomerClaimDetailResponse:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, _, _ = found
        if claim.internal_status not in WITHDRAWABLE_INTERNAL_STATES:
            raise AppError(
                "CLAIM_WITHDRAWAL_BLOCKED",
                f"Claim cannot be withdrawn in its current '{claim.customer_status}' stage.",
                status.HTTP_409_CONFLICT,
            )
        assert_valid_claim_transition(claim.internal_status, "withdrawn")
        prev_cust = claim.customer_status
        now = datetime.now(UTC)
        claim.internal_status = "withdrawn"
        claim.customer_status = "withdrawn"
        claim.version += 1

        self.db.add(
            ClaimEvent(
                claim_id=claim.id,
                customer_id=principal.user_id,
                event_type="claim_withdrawn",
                previous_status=prev_cust,
                new_status="withdrawn",
                actor_type="customer",
                actor_id=principal.user_id,
                is_customer_visible=True,
                description=f"Claim withdrawn by customer ({payload.reason.strip()}).",
                source="platform",
                dedup_key=f"withdrawn:{claim.id}",
                created_at=now,
            )
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="claim.withdrawn",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"claim_number": claim.claim_number},
        )
        await self.db.commit()
        return await self.get_claim_detail(principal, claim.id)

    async def create_correction_request(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        payload: ClaimCorrectionCreateRequest,
    ) -> ClaimCorrectionResponse:
        found = await self.repo.get_customer_claim(principal.user_id, claim_id)
        if found is None:
            raise AppError("CLAIM_NOT_FOUND", "Claim not found.", status.HTTP_404_NOT_FOUND)
        claim, _, _ = found
        if claim.internal_status == "draft":
            raise AppError(
                "USE_DRAFT_UPDATE",
                "Draft claims can be edited directly without a correction request.",
                status.HTTP_409_CONFLICT,
            )
        if claim.internal_status in ("settled", "rejected", "withdrawn", "closed"):
            raise AppError(
                "CLAIM_CLOSED_FOR_CORRECTIONS",
                "Closed or finalized claims cannot accept amendment requests.",
                status.HTTP_409_CONFLICT,
            )

        forbidden = {"internal_status", "customer_status", "fraud_review_flagged", "insurer_claim_reference"}
        if any(k in forbidden for k in payload.requested_changes):
            raise AppError(
                "FORBIDDEN_CORRECTION_FIELD",
                "Protected workflow or reference fields cannot be amended by customers.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        corr = ClaimCorrectionRequest(
            claim_id=claim.id,
            customer_id=principal.user_id,
            requested_changes_json=payload.requested_changes,
            explanation=payload.explanation.strip(),
            status="submitted",
        )
        self.db.add(corr)
        self.db.add(
            ClaimEvent(
                claim_id=claim.id,
                customer_id=principal.user_id,
                event_type="correction_requested",
                actor_type="customer",
                actor_id=principal.user_id,
                is_customer_visible=True,
                description="Customer submitted a claim amendment/correction request for review.",
                source="platform",
                dedup_key=f"corr:{corr.id}",
            )
        )
        await self.db.commit()
        await self.db.refresh(corr)
        return ClaimCorrectionResponse(
            id=corr.id,
            claim_id=corr.claim_id,
            requested_changes_json=corr.requested_changes_json,
            explanation=corr.explanation,
            status=corr.status,
            requested_at=corr.requested_at,
        )

    async def process_provider_webhook(
        self, *, provider_code: str, raw_body: bytes, signature: str, payload: dict[str, str]
    ) -> dict[str, str]:
        if self.settings.insurance_provider_mode == "unavailable":
            raise AppError(
                "PROVIDER_WEBHOOK_UNAVAILABLE",
                "No live insurer claims webhook partner is configured.",
                status.HTTP_404_NOT_FOUND,
            )
        if not verify_claims_webhook_hmac(self.settings.document_signing_secret, raw_body, signature):
            raise AppError("INVALID_WEBHOOK_SIGNATURE", "Invalid webhook signature.", status.HTTP_401_UNAUTHORIZED)

        event_id = payload.get("event_id", "")
        if not event_id:
            raise AppError("MISSING_EVENT_ID", "Webhook event_id is required.", status.HTTP_422_UNPROCESSABLE_ENTITY)

        existing = (
            await self.db.execute(
                select(ClaimProviderEvent).where(
                    ClaimProviderEvent.provider_code == provider_code,
                    ClaimProviderEvent.provider_event_id == event_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return {"status": "duplicate_ignored"}

        self.db.add(
            ClaimProviderEvent(
                provider_code=provider_code,
                provider_event_id=event_id,
                event_type=payload.get("event_type", "status_update"),
                processing_status="processed",
            )
        )
        await self.db.commit()
        return {"status": "accepted"}

    @staticmethod
    def _to_doc_response(d: ClaimDocument) -> ClaimDocumentResponse:
        return ClaimDocumentResponse(
            id=d.id,
            claim_id=d.claim_id,
            evidence_category=d.evidence_category,
            original_filename=d.original_filename,
            content_type=d.content_type,
            file_size=d.file_size,
            submission_version=d.submission_version,
            processing_status=d.processing_status,
            verification_status=d.verification_status,
            retention_locked=d.retention_locked,
            uploaded_at=d.uploaded_at,
            created_at=d.created_at,
        )

    @staticmethod
    def _to_info_req_response(
        req: ClaimInformationRequest, resps: list[ClaimInformationResponse]
    ) -> ClaimInfoRequestResponse:
        return ClaimInfoRequestResponse(
            id=req.id,
            claim_id=req.claim_id,
            request_reference=req.request_reference,
            requested_by=req.requested_by,
            request_description=req.request_description,
            requested_items=list(req.requested_items_json or []),
            due_at=req.due_at,
            status=req.status,
            created_at=req.created_at,
            closed_at=req.closed_at,
            responses=[
                ClaimInfoResponseRecord(
                    id=r.id,
                    response_text=r.response_text,
                    attached_document_ids=list(r.attached_document_ids or []),
                    submission_version=r.submission_version,
                    review_status=r.review_status,
                    submitted_at=r.submitted_at,
                )
                for r in resps
            ],
        )

    async def submit_direct_motor_claim(
        self,
        principal: CurrentPrincipal,
        payload: MotorClaimDirectSubmitRequest,
        *,
        idempotency_key: str,
        ip_hash: str | None = None,
    ) -> CustomerClaimDetailResponse:
        """Transactional single-call Motor Claim submission with Idempotency-Key deduplication."""
        existing = await self.db.scalar(
            select(Claim).where(
                Claim.customer_id == principal.user_id,
                Claim.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return await self.get_claim_detail(principal, existing.id)

        draft_payload = ClaimDraftCreateRequest(
            vehicle_id=payload.vehicle_id,
            policy_id=payload.policy_id,
            claim_type=payload.claim_type,
            accident_at=payload.accident_at,
            accident_timezone=payload.accident_timezone,
            accident_type=payload.accident_type,
            accident_description=payload.accident_description,
            accident_location_address=payload.accident_location_address,
            accident_city=payload.accident_city,
            accident_state=payload.accident_state,
            accident_postal_code=payload.accident_postal_code,
            accident_country=payload.accident_country,
            latitude=payload.latitude,
            longitude=payload.longitude,
            location_consent_granted=payload.location_consent_granted,
            circumstances=payload.circumstances,
            third_party_details=payload.third_party_details,
            damages=payload.damages,
            customer_estimated_amount_paise=payload.customer_estimated_amount_paise,
            draft_step=6,
        )
        created = await self.create_draft(principal, draft_payload, ip_hash=ip_hash)
        submit_payload = ClaimSubmitRequest(
            declaration_accepted=payload.declaration_accepted,
            declaration_version=payload.declaration_version,
        )
        return await self.submit_claim(
            principal,
            created.claim.id,
            submit_payload,
            idempotency_key=idempotency_key,
            ip_hash=ip_hash,
        )

    @staticmethod
    def _to_summary(
        clm: Claim, veh: Vehicle, pol: Policy, *, has_pending_info: bool
    ) -> CustomerClaimSummaryResponse:
        veh_disp = f"{veh.manufacturing_year} {veh.make} {veh.model} ({veh.display_registration_number or veh.registration_number})"
        return CustomerClaimSummaryResponse(
            id=clm.id,
            claim_number=clm.claim_number,
            vehicle_id=veh.id,
            vehicle_display=veh_disp,
            policy_id=pol.id,
            masked_policy_number=pol.policy_number_masked or mask_policy_number(pol.policy_number),
            insurer_name=pol.insurer_name,
            insurer_claim_reference=clm.insurer_claim_reference,
            insurer_registration_status=clm.insurer_registration_status,
            insurer_registration_notice=_registration_notice(
                clm.insurer_registration_status, clm.insurer_claim_reference
            ),
            claim_type=clm.claim_type,
            customer_status=clm.customer_status,
            accident_at=clm.accident_at,
            accident_timezone=clm.accident_timezone,
            accident_type=clm.accident_type,
            accident_city=clm.accident_city,
            accident_state=clm.accident_state,
            eligibility_evaluation_status=clm.eligibility_evaluation_status,
            customer_estimated_amount_paise=clm.customer_estimated_amount_paise,
            currency=clm.currency,
            draft_step=clm.draft_step,
            version=clm.version,
            has_pending_info_request=has_pending_info,
            submitted_at=clm.submitted_at,
            created_at=clm.created_at,
            updated_at=clm.updated_at,
        )

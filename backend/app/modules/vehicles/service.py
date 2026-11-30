"""Vehicle CRUD, Document Vault, Verification Workflow & Retention Enforcement Service."""

from datetime import UTC, datetime
from math import ceil
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import CustomerActivityEvent, Policy, Vehicle
from app.modules.dashboard.status_mappings import mask_policy_number
from app.modules.identity.repository import IdentityRepository
from app.modules.insurance.adapter import InsuranceProviderAdapter, get_insurance_provider_adapter
from app.modules.insurance.models import VehicleDocument, VehicleVerificationRecord
from app.modules.insurance.state_machines import (
    VERIFIED_VEHICLE_STATES,
    mask_identifier,
    normalize_and_validate_vin,
    normalize_vehicle_registration,
)
from app.modules.policy_links.crypto import compute_policy_ref_hmac, encrypt_policy_reference
from app.modules.vehicles.document_storage import (
    LocalDevDocumentStorage,
    get_document_storage,
    sanitize_doc_filename,
    validate_document_bytes,
    verify_doc_hmac,
)
from app.modules.vehicles.repository import VehicleRepository
from app.modules.vehicles.schemas import (
    VehicleCreateRequest,
    VehicleDetailResponse,
    VehicleDocumentCompleteRequest,
    VehicleDocumentDownloadResponse,
    VehicleDocumentResponse,
    VehicleDocumentUploadUrlRequest,
    VehicleDocumentUploadUrlResponse,
    VehicleListResponse,
    VehiclePolicyLinkSummary,
    VehicleResponse,
    VehicleUpdateRequest,
    VehicleVerificationRecordResponse,
)

logger = get_logger(__name__)

LOCKED_VERIFIED_FIELDS = frozenset(
    {
        "registration_number",
        "make",
        "model",
        "manufacturing_year",
        "vin",
        "chassis_number",
        "engine_number",
    }
)


class VehicleService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings | None = None,
        api_origin: str = "",
        adapter: InsuranceProviderAdapter | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = VehicleRepository(db)
        self.identity_repo = IdentityRepository(db)
        self.storage = get_document_storage(self.settings, api_origin=api_origin)
        self.adapter = adapter or get_insurance_provider_adapter(self.settings)

    async def list_vehicles(
        self,
        principal: CurrentPrincipal,
        *,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> VehicleListResponse:
        rows, total = await self.repo.list_vehicles(
            principal.user_id, include_archived=include_archived, page=page, page_size=page_size
        )
        total_pages = max(1, ceil(total / page_size)) if total else 1
        return VehicleListResponse(
            items=[self._to_vehicle_response(v) for v in rows],
            total_items=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def create_vehicle(
        self,
        principal: CurrentPrincipal,
        payload: VehicleCreateRequest,
        *,
        ip_hash: str | None = None,
    ) -> VehicleResponse:
        display_reg, normalized_reg = normalize_vehicle_registration(payload.registration_number)
        existing = await self.repo.find_active_by_registration(normalized_reg)
        if existing is not None:
            if existing.customer_id == principal.user_id:
                raise AppError(
                    code="VEHICLE_ALREADY_REGISTERED",
                    message=f"Vehicle {display_reg} is already registered in your garage.",
                    status_code=status.HTTP_409_CONFLICT,
                )
            # Generic message prevents leaking another customer's account
            raise AppError(
                code="VEHICLE_REGISTRATION_CONFLICT",
                message=(
                    "This vehicle registration is currently linked to another active account. "
                    "Submit ownership transfer proof or contact support."
                ),
                status_code=status.HTTP_409_CONFLICT,
            )

        vin_masked: str | None = None
        vin_encrypted: str | None = None
        if payload.vin:
            clean_vin = normalize_and_validate_vin(payload.vin)
            vin_masked = mask_identifier(clean_vin, visible_tail=5)
            vin_encrypted = encrypt_policy_reference(clean_vin)

        chassis_hash: str | None = None
        chassis_enc: str | None = None
        if payload.chassis_number:
            clean_chassis = payload.chassis_number.strip().upper()
            chassis_hash = compute_policy_ref_hmac("CHASSIS", clean_chassis)
            clash_chassis = await self.repo.find_active_by_chassis_hash(chassis_hash)
            if clash_chassis is not None:
                raise AppError(
                    code="VEHICLE_CHASSIS_CONFLICT",
                    message=(
                        "This chassis number is already registered on an active vehicle record."
                    ),
                    status_code=status.HTTP_409_CONFLICT,
                )
            chassis_enc = encrypt_policy_reference(clean_chassis)

        engine_hash: str | None = None
        engine_enc: str | None = None
        if payload.engine_number:
            clean_engine = payload.engine_number.strip().upper()
            engine_hash = compute_policy_ref_hmac("ENGINE", clean_engine)
            engine_enc = encrypt_policy_reference(clean_engine)

        now = datetime.now(UTC)
        vehicle = Vehicle(
            customer_id=principal.user_id,
            registration_number=normalized_reg,
            display_registration_number=display_reg,
            registration_state=payload.registration_state.strip() if payload.registration_state else None,
            make=payload.make.strip(),
            model=payload.model.strip(),
            variant=payload.variant.strip() if payload.variant else None,
            manufacturing_year=payload.manufacturing_year,
            fuel_type=payload.fuel_type,
            vehicle_category=payload.vehicle_category,
            body_type=payload.body_type.strip() if payload.body_type else None,
            engine_cc=payload.engine_cc,
            transmission=payload.transmission.strip() if payload.transmission else None,
            odometer_km=payload.odometer_km,
            usage_type=payload.usage_type,
            purchase_date=payload.purchase_date,
            estimated_value_paise=payload.estimated_value_paise,
            vin_masked=vin_masked,
            vin_encrypted=vin_encrypted,
            chassis_hash=chassis_hash,
            chassis_encrypted=chassis_enc,
            engine_hash=engine_hash,
            engine_encrypted=engine_enc,
            vehicle_description=payload.vehicle_description.strip() if payload.vehicle_description else None,
            vehicle_status="active",
            verification_status="not_submitted",
            verification_source="customer_declared",
            ownership_declaration=payload.ownership_declaration,
        )
        self.db.add(vehicle)
        await self.db.flush()

        self.db.add(
            CustomerActivityEvent(
                customer_id=principal.user_id,
                event_type="vehicle_registered",
                description=f"Registered vehicle {vehicle.manufacturing_year} {vehicle.make} {vehicle.model} ({display_reg}).",
                related_resource_type="vehicle",
                related_resource_id=vehicle.id,
                occurred_at=now,
            )
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="vehicle.registered",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"vehicle_category": vehicle.vehicle_category},
        )
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise AppError(
                code="VEHICLE_REGISTRATION_CONFLICT",
                message="Vehicle registration conflict occurred. Refresh your garage and check existing records.",
                status_code=status.HTTP_409_CONFLICT,
            ) from None

        await self.db.refresh(vehicle)
        return self._to_vehicle_response(vehicle)

    async def get_vehicle_detail(
        self, principal: CurrentPrincipal, vehicle_id: UUID
    ) -> VehicleDetailResponse:
        vehicle = await self.repo.get_customer_vehicle(principal.user_id, vehicle_id)
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)

        docs = await self.repo.list_vehicle_documents(principal.user_id, vehicle_id)
        policies = await self.repo.list_vehicle_policies(principal.user_id, vehicle_id)
        verifications = await self.repo.list_verification_records(principal.user_id, vehicle_id)
        return VehicleDetailResponse(
            vehicle=self._to_vehicle_response(vehicle),
            documents=[self._to_doc_response(d) for d in docs],
            policies=[self._to_policy_summary(p) for p in policies],
            verifications=[self._to_verification_response(vr) for vr in verifications],
        )

    async def update_vehicle(
        self,
        principal: CurrentPrincipal,
        vehicle_id: UUID,
        payload: VehicleUpdateRequest,
        *,
        ip_hash: str | None = None,
    ) -> VehicleResponse:
        vehicle = await self.repo.get_customer_vehicle(principal.user_id, vehicle_id, include_archived=False)
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)

        updates = payload.model_dump(exclude_unset=True)
        expected_updated_at = updates.pop("expected_updated_at", None)
        if expected_updated_at is not None and vehicle.updated_at is not None:
            exp_utc = (
                expected_updated_at.replace(tzinfo=UTC)
                if expected_updated_at.tzinfo is None
                else expected_updated_at.astimezone(UTC)
            ).replace(microsecond=0)
            cur_utc = (
                vehicle.updated_at.replace(tzinfo=UTC)
                if vehicle.updated_at.tzinfo is None
                else vehicle.updated_at.astimezone(UTC)
            ).replace(microsecond=0)
            if exp_utc != cur_utc:
                raise AppError(
                    code="VEHICLE_CONFLICT",
                    message="Vehicle record was modified in another session. Reload before saving.",
                    status_code=status.HTTP_409_CONFLICT,
                )

        if vehicle.verification_status in VERIFIED_VEHICLE_STATES:
            blocked = sorted(k for k in updates if k in LOCKED_VERIFIED_FIELDS)
            if blocked:
                raise AppError(
                    code="VERIFIED_FIELD_LOCKED",
                    message=(
                        f"Verified fields ({', '.join(blocked)}) cannot be edited directly. "
                        "Submit a re-verification or ownership update request with supporting documents."
                    ),
                    status_code=status.HTTP_409_CONFLICT,
                )

        if "registration_number" in updates and updates["registration_number"]:
            disp, norm = normalize_vehicle_registration(updates["registration_number"])
            if norm != vehicle.registration_number:
                clash = await self.repo.find_active_by_registration(norm)
                if clash is not None and clash.id != vehicle.id:
                    raise AppError(
                        code="VEHICLE_REGISTRATION_CONFLICT",
                        message="Another active vehicle already holds this registration number.",
                        status_code=status.HTTP_409_CONFLICT,
                    )
            vehicle.registration_number = norm
            vehicle.display_registration_number = disp
            updates.pop("registration_number")

        if "vin" in updates:
            raw_vin = updates.pop("vin")
            if raw_vin:
                clean_vin = normalize_and_validate_vin(raw_vin)
                vehicle.vin_masked = mask_identifier(clean_vin, visible_tail=5)
                vehicle.vin_encrypted = encrypt_policy_reference(clean_vin)
            else:
                vehicle.vin_masked = None
                vehicle.vin_encrypted = None

        if "chassis_number" in updates:
            raw_ch = updates.pop("chassis_number")
            if raw_ch:
                c = raw_ch.strip().upper()
                new_chassis_hash = compute_policy_ref_hmac("CHASSIS", c)
                clash_ch = await self.repo.find_active_by_chassis_hash(new_chassis_hash)
                if clash_ch is not None and clash_ch.id != vehicle.id:
                    raise AppError(
                        code="VEHICLE_CHASSIS_CONFLICT",
                        message="This chassis number is already registered on an active vehicle record.",
                        status_code=status.HTTP_409_CONFLICT,
                    )
                vehicle.chassis_hash = new_chassis_hash
                vehicle.chassis_encrypted = encrypt_policy_reference(c)
            else:
                vehicle.chassis_hash = None
                vehicle.chassis_encrypted = None

        if "engine_number" in updates:
            raw_eng = updates.pop("engine_number")
            if raw_eng:
                e = raw_eng.strip().upper()
                vehicle.engine_hash = compute_policy_ref_hmac("ENGINE", e)
                vehicle.engine_encrypted = encrypt_policy_reference(e)
            else:
                vehicle.engine_hash = None
                vehicle.engine_encrypted = None

        if vehicle.vehicle_category in ("commercial_ltv", "commercial_htv"):
            if not (vehicle.vin_masked or vehicle.chassis_hash):
                raise AppError(
                    code="COMMERCIAL_IDENTIFIER_REQUIRED",
                    message="Commercial vehicles must retain a valid VIN or chassis number.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        for key, val in updates.items():
            setattr(vehicle, key, val.strip() if isinstance(val, str) else val)

        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="vehicle.updated",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"vehicle_id": str(vehicle.id), "fields": sorted(updates.keys())},
        )
        await self.db.commit()
        await self.db.refresh(vehicle)
        return self._to_vehicle_response(vehicle)

    async def archive_vehicle(
        self, principal: CurrentPrincipal, vehicle_id: UUID, *, ip_hash: str | None = None
    ) -> VehicleResponse:
        vehicle = await self.repo.get_customer_vehicle(principal.user_id, vehicle_id, include_archived=False)
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)

        locked, reason = await self.repo.has_retention_obligations(principal.user_id, vehicle_id)
        if locked:
            raise AppError(
                code="VEHICLE_RETENTION_LOCKED",
                message=reason or "Vehicle cannot be archived due to active obligations.",
                status_code=status.HTTP_409_CONFLICT,
            )

        now = datetime.now(UTC)
        vehicle.vehicle_status = "archived"
        vehicle.verification_status = "archived"
        vehicle.deleted_at = now
        vehicle.archived_at = now
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="vehicle.archived",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"vehicle_id": str(vehicle.id)},
        )
        await self.db.commit()
        await self.db.refresh(vehicle)
        return self._to_vehicle_response(vehicle)

    async def list_vehicle_policies(
        self, principal: CurrentPrincipal, vehicle_id: UUID
    ) -> list[VehiclePolicyLinkSummary]:
        vehicle = await self.repo.get_customer_vehicle(principal.user_id, vehicle_id)
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)
        policies = await self.repo.list_vehicle_policies(principal.user_id, vehicle_id)
        return [self._to_policy_summary(p) for p in policies]

    async def request_vehicle_verification(
        self,
        principal: CurrentPrincipal,
        vehicle_id: UUID,
        *,
        ip_hash: str | None = None,
    ) -> VehicleVerificationRecordResponse:
        vehicle = await self.repo.get_customer_vehicle(principal.user_id, vehicle_id, include_archived=False)
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)
        if vehicle.verification_status in VERIFIED_VEHICLE_STATES:
            raise AppError(
                code="VEHICLE_ALREADY_VERIFIED",
                message="Vehicle identity is already verified and locked.",
                status_code=status.HTTP_409_CONFLICT,
            )

        outcome = await self.adapter.validate_vehicle(
            registration_normalized=vehicle.registration_number,
            vehicle_category=vehicle.vehicle_category,
            make=vehicle.make,
            model=vehicle.model,
        )
        now = datetime.now(UTC)
        record = VehicleVerificationRecord(
            vehicle_id=vehicle.id,
            customer_id=principal.user_id,
            verification_source=outcome.source,
            provider_reference=outcome.provider_reference,
            verification_status=outcome.status,
            failure_category=outcome.failure_category,
            message=outcome.message,
            requested_at=now,
            completed_at=now if outcome.status in ("verified", "verification_failed", "verification_unavailable") else None,
        )
        self.db.add(record)

        # Never upgrade to verified unless authorized adapter returned verified
        vehicle.verification_status = outcome.status
        vehicle.verification_source = outcome.source

        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="vehicle.verification_requested",
            outcome="success" if outcome.status == "verified" else "blocked",
            ip_hash=ip_hash,
            safe_metadata={"status": outcome.status, "source": outcome.source},
        )
        await self.db.commit()
        await self.db.refresh(record)
        return self._to_verification_response(record)

    async def create_document_upload_url(
        self,
        principal: CurrentPrincipal,
        vehicle_id: UUID,
        payload: VehicleDocumentUploadUrlRequest,
        *,
        ip_hash: str | None = None,
    ) -> VehicleDocumentUploadUrlResponse:
        vehicle = await self.repo.get_customer_vehicle(principal.user_id, vehicle_id, include_archived=False)
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)
        if payload.file_size_bytes > self.settings.document_max_bytes:
            raise AppError(
                "DOCUMENT_TOO_LARGE",
                f"Document exceeds {self.settings.document_max_bytes // (1024 * 1024)} MB maximum size.",
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        safe_filename, canonical_ext = sanitize_doc_filename(payload.filename, payload.mime_type)
        doc_id = uuid4()
        object_key = f"{principal.user_id}/vehicles/{vehicle_id}/{uuid4().hex}.{canonical_ext}"
        signed = await self.storage.create_signed_upload(
            doc_id=doc_id,
            customer_id=principal.user_id,
            object_key=object_key,
            mime_type=payload.mime_type,
            max_bytes=self.settings.document_max_bytes,
            ttl_seconds=300,
        )

        doc = VehicleDocument(
            id=doc_id,
            vehicle_id=vehicle_id,
            customer_id=principal.user_id,
            document_type=payload.document_type,
            storage_object_key=object_key,
            original_filename=safe_filename,
            content_type=payload.mime_type,
            file_size=payload.file_size_bytes,
            processing_status="upload_pending",
            verification_status="pending_review",
            expires_at=signed.expires_at,
        )
        self.db.add(doc)
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="vehicle.document_upload_initiated",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"document_type": payload.document_type},
        )
        await self.db.commit()

        return VehicleDocumentUploadUrlResponse(
            document_id=doc_id,
            upload_url=signed.upload_url,
            expires_at=signed.expires_at,
            max_size_bytes=self.settings.document_max_bytes,
            required_headers=signed.required_headers,
        )

    async def handle_local_doc_upload(
        self, *, doc_id: UUID, exp: int, sig: str, content_type: str, raw_bytes: bytes
    ) -> None:
        if not isinstance(self.storage, LocalDevDocumentStorage):
            raise AppError("UNSUPPORTED_STORAGE_MODE", "Direct upload proxy is disabled.", status.HTTP_404_NOT_FOUND)
        if int(datetime.now(UTC).timestamp()) > exp:
            raise AppError("UPLOAD_URL_EXPIRED", "Document upload URL expired.", status.HTTP_410_GONE)
        doc = (await self.db.execute(select(VehicleDocument).where(VehicleDocument.id == doc_id))).scalar_one_or_none()
        if doc is None or doc.deleted_at is not None:
            raise AppError("DOCUMENT_NOT_FOUND", "Upload session not found.", status.HTTP_404_NOT_FOUND)
        expected_payload = f"doc-up:{doc.id}:{doc.customer_id}:{doc.storage_object_key}:{self.settings.document_max_bytes}:{exp}"
        if not verify_doc_hmac(self.settings.document_signing_secret, expected_payload, sig):
            raise AppError("INVALID_UPLOAD_SIGNATURE", "Invalid upload signature.", status.HTTP_403_FORBIDDEN)
        if doc.processing_status != "upload_pending":
            raise AppError("UPLOAD_SESSION_CONSUMED", "Document upload already completed.", status.HTTP_409_CONFLICT)
        if len(raw_bytes) == 0 or len(raw_bytes) > self.settings.document_max_bytes:
            raise AppError("DOCUMENT_TOO_LARGE", "Document size out of bounds.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        if not content_type or content_type.split(";")[0].strip().lower() != doc.content_type:
            raise AppError("MIME_MISMATCH", "Content-Type does not match upload session.", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
        self.storage.write_quarantine_bytes(object_key=doc.storage_object_key, data=raw_bytes)

    async def complete_document_upload(
        self,
        principal: CurrentPrincipal,
        vehicle_id: UUID,
        payload: VehicleDocumentCompleteRequest,
        *,
        ip_hash: str | None = None,
    ) -> VehicleDocumentResponse:
        doc = await self.repo.get_vehicle_document(principal.user_id, vehicle_id, payload.document_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Vehicle document not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        if doc.processing_status != "upload_pending":
            raise AppError("UPLOAD_SESSION_CONSUMED", "Document upload already processed.", status.HTTP_409_CONFLICT)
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
            await self.storage.promote_to_verified(
                object_key=doc.storage_object_key, data=raw_bytes, mime_type=doc.content_type
            )
        except AppError:
            doc.processing_status = "rejected"
            await self.storage.delete_object(object_key=doc.storage_object_key)
            await self.db.commit()
            raise

        claim_res = await self.db.execute(
            update(VehicleDocument)
            .where(
                VehicleDocument.id == doc.id,
                VehicleDocument.customer_id == principal.user_id,
                VehicleDocument.processing_status == "upload_pending",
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
            raise AppError("UPLOAD_SESSION_CONSUMED", "Document upload already finalized.", status.HTTP_409_CONFLICT)

        # Updating a document does NOT verify ownership by itself; set to pending_verification if unverified
        vehicle = await self.repo.get_customer_vehicle(principal.user_id, vehicle_id)
        if vehicle and vehicle.verification_status in ("not_submitted", "unverified", "verification_unavailable"):
            vehicle.verification_status = "pending_verification"
            vehicle.verification_source = "document_uploaded"

        self.db.add(
            CustomerActivityEvent(
                customer_id=principal.user_id,
                event_type="document_uploaded",
                description=f"Uploaded {doc.document_type.replace('_', ' ')} for vehicle.",
                related_resource_type="vehicle",
                related_resource_id=vehicle_id,
                occurred_at=now,
            )
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="vehicle.document_uploaded",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"document_type": doc.document_type, "sha256": checksum[:16]},
        )
        await self.db.commit()
        await self.db.refresh(doc)
        return self._to_doc_response(doc)

    async def list_vehicle_documents(
        self, principal: CurrentPrincipal, vehicle_id: UUID
    ) -> list[VehicleDocumentResponse]:
        vehicle = await self.repo.get_customer_vehicle(principal.user_id, vehicle_id)
        if vehicle is None:
            raise AppError("VEHICLE_NOT_FOUND", "Vehicle not found.", status.HTTP_404_NOT_FOUND)
        docs = await self.repo.list_vehicle_documents(principal.user_id, vehicle_id)
        return [self._to_doc_response(d) for d in docs]

    async def get_document_download_url(
        self,
        principal: CurrentPrincipal,
        vehicle_id: UUID,
        doc_id: UUID,
        *,
        ip_hash: str | None = None,
    ) -> VehicleDocumentDownloadResponse:
        doc = await self.repo.get_vehicle_document(principal.user_id, vehicle_id, doc_id)
        if doc is None or doc.processing_status in ("upload_pending", "rejected", "deleted"):
            raise AppError("DOCUMENT_NOT_FOUND", "Available vehicle document not found.", status.HTTP_404_NOT_FOUND)

        signed = await self.storage.create_signed_download_url(
            customer_id=principal.user_id,
            doc_id=doc.id,
            object_key=doc.storage_object_key,
            ttl_seconds=self.settings.document_signed_url_ttl_seconds,
        )
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="document.download_url_issued",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"resource": "vehicle_document", "document_type": doc.document_type},
        )
        await self.db.commit()
        return VehicleDocumentDownloadResponse(
            document_id=doc.id,
            download_url=signed.download_url,
            expires_at=signed.expires_at,
            original_filename=doc.original_filename,
            content_type=doc.content_type,
        )

    async def delete_vehicle_document(
        self,
        principal: CurrentPrincipal,
        vehicle_id: UUID,
        doc_id: UUID,
        *,
        ip_hash: str | None = None,
    ) -> None:
        doc = await self.repo.get_vehicle_document(principal.user_id, vehicle_id, doc_id)
        if doc is None:
            raise AppError("DOCUMENT_NOT_FOUND", "Vehicle document not found.", status.HTTP_404_NOT_FOUND)
        if doc.retention_locked:
            raise AppError(
                "DOCUMENT_RETENTION_LOCKED",
                "This document is locked due to an active claim or verified policy obligation.",
                status.HTTP_409_CONFLICT,
            )

        now = datetime.now(UTC)
        old_key = doc.storage_object_key
        doc.processing_status = "deleted"
        doc.deleted_at = now
        await self.identity_repo.add_audit_event(
            user_id=principal.user_id,
            event_type="vehicle.document_deleted",
            outcome="success",
            ip_hash=ip_hash,
            safe_metadata={"document_type": doc.document_type},
        )
        await self.db.commit()
        try:
            await self.storage.delete_object(object_key=old_key)
        except Exception:  # noqa: BLE001
            logger.warning("vehicle_doc_storage_cleanup_failed", doc_id=str(doc.id))

    @staticmethod
    def _to_vehicle_response(v: Vehicle) -> VehicleResponse:
        return VehicleResponse(
            id=v.id,
            registration_number=v.registration_number,
            display_registration_number=v.display_registration_number or v.registration_number,
            registration_state=v.registration_state,
            make=v.make,
            model=v.model,
            variant=v.variant,
            manufacturing_year=v.manufacturing_year,
            fuel_type=v.fuel_type,
            vehicle_category=v.vehicle_category,
            body_type=v.body_type,
            engine_cc=v.engine_cc,
            transmission=v.transmission,
            odometer_km=v.odometer_km,
            usage_type=v.usage_type,
            purchase_date=v.purchase_date,
            estimated_value_paise=v.estimated_value_paise,
            vin_masked=v.vin_masked,
            has_chassis_ref=bool(v.chassis_hash),
            has_engine_ref=bool(v.engine_hash),
            vehicle_description=v.vehicle_description,
            vehicle_status=v.vehicle_status,
            verification_status=v.verification_status,
            verification_source=v.verification_source,
            ownership_declaration=v.ownership_declaration,
            archived_at=v.archived_at,
            created_at=v.created_at,
            updated_at=v.updated_at,
        )

    @staticmethod
    def _to_doc_response(d: VehicleDocument) -> VehicleDocumentResponse:
        return VehicleDocumentResponse(
            id=d.id,
            vehicle_id=d.vehicle_id,
            document_type=d.document_type,
            original_filename=d.original_filename,
            content_type=d.content_type,
            file_size=d.file_size,
            processing_status=d.processing_status,
            verification_status=d.verification_status,
            ocr_observed_fields=d.ocr_observed_fields_json,
            ocr_confidence=float(d.ocr_confidence) if d.ocr_confidence is not None else None,
            retention_locked=d.retention_locked,
            uploaded_at=d.uploaded_at,
            verified_at=d.verified_at,
            created_at=d.created_at,
        )

    @staticmethod
    def _to_policy_summary(p: Policy) -> VehiclePolicyLinkSummary:
        return VehiclePolicyLinkSummary(
            policy_id=p.id,
            masked_policy_number=p.policy_number_masked or mask_policy_number(p.policy_number),
            insurer_name=p.insurer_name,
            policy_type=p.policy_type,
            status=p.status,
            verification_status=p.verification_status,
            source_type=p.source_type,
            effective_from=p.effective_from,
            effective_to=p.effective_to,
        )

    @staticmethod
    def _to_verification_response(vr: VehicleVerificationRecord) -> VehicleVerificationRecordResponse:
        return VehicleVerificationRecordResponse(
            id=vr.id,
            vehicle_id=vr.vehicle_id,
            verification_source=vr.verification_source,
            provider_reference=vr.provider_reference,
            verification_status=vr.verification_status,
            failure_category=vr.failure_category,
            message=vr.message,
            requested_at=vr.requested_at,
            completed_at=vr.completed_at,
        )

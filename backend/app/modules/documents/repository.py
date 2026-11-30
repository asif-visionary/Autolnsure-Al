"""Customer-scoped Repository for Phase 5 Unified Documents, Jobs, OCR Results, Fields, Verifications & Checklists."""

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import (
    ClaimDocumentRequirement,
    Document,
    DocumentExtractedField,
    DocumentOCRResult,
    DocumentProcessingJob,
    DocumentVerificationResult,
)


class DocumentsRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_document(self, customer_id: UUID, doc_id: UUID) -> Document | None:
        return (
            await self.db.execute(
                select(Document).where(
                    Document.id == doc_id,
                    Document.customer_id == customer_id,
                    Document.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()

    async def get_document_by_id_internal(self, doc_id: UUID) -> Document | None:
        return (
            await self.db.execute(
                select(Document).where(Document.id == doc_id, Document.deleted_at.is_(None))
            )
        ).scalar_one_or_none()

    async def list_documents(
        self,
        customer_id: UUID,
        *,
        claim_id: UUID | None = None,
        vehicle_id: UUID | None = None,
        policy_id: UUID | None = None,
        document_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Document], int]:
        filters = [Document.customer_id == customer_id, Document.deleted_at.is_(None)]
        if claim_id is not None:
            filters.append(Document.claim_id == claim_id)
        if vehicle_id is not None:
            filters.append(Document.vehicle_id == vehicle_id)
        if policy_id is not None:
            filters.append(Document.policy_id == policy_id)
        if document_type is not None:
            filters.append(Document.document_type == document_type)

        total = int(
            (await self.db.execute(select(func.count(Document.id)).where(*filters))).scalar_one()
        )
        rows = list(
            (
                await self.db.execute(
                    select(Document)
                    .where(*filters)
                    .order_by(Document.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return rows, total

    async def verify_linked_entities(
        self,
        customer_id: UUID,
        *,
        claim_id: UUID | None,
        vehicle_id: UUID | None,
        policy_id: UUID | None,
    ) -> tuple[Claim | None, Vehicle | None, Policy | None]:
        claim: Claim | None = None
        vehicle: Vehicle | None = None
        policy: Policy | None = None
        if claim_id is not None:
            claim = (
                await self.db.execute(
                    select(Claim).where(Claim.id == claim_id, Claim.customer_id == customer_id)
                )
            ).scalar_one_or_none()
        if vehicle_id is not None:
            vehicle = (
                await self.db.execute(
                    select(Vehicle).where(
                        Vehicle.id == vehicle_id,
                        Vehicle.customer_id == customer_id,
                        Vehicle.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
        if policy_id is not None:
            policy = (
                await self.db.execute(
                    select(Policy).where(Policy.id == policy_id, Policy.customer_id == customer_id)
                )
            ).scalar_one_or_none()
        return claim, vehicle, policy

    async def find_duplicate_hash(
        self, customer_id: UUID, file_hash: str, exclude_doc_id: UUID
    ) -> Document | None:
        return (
            await self.db.execute(
                select(Document).where(
                    Document.customer_id == customer_id,
                    Document.file_hash == file_hash,
                    Document.id != exclude_doc_id,
                    Document.deleted_at.is_(None),
                )
            )
        ).scalars().first()

    async def get_job(self, customer_id: UUID, job_id: UUID) -> DocumentProcessingJob | None:
        return (
            await self.db.execute(
                select(DocumentProcessingJob).where(
                    DocumentProcessingJob.id == job_id,
                    DocumentProcessingJob.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

    async def get_latest_job_for_doc(
        self, customer_id: UUID, doc_id: UUID
    ) -> DocumentProcessingJob | None:
        return (
            await self.db.execute(
                select(DocumentProcessingJob)
                .where(
                    DocumentProcessingJob.document_id == doc_id,
                    DocumentProcessingJob.customer_id == customer_id,
                )
                .order_by(DocumentProcessingJob.queued_at.desc())
            )
        ).scalars().first()

    async def get_latest_ocr_result(
        self, customer_id: UUID, doc_id: UUID
    ) -> DocumentOCRResult | None:
        return (
            await self.db.execute(
                select(DocumentOCRResult)
                .where(
                    DocumentOCRResult.document_id == doc_id,
                    DocumentOCRResult.customer_id == customer_id,
                )
                .order_by(DocumentOCRResult.created_at.desc())
            )
        ).scalars().first()

    async def list_extracted_fields(
        self, customer_id: UUID, doc_id: UUID
    ) -> list[DocumentExtractedField]:
        return list(
            (
                await self.db.execute(
                    select(DocumentExtractedField)
                    .where(
                        DocumentExtractedField.document_id == doc_id,
                        DocumentExtractedField.customer_id == customer_id,
                    )
                    .order_by(DocumentExtractedField.page_number.asc(), DocumentExtractedField.field_name.asc())
                )
            )
            .scalars()
            .all()
        )

    async def replace_extracted_fields(
        self, customer_id: UUID, doc_id: UUID, new_fields: list[DocumentExtractedField]
    ) -> None:
        await self.db.execute(
            delete(DocumentExtractedField).where(
                DocumentExtractedField.document_id == doc_id,
                DocumentExtractedField.customer_id == customer_id,
            )
        )
        for fld in new_fields:
            self.db.add(fld)

    async def list_verification_results(
        self, customer_id: UUID, doc_id: UUID
    ) -> list[DocumentVerificationResult]:
        return list(
            (
                await self.db.execute(
                    select(DocumentVerificationResult)
                    .where(
                        DocumentVerificationResult.document_id == doc_id,
                        DocumentVerificationResult.customer_id == customer_id,
                    )
                    .order_by(DocumentVerificationResult.created_at.desc())
                )
            )
            .scalars()
            .all()
        )

    async def list_claim_requirements(
        self, customer_id: UUID, claim_id: UUID
    ) -> list[ClaimDocumentRequirement]:
        return list(
            (
                await self.db.execute(
                    select(ClaimDocumentRequirement)
                    .where(
                        ClaimDocumentRequirement.claim_id == claim_id,
                        ClaimDocumentRequirement.customer_id == customer_id,
                    )
                    .order_by(ClaimDocumentRequirement.required.desc(), ClaimDocumentRequirement.requirement_type.asc())
                )
            )
            .scalars()
            .all()
        )

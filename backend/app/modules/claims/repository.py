"""Customer-scoped Phase 4 Claims, Drafts, Damages, Documents, Timeline, Info Requests, Assessments & Settlements queries."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claims.models import (
    ClaimAssessment,
    ClaimCorrectionRequest,
    ClaimDamageDetail,
    ClaimDecision,
    ClaimDocument,
    ClaimEvent,
    ClaimInformationRequest,
    ClaimInformationResponse,
    ClaimSettlement,
)
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.insurance.models import PolicyVehicleAssociation


class ClaimsRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def verify_vehicle_policy_ownership(
        self, customer_id: UUID, vehicle_id: UUID, policy_id: UUID
    ) -> tuple[Vehicle, Policy, bool] | None:
        vehicle = (
            await self.db.execute(
                select(Vehicle).where(
                    Vehicle.id == vehicle_id,
                    Vehicle.customer_id == customer_id,
                    Vehicle.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if vehicle is None:
            return None

        policy = (
            await self.db.execute(
                select(Policy).where(
                    Policy.id == policy_id,
                    Policy.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()
        if policy is None:
            return None

        associated = policy.vehicle_id == vehicle_id
        if not associated:
            assoc = (
                await self.db.execute(
                    select(PolicyVehicleAssociation).where(
                        PolicyVehicleAssociation.customer_id == customer_id,
                        PolicyVehicleAssociation.vehicle_id == vehicle_id,
                        PolicyVehicleAssociation.policy_id == policy_id,
                    )
                )
            ).scalar_one_or_none()
            associated = assoc is not None
        return vehicle, policy, associated

    async def list_claims(
        self,
        customer_id: UUID,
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
    ) -> tuple[list[tuple[Claim, Vehicle, Policy]], int]:
        filters = [
            Claim.customer_id == customer_id,
            Vehicle.customer_id == customer_id,
            Policy.customer_id == customer_id,
        ]
        if only_drafts:
            filters.append(Claim.customer_status == "draft")
        elif not include_drafts:
            filters.append(Claim.customer_status != "draft")

        if status_filter:
            filters.append(Claim.customer_status == status_filter)
        if vehicle_id:
            filters.append(Claim.vehicle_id == vehicle_id)
        if date_from:
            filters.append(Claim.accident_at >= date_from)
        if date_to:
            filters.append(Claim.accident_at <= date_to)
        if search:
            q = f"%{search.strip()}%"
            filters.append(
                or_(
                    Claim.claim_number.ilike(q),
                    Claim.insurer_claim_reference.ilike(q),
                    Claim.accident_location_address.ilike(q),
                    Vehicle.registration_number.ilike(q),
                )
            )

        total = int(
            (
                await self.db.execute(
                    select(func.count(Claim.id))
                    .join(Vehicle, Claim.vehicle_id == Vehicle.id)
                    .join(Policy, Claim.policy_id == Policy.id)
                    .where(*filters)
                )
            ).scalar_one()
        )

        order_col: Any = Claim.updated_at.desc()
        if sort == "created_at":
            order_col = Claim.created_at.asc()
        elif sort == "-created_at":
            order_col = Claim.created_at.desc()
        elif sort == "-accident_at":
            order_col = Claim.accident_at.desc()

        stmt = (
            select(Claim, Vehicle, Policy)
            .join(Vehicle, Claim.vehicle_id == Vehicle.id)
            .join(Policy, Claim.policy_id == Policy.id)
            .where(*filters)
            .order_by(order_col)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = [(r[0], r[1], r[2]) for r in (await self.db.execute(stmt)).all()]
        return rows, total

    async def get_customer_claim(
        self, customer_id: UUID, claim_id: UUID
    ) -> tuple[Claim, Vehicle, Policy] | None:
        row = (
            await self.db.execute(
                select(Claim, Vehicle, Policy)
                .join(Vehicle, Claim.vehicle_id == Vehicle.id)
                .join(Policy, Claim.policy_id == Policy.id)
                .where(
                    Claim.id == claim_id,
                    Claim.customer_id == customer_id,
                    Vehicle.customer_id == customer_id,
                    Policy.customer_id == customer_id,
                )
            )
        ).one_or_none()
        if row is None:
            return None
        return row[0], row[1], row[2]

    async def list_damages(self, customer_id: UUID, claim_id: UUID) -> list[ClaimDamageDetail]:
        stmt = select(ClaimDamageDetail).where(
            ClaimDamageDetail.claim_id == claim_id,
            ClaimDamageDetail.customer_id == customer_id,
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_documents(self, customer_id: UUID, claim_id: UUID) -> list[ClaimDocument]:
        stmt = (
            select(ClaimDocument)
            .where(
                ClaimDocument.claim_id == claim_id,
                ClaimDocument.customer_id == customer_id,
                ClaimDocument.deleted_at.is_(None),
            )
            .order_by(ClaimDocument.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_document(
        self, customer_id: UUID, claim_id: UUID, doc_id: UUID
    ) -> ClaimDocument | None:
        return (
            await self.db.execute(
                select(ClaimDocument).where(
                    ClaimDocument.id == doc_id,
                    ClaimDocument.claim_id == claim_id,
                    ClaimDocument.customer_id == customer_id,
                    ClaimDocument.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()

    async def list_customer_visible_events(
        self, customer_id: UUID, claim_id: UUID
    ) -> list[ClaimEvent]:
        stmt = (
            select(ClaimEvent)
            .where(
                ClaimEvent.claim_id == claim_id,
                ClaimEvent.customer_id == customer_id,
                ClaimEvent.is_customer_visible.is_(True),
            )
            .order_by(ClaimEvent.created_at.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def count_open_info_requests(self, customer_id: UUID, claim_id: UUID) -> int:
        return int(
            (
                await self.db.execute(
                    select(func.count(ClaimInformationRequest.id)).where(
                        ClaimInformationRequest.claim_id == claim_id,
                        ClaimInformationRequest.customer_id == customer_id,
                        ClaimInformationRequest.status.in_(
                            ("open", "in_progress", "additional_information_requested")
                        ),
                    )
                )
            ).scalar_one()
        )

    async def batch_count_open_info_requests(
        self, customer_id: UUID, claim_ids: list[UUID]
    ) -> dict[UUID, int]:
        """Return {claim_id: open_info_request_count} for a batch of claim IDs in one query."""
        if not claim_ids:
            return {}
        rows = (
            await self.db.execute(
                select(ClaimInformationRequest.claim_id, func.count(ClaimInformationRequest.id))
                .where(
                    ClaimInformationRequest.claim_id.in_(claim_ids),
                    ClaimInformationRequest.customer_id == customer_id,
                    ClaimInformationRequest.status.in_(
                        ("open", "in_progress", "additional_information_requested")
                    ),
                )
                .group_by(ClaimInformationRequest.claim_id)
            )
        ).all()
        result: dict[UUID, int] = {cid: 0 for cid in claim_ids}
        for cid, cnt in rows:
            result[cid] = int(cnt)
        return result

    async def list_info_requests(
        self, customer_id: UUID, claim_id: UUID
    ) -> list[ClaimInformationRequest]:
        stmt = (
            select(ClaimInformationRequest)
            .where(
                ClaimInformationRequest.claim_id == claim_id,
                ClaimInformationRequest.customer_id == customer_id,
            )
            .order_by(ClaimInformationRequest.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_info_request(
        self, customer_id: UUID, claim_id: UUID, request_id: UUID
    ) -> ClaimInformationRequest | None:
        return (
            await self.db.execute(
                select(ClaimInformationRequest).where(
                    ClaimInformationRequest.id == request_id,
                    ClaimInformationRequest.claim_id == claim_id,
                    ClaimInformationRequest.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

    async def list_info_responses(
        self, customer_id: UUID, request_id: UUID
    ) -> list[ClaimInformationResponse]:
        stmt = (
            select(ClaimInformationResponse)
            .where(
                ClaimInformationResponse.request_id == request_id,
                ClaimInformationResponse.customer_id == customer_id,
            )
            .order_by(ClaimInformationResponse.submission_version.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def batch_list_info_responses(
        self, customer_id: UUID, request_ids: list[UUID]
    ) -> dict[UUID, list[ClaimInformationResponse]]:
        """Return {request_id: [responses]} for a batch of request IDs in one query."""
        if not request_ids:
            return {}
        stmt = (
            select(ClaimInformationResponse)
            .where(
                ClaimInformationResponse.request_id.in_(request_ids),
                ClaimInformationResponse.customer_id == customer_id,
            )
            .order_by(ClaimInformationResponse.submission_version.asc())
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        result: dict[UUID, list[ClaimInformationResponse]] = {rid: [] for rid in request_ids}
        for r in rows:
            result[r.request_id].append(r)
        return result

    async def list_assessments(self, customer_id: UUID, claim_id: UUID) -> list[ClaimAssessment]:
        stmt = (
            select(ClaimAssessment)
            .where(
                ClaimAssessment.claim_id == claim_id,
                ClaimAssessment.customer_id == customer_id,
                ClaimAssessment.is_customer_visible.is_(True),
            )
            .order_by(ClaimAssessment.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_decisions(self, customer_id: UUID, claim_id: UUID) -> list[ClaimDecision]:
        stmt = (
            select(ClaimDecision)
            .where(
                ClaimDecision.claim_id == claim_id,
                ClaimDecision.customer_id == customer_id,
            )
            .order_by(ClaimDecision.decision_date.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_settlements(self, customer_id: UUID, claim_id: UUID) -> list[ClaimSettlement]:
        stmt = (
            select(ClaimSettlement)
            .where(
                ClaimSettlement.claim_id == claim_id,
                ClaimSettlement.customer_id == customer_id,
            )
            .order_by(ClaimSettlement.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_corrections(
        self, customer_id: UUID, claim_id: UUID
    ) -> list[ClaimCorrectionRequest]:
        stmt = (
            select(ClaimCorrectionRequest)
            .where(
                ClaimCorrectionRequest.claim_id == claim_id,
                ClaimCorrectionRequest.customer_id == customer_id,
            )
            .order_by(ClaimCorrectionRequest.requested_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

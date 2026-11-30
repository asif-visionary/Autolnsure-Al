"""Customer-scoped Policy, Coverage, Document, Workflow, Quote & Proposal queries."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Policy, Vehicle
from app.modules.insurance.models import (
    InsuranceProposal,
    InsuranceQuote,
    PolicyAddon,
    PolicyCancellationRequest,
    PolicyChangeRequest,
    PolicyCoverage,
    PolicyDocument,
    PolicyExclusion,
    PolicyVehicleAssociation,
    RenewalRequest,
)


class PolicyRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_policies(
        self,
        customer_id: UUID,
        *,
        status_filter: str | None = None,
        verification_filter: str | None = None,
        policy_type: str | None = None,
        vehicle_id: UUID | None = None,
        search: str | None = None,
        start_from: datetime | None = None,
        expiry_to: datetime | None = None,
        sort: str = "-created_at",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Policy, Vehicle]], int]:
        filters = [Policy.customer_id == customer_id, Vehicle.customer_id == customer_id]
        if status_filter:
            filters.append(Policy.status == status_filter)
        if verification_filter:
            filters.append(Policy.verification_status == verification_filter)
        if policy_type:
            filters.append(Policy.policy_type == policy_type)
        if vehicle_id:
            assoc_pol_subq = select(PolicyVehicleAssociation.policy_id).where(
                PolicyVehicleAssociation.customer_id == customer_id,
                PolicyVehicleAssociation.vehicle_id == vehicle_id,
            )
            filters.append(or_(Policy.vehicle_id == vehicle_id, Policy.id.in_(assoc_pol_subq)))
        if start_from:
            filters.append(Policy.effective_from >= start_from)
        if expiry_to:
            filters.append(Policy.effective_to <= expiry_to)
        if search:
            q = f"%{search.strip()}%"
            filters.append(
                or_(
                    Policy.insurer_name.ilike(q),
                    Policy.product_name.ilike(q),
                    Policy.policy_number_masked.ilike(q),
                    Vehicle.registration_number.ilike(q),
                )
            )

        total = int(
            (
                await self.db.execute(
                    select(func.count(Policy.id))
                    .join(Vehicle, Policy.vehicle_id == Vehicle.id)
                    .where(*filters)
                )
            ).scalar_one()
        )

        order_col: Any = Policy.created_at.desc()
        if sort == "effective_to":
            order_col = Policy.effective_to.asc()
        elif sort == "-effective_to":
            order_col = Policy.effective_to.desc()
        elif sort == "created_at":
            order_col = Policy.created_at.asc()

        stmt = (
            select(Policy, Vehicle)
            .join(Vehicle, Policy.vehicle_id == Vehicle.id)
            .where(*filters)
            .order_by(order_col)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = [(r[0], r[1]) for r in (await self.db.execute(stmt)).all()]
        return rows, total

    async def get_customer_policy(
        self, customer_id: UUID, policy_id: UUID
    ) -> tuple[Policy, Vehicle] | None:
        row = (
            await self.db.execute(
                select(Policy, Vehicle)
                .join(Vehicle, Policy.vehicle_id == Vehicle.id)
                .where(
                    Policy.id == policy_id,
                    Policy.customer_id == customer_id,
                    Vehicle.customer_id == customer_id,
                )
            )
        ).one_or_none()
        if row is None:
            return None
        return row[0], row[1]

    async def get_policy_coverages_addons_exclusions(
        self, customer_id: UUID, policy_id: UUID
    ) -> tuple[list[PolicyCoverage], list[PolicyAddon], list[PolicyExclusion]]:
        covs = list(
            (
                await self.db.execute(
                    select(PolicyCoverage).where(
                        PolicyCoverage.policy_id == policy_id,
                        PolicyCoverage.customer_id == customer_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        addons = list(
            (
                await self.db.execute(
                    select(PolicyAddon).where(
                        PolicyAddon.policy_id == policy_id,
                        PolicyAddon.customer_id == customer_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        excls = list(
            (
                await self.db.execute(
                    select(PolicyExclusion).where(
                        PolicyExclusion.policy_id == policy_id,
                        PolicyExclusion.customer_id == customer_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        return covs, addons, excls

    async def list_policy_documents(
        self, customer_id: UUID, policy_id: UUID
    ) -> list[PolicyDocument]:
        stmt = (
            select(PolicyDocument)
            .where(
                PolicyDocument.policy_id == policy_id,
                PolicyDocument.customer_id == customer_id,
            )
            .order_by(PolicyDocument.version.desc(), PolicyDocument.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_policy_document(
        self, customer_id: UUID, policy_id: UUID, document_id: UUID
    ) -> PolicyDocument | None:
        return (
            await self.db.execute(
                select(PolicyDocument).where(
                    PolicyDocument.id == document_id,
                    PolicyDocument.policy_id == policy_id,
                    PolicyDocument.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

    async def list_renewal_requests(self, customer_id: UUID) -> list[RenewalRequest]:
        stmt = (
            select(RenewalRequest)
            .where(RenewalRequest.customer_id == customer_id)
            .order_by(RenewalRequest.requested_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_renewal_request(
        self, customer_id: UUID, request_id: UUID
    ) -> RenewalRequest | None:
        return (
            await self.db.execute(
                select(RenewalRequest).where(
                    RenewalRequest.id == request_id,
                    RenewalRequest.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

    async def list_change_requests(
        self, customer_id: UUID, policy_id: UUID
    ) -> list[PolicyChangeRequest]:
        stmt = (
            select(PolicyChangeRequest)
            .where(
                PolicyChangeRequest.customer_id == customer_id,
                PolicyChangeRequest.policy_id == policy_id,
            )
            .order_by(PolicyChangeRequest.requested_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_change_request(
        self, customer_id: UUID, request_id: UUID
    ) -> PolicyChangeRequest | None:
        return (
            await self.db.execute(
                select(PolicyChangeRequest).where(
                    PolicyChangeRequest.id == request_id,
                    PolicyChangeRequest.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

    async def list_cancellation_requests(
        self, customer_id: UUID, policy_id: UUID
    ) -> list[PolicyCancellationRequest]:
        stmt = (
            select(PolicyCancellationRequest)
            .where(
                PolicyCancellationRequest.customer_id == customer_id,
                PolicyCancellationRequest.policy_id == policy_id,
            )
            .order_by(PolicyCancellationRequest.requested_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_cancellation_request(
        self, customer_id: UUID, request_id: UUID
    ) -> PolicyCancellationRequest | None:
        return (
            await self.db.execute(
                select(PolicyCancellationRequest).where(
                    PolicyCancellationRequest.id == request_id,
                    PolicyCancellationRequest.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

    async def list_quotes(self, customer_id: UUID) -> list[InsuranceQuote]:
        stmt = (
            select(InsuranceQuote)
            .where(InsuranceQuote.customer_id == customer_id)
            .order_by(InsuranceQuote.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_quote(self, customer_id: UUID, quote_id: UUID) -> InsuranceQuote | None:
        return (
            await self.db.execute(
                select(InsuranceQuote).where(
                    InsuranceQuote.id == quote_id,
                    InsuranceQuote.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

    async def get_quotes_by_ids(
        self, customer_id: UUID, quote_ids: list[UUID]
    ) -> list[InsuranceQuote]:
        stmt = select(InsuranceQuote).where(
            InsuranceQuote.customer_id == customer_id,
            InsuranceQuote.id.in_(quote_ids),
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_proposal(
        self, customer_id: UUID, proposal_id: UUID
    ) -> InsuranceProposal | None:
        return (
            await self.db.execute(
                select(InsuranceProposal).where(
                    InsuranceProposal.id == proposal_id,
                    InsuranceProposal.customer_id == customer_id,
                )
            )
        ).scalar_one_or_none()

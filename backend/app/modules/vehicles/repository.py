"""Customer-scoped Vehicle, Document, and Verification database queries."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.insurance.models import (
    PolicyVehicleAssociation,
    VehicleDocument,
    VehicleVerificationRecord,
)


class VehicleRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_vehicles(
        self,
        customer_id: UUID,
        *,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Vehicle], int]:
        filters = [Vehicle.customer_id == customer_id]
        if not include_archived:
            filters.append(Vehicle.deleted_at.is_(None))
            filters.append(Vehicle.vehicle_status != "archived")

        total = int(
            (await self.db.execute(select(func.count(Vehicle.id)).where(*filters))).scalar_one()
        )
        stmt = (
            select(Vehicle)
            .where(*filters)
            .order_by(Vehicle.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def get_customer_vehicle(
        self, customer_id: UUID, vehicle_id: UUID, *, include_archived: bool = True
    ) -> Vehicle | None:
        filters = [Vehicle.id == vehicle_id, Vehicle.customer_id == customer_id]
        if not include_archived:
            filters.append(Vehicle.deleted_at.is_(None))
        return (await self.db.execute(select(Vehicle).where(*filters))).scalar_one_or_none()

    async def find_active_by_registration(self, normalized_reg: str) -> Vehicle | None:
        return (
            await self.db.execute(
                select(Vehicle).where(
                    Vehicle.registration_number == normalized_reg,
                    Vehicle.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()

    async def find_active_by_chassis_hash(self, chassis_hash: str) -> Vehicle | None:
        return (
            await self.db.execute(
                select(Vehicle).where(
                    Vehicle.chassis_hash == chassis_hash,
                    Vehicle.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()

    async def has_retention_obligations(self, customer_id: UUID, vehicle_id: UUID) -> tuple[bool, str | None]:
        claim_count = int(
            (
                await self.db.execute(
                    select(func.count(Claim.id)).where(
                        Claim.customer_id == customer_id,
                        Claim.vehicle_id == vehicle_id,
                    )
                )
            ).scalar_one()
        )
        if claim_count > 0:
            return True, "Vehicles linked to existing or historical claims cannot be archived."

        assoc_policy_subq = select(PolicyVehicleAssociation.policy_id).where(
            PolicyVehicleAssociation.customer_id == customer_id,
            PolicyVehicleAssociation.vehicle_id == vehicle_id,
            PolicyVehicleAssociation.association_status == "active",
        )
        active_policy_count = int(
            (
                await self.db.execute(
                    select(func.count(Policy.id)).where(
                        Policy.customer_id == customer_id,
                        (Policy.vehicle_id == vehicle_id) | (Policy.id.in_(assoc_policy_subq)),
                        Policy.status.in_(
                            ("active", "expiring_soon", "pending_activation", "cancellation_pending")
                        ),
                        Policy.cancelled_at.is_(None),
                    )
                )
            ).scalar_one()
        )
        if active_policy_count > 0:
            return True, "Vehicles with active or in-progress insurance policies cannot be archived."
        return False, None

    async def list_vehicle_documents(
        self, customer_id: UUID, vehicle_id: UUID
    ) -> list[VehicleDocument]:
        stmt = (
            select(VehicleDocument)
            .where(
                VehicleDocument.customer_id == customer_id,
                VehicleDocument.vehicle_id == vehicle_id,
                VehicleDocument.deleted_at.is_(None),
            )
            .order_by(VehicleDocument.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_vehicle_document(
        self, customer_id: UUID, vehicle_id: UUID, doc_id: UUID
    ) -> VehicleDocument | None:
        return (
            await self.db.execute(
                select(VehicleDocument).where(
                    VehicleDocument.id == doc_id,
                    VehicleDocument.vehicle_id == vehicle_id,
                    VehicleDocument.customer_id == customer_id,
                    VehicleDocument.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()

    async def list_vehicle_policies(
        self, customer_id: UUID, vehicle_id: UUID
    ) -> list[Policy]:
        # Support both direct Policy.vehicle_id and PolicyVehicleAssociation history
        assoc_ids_subq = (
            select(PolicyVehicleAssociation.policy_id)
            .where(
                PolicyVehicleAssociation.customer_id == customer_id,
                PolicyVehicleAssociation.vehicle_id == vehicle_id,
            )
        )
        stmt = (
            select(Policy)
            .where(
                Policy.customer_id == customer_id,
                (Policy.vehicle_id == vehicle_id) | (Policy.id.in_(assoc_ids_subq)),
            )
            .order_by(Policy.effective_from.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_verification_records(
        self, customer_id: UUID, vehicle_id: UUID
    ) -> list[VehicleVerificationRecord]:
        stmt = (
            select(VehicleVerificationRecord)
            .where(
                VehicleVerificationRecord.customer_id == customer_id,
                VehicleVerificationRecord.vehicle_id == vehicle_id,
            )
            .order_by(VehicleVerificationRecord.requested_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

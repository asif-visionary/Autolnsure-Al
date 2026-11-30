"""Database aggregation & cursor-paginated queries scoped strictly by customer_id."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import (
    Claim,
    CustomerActivityEvent,
    Notification,
    Policy,
    Vehicle,
)
from app.modules.dashboard.status_mappings import (
    ACTIVE_POLICY_STATUSES,
    AUTHORIZED_POLICY_SOURCES,
    CUSTOMER_VISIBLE_ACTIVITY_TYPES,
    EXCLUDED_VEHICLE_VERIFICATION_STATUSES,
    PENDING_CUSTOMER_CLAIM_STATUSES,
)
from app.modules.identity.models import PolicyLinkRequest


@dataclass(frozen=True)
class AggregatedCounts:
    active_policy_count: int
    vehicle_count: int
    total_claim_count: int
    pending_claim_count: int
    policy_link_request_count: int
    verified_policy_link_count: int


@dataclass(frozen=True)
class PolicyWithVehicleRow:
    policy: Policy
    vehicle_make: str
    vehicle_model: str
    vehicle_year: int
    vehicle_reg: str


class DashboardRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_aggregated_statistics(
        self, customer_id: UUID, now_utc: datetime
    ) -> AggregatedCounts:
        """Compute all 6 dashboard counts in a single SQL round-trip without loading rows."""
        active_policy_subq = (
            select(func.count(Policy.id))
            .where(
                Policy.customer_id == customer_id,
                Policy.source_type.in_(tuple(AUTHORIZED_POLICY_SOURCES)),
                Policy.status.in_(tuple(ACTIVE_POLICY_STATUSES)),
                Policy.cancelled_at.is_(None),
                Policy.replaced_by_policy_id.is_(None),
                Policy.effective_from <= now_utc,
                Policy.effective_to.is_not(None),
                Policy.effective_to >= now_utc,
            )
            .scalar_subquery()
        )

        vehicle_subq = (
            select(func.count(func.distinct(Vehicle.id)))
            .where(
                Vehicle.customer_id == customer_id,
                Vehicle.deleted_at.is_(None),
                Vehicle.verification_status.notin_(tuple(EXCLUDED_VEHICLE_VERIFICATION_STATUSES)),
            )
            .scalar_subquery()
        )

        total_claim_subq = (
            select(func.count(Claim.id))
            .where(
                Claim.customer_id == customer_id,
                Claim.customer_status != "draft",
            )
            .scalar_subquery()
        )

        pending_claim_subq = (
            select(func.count(Claim.id))
            .where(
                Claim.customer_id == customer_id,
                Claim.customer_status.in_(tuple(PENDING_CUSTOMER_CLAIM_STATUSES)),
            )
            .scalar_subquery()
        )

        link_total_subq = (
            select(func.count(PolicyLinkRequest.id))
            .where(PolicyLinkRequest.user_id == customer_id)
            .scalar_subquery()
        )

        link_verified_subq = (
            select(func.count(PolicyLinkRequest.id))
            .where(
                PolicyLinkRequest.user_id == customer_id,
                PolicyLinkRequest.verification_status == "verified",
            )
            .scalar_subquery()
        )

        stmt = select(
            active_policy_subq.label("active_policy_count"),
            vehicle_subq.label("vehicle_count"),
            total_claim_subq.label("total_claim_count"),
            pending_claim_subq.label("pending_claim_count"),
            link_total_subq.label("policy_link_request_count"),
            link_verified_subq.label("verified_policy_link_count"),
        )
        row = (await self.db.execute(stmt)).one()
        return AggregatedCounts(
            active_policy_count=int(row.active_policy_count or 0),
            vehicle_count=int(row.vehicle_count or 0),
            total_claim_count=int(row.total_claim_count or 0),
            pending_claim_count=int(row.pending_claim_count or 0),
            policy_link_request_count=int(row.policy_link_request_count or 0),
            verified_policy_link_count=int(row.verified_policy_link_count or 0),
        )

    async def list_customer_policies_with_vehicles(
        self, customer_id: UUID, *, limit: int = 50
    ) -> list[PolicyWithVehicleRow]:
        """Single joined query prioritizing active/expiring policies ahead of historical expired ones."""
        stmt = (
            select(
                Policy,
                Vehicle.make,
                Vehicle.model,
                Vehicle.manufacturing_year,
                Vehicle.registration_number,
            )
            .join(Vehicle, Policy.vehicle_id == Vehicle.id)
            .where(
                Policy.customer_id == customer_id,
                Vehicle.customer_id == customer_id,
                Vehicle.deleted_at.is_(None),
            )
            .order_by(
                case(
                    (Policy.status.in_(tuple(ACTIVE_POLICY_STATUSES)), 0),
                    (Policy.status == "pending_verification", 1),
                    else_=2,
                ),
                case((Policy.effective_to.is_(None), 1), else_=0),
                Policy.effective_to.asc(),
                Policy.created_at.desc(),
            )
            .limit(limit)
        )
        rows = (await self.db.execute(stmt)).all()
        return [
            PolicyWithVehicleRow(
                policy=r[0],
                vehicle_make=r[1],
                vehicle_model=r[2],
                vehicle_year=int(r[3]),
                vehicle_reg=r[4],
            )
            for r in rows
        ]

    async def list_activities(
        self,
        customer_id: UUID,
        *,
        limit: int = 10,
        cursor_occurred_at: datetime | None = None,
        cursor_id: UUID | None = None,
        event_type: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> tuple[list[CustomerActivityEvent], bool]:
        stmt = select(CustomerActivityEvent).where(
            CustomerActivityEvent.customer_id == customer_id,
            CustomerActivityEvent.event_type.in_(tuple(CUSTOMER_VISIBLE_ACTIVITY_TYPES)),
        )
        if event_type:
            stmt = stmt.where(CustomerActivityEvent.event_type == event_type)
        if date_from:
            stmt = stmt.where(CustomerActivityEvent.occurred_at >= date_from)
        if date_to:
            stmt = stmt.where(CustomerActivityEvent.occurred_at <= date_to)
        if cursor_occurred_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    CustomerActivityEvent.occurred_at < cursor_occurred_at,
                    and_(
                        CustomerActivityEvent.occurred_at == cursor_occurred_at,
                        CustomerActivityEvent.id < cursor_id,
                    ),
                )
            )

        stmt = stmt.order_by(
            CustomerActivityEvent.occurred_at.desc(), CustomerActivityEvent.id.desc()
        ).limit(limit + 1)

        items = list((await self.db.execute(stmt)).scalars().all())
        has_more = len(items) > limit
        return items[:limit], has_more

    async def get_notifications_preview(
        self, customer_id: UUID, *, now_utc: datetime, limit: int = 5
    ) -> tuple[int, list[Notification]]:
        base_filter = (
            Notification.customer_id == customer_id,
            Notification.channel == "in_app",
            or_(Notification.expires_at.is_(None), Notification.expires_at > now_utc),
        )
        unread_count = (
            await self.db.execute(
                select(func.count(Notification.id)).where(
                    *base_filter,
                    Notification.read_at.is_(None),
                )
            )
        ).scalar_one()

        stmt = (
            select(Notification)
            .where(*base_filter)
            .order_by(
                case((Notification.read_at.is_(None), 0), else_=1),
                Notification.created_at.desc(),
            )
            .limit(limit)
        )
        items = list((await self.db.execute(stmt)).scalars().all())
        return int(unread_count or 0), items

    async def mark_notification_read(
        self, customer_id: UUID, notification_id: UUID, *, now_utc: datetime
    ) -> tuple[Notification | None, int]:
        notif = (
            await self.db.execute(
                select(Notification).where(
                    Notification.id == notification_id,
                    Notification.customer_id == customer_id,
                    Notification.channel == "in_app",
                )
            )
        ).scalar_one_or_none()
        if notif is None:
            return None, 0

        if notif.read_at is None:
            notif.read_at = now_utc
            await self.db.commit()
            await self.db.refresh(notif)

        unread_count = (
            await self.db.execute(
                select(func.count(Notification.id)).where(
                    Notification.customer_id == customer_id,
                    Notification.channel == "in_app",
                    Notification.read_at.is_(None),
                    or_(Notification.expires_at.is_(None), Notification.expires_at > now_utc),
                )
            )
        ).scalar_one()
        return notif, int(unread_count or 0)

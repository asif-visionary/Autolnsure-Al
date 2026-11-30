"""Async repository for Phase 6 payment tables with strict customer ownership scoping."""

from typing import Any
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dashboard.models import CustomerActivityEvent, Notification, Policy, Vehicle
from app.modules.insurance.models import InsuranceQuote, RenewalRequest
from app.modules.payments.models import (
    Payment,
    PaymentAttempt,
    PaymentAuditEvent,
    PaymentOrder,
    PaymentReceipt,
    PaymentWebhookEvent,
    PremiumObligation,
    Refund,
)


class PaymentsRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_customer_policies_with_vehicles(
        self, customer_id: UUID
    ) -> list[tuple[Policy, Vehicle]]:
        stmt = (
            select(Policy, Vehicle)
            .join(Vehicle, Policy.vehicle_id == Vehicle.id)
            .where(Policy.customer_id == customer_id)
            .order_by(desc(Policy.created_at))
        )
        rows = (await self.db.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows]

    async def get_policy_for_customer(
        self, customer_id: UUID, policy_id: UUID
    ) -> tuple[Policy, Vehicle] | None:
        stmt = (
            select(Policy, Vehicle)
            .join(Vehicle, Policy.vehicle_id == Vehicle.id)
            .where(Policy.id == policy_id, Policy.customer_id == customer_id)
        )
        row = (await self.db.execute(stmt)).first()
        return (row[0], row[1]) if row else None

    async def get_renewal_for_customer(
        self, customer_id: UUID, renewal_id: UUID
    ) -> RenewalRequest | None:
        stmt = select(RenewalRequest).where(
            RenewalRequest.id == renewal_id,
            RenewalRequest.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_quote_for_customer(
        self, customer_id: UUID, quote_id: UUID
    ) -> InsuranceQuote | None:
        stmt = select(InsuranceQuote).where(
            InsuranceQuote.id == quote_id,
            InsuranceQuote.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_latest_quote_for_vehicle(
        self, customer_id: UUID, vehicle_id: UUID, quote_reference: str | None = None
    ) -> InsuranceQuote | None:
        stmt = select(InsuranceQuote).where(
            InsuranceQuote.customer_id == customer_id,
            InsuranceQuote.vehicle_id == vehicle_id,
        )
        if quote_reference:
            stmt = stmt.where(InsuranceQuote.provider_quote_reference == quote_reference)
        stmt = stmt.order_by(desc(InsuranceQuote.created_at)).limit(1)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_obligations_for_customer(self, customer_id: UUID) -> list[PremiumObligation]:
        stmt = (
            select(PremiumObligation)
            .where(PremiumObligation.customer_id == customer_id)
            .order_by(desc(PremiumObligation.created_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_obligation_for_customer(
        self, customer_id: UUID, obligation_id: UUID
    ) -> PremiumObligation | None:
        stmt = select(PremiumObligation).where(
            PremiumObligation.id == obligation_id,
            PremiumObligation.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_active_obligation_for_policy(
        self, customer_id: UUID, policy_id: UUID, obligation_type: str
    ) -> PremiumObligation | None:
        stmt = (
            select(PremiumObligation)
            .where(
                PremiumObligation.customer_id == customer_id,
                PremiumObligation.policy_id == policy_id,
                PremiumObligation.obligation_type == obligation_type,
                PremiumObligation.status.in_(("unpaid", "payment_pending", "failed", "overdue", "paid")),
            )
            .order_by(desc(PremiumObligation.created_at))
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_obligation_for_renewal(
        self, customer_id: UUID, renewal_id: UUID
    ) -> PremiumObligation | None:
        stmt = (
            select(PremiumObligation)
            .where(
                PremiumObligation.customer_id == customer_id,
                PremiumObligation.renewal_request_id == renewal_id,
            )
            .order_by(desc(PremiumObligation.created_at))
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_obligation_by_id_internal(self, obligation_id: UUID) -> PremiumObligation | None:
        stmt = select(PremiumObligation).where(PremiumObligation.id == obligation_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_order_by_idempotency(
        self, customer_id: UUID, idempotency_reference: str
    ) -> PaymentOrder | None:
        stmt = select(PaymentOrder).where(
            PaymentOrder.customer_id == customer_id,
            PaymentOrder.idempotency_reference == idempotency_reference,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_latest_order_for_obligation(
        self, customer_id: UUID, obligation_id: UUID
    ) -> PaymentOrder | None:
        stmt = (
            select(PaymentOrder)
            .where(
                PaymentOrder.customer_id == customer_id,
                PaymentOrder.premium_obligation_id == obligation_id,
            )
            .order_by(desc(PaymentOrder.created_at))
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_order_for_customer(
        self, customer_id: UUID, order_id: UUID
    ) -> PaymentOrder | None:
        stmt = select(PaymentOrder).where(
            PaymentOrder.id == order_id,
            PaymentOrder.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_order_by_gateway_id_internal(self, gateway_order_id: str) -> PaymentOrder | None:
        stmt = select(PaymentOrder).where(PaymentOrder.gateway_order_id == gateway_order_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_attempts_for_order(self, order_id: UUID) -> list[PaymentAttempt]:
        stmt = (
            select(PaymentAttempt)
            .where(PaymentAttempt.payment_order_id == order_id)
            .order_by(PaymentAttempt.attempt_number.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_payment_by_gateway_id_internal(self, gateway_payment_id: str) -> Payment | None:
        stmt = select(Payment).where(Payment.gateway_payment_id == gateway_payment_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_payment_for_customer(self, customer_id: UUID, payment_id: UUID) -> Payment | None:
        stmt = select(Payment).where(
            Payment.id == payment_id,
            Payment.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_payment_by_id_internal(self, payment_id: UUID) -> Payment | None:
        stmt = select(Payment).where(Payment.id == payment_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_payment_by_id_locked(self, payment_id: UUID) -> Payment | None:
        """P6-AUD-01: Fetch payment row with SELECT FOR UPDATE to serialise concurrent refund requests."""
        stmt = select(Payment).where(Payment.id == payment_id).with_for_update()
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_latest_payment_for_obligation(
        self, customer_id: UUID, obligation_id: UUID
    ) -> Payment | None:
        stmt = (
            select(Payment)
            .where(
                Payment.customer_id == customer_id,
                Payment.premium_obligation_id == obligation_id,
            )
            .order_by(desc(Payment.created_at))
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_payments_for_customer(
        self,
        *,
        customer_id: UUID,
        status_filter: str | None = None,
        policy_id: UUID | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Payment], int]:
        stmt = select(Payment).where(Payment.customer_id == customer_id)
        if status_filter:
            stmt = stmt.where(Payment.payment_status == status_filter)
        if policy_id:
            stmt = stmt.join(
                PremiumObligation, Payment.premium_obligation_id == PremiumObligation.id
            ).where(PremiumObligation.policy_id == policy_id)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(Payment.gateway_payment_id.ilike(like))
        total_stmt = select(func.count()).select_from(stmt.subquery())
        total = int((await self.db.execute(total_stmt)).scalar_one() or 0)
        rows = (
            await self.db.execute(
                stmt.order_by(desc(Payment.created_at))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()
        return list(rows), total

    async def get_webhook_event(
        self, gateway: str, gateway_event_id: str
    ) -> PaymentWebhookEvent | None:
        stmt = select(PaymentWebhookEvent).where(
            PaymentWebhookEvent.gateway == gateway,
            PaymentWebhookEvent.gateway_event_id == gateway_event_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_refunds_for_payment(self, customer_id: UUID, payment_id: UUID) -> list[Refund]:
        stmt = (
            select(Refund)
            .where(Refund.customer_id == customer_id, Refund.payment_id == payment_id)
            .order_by(desc(Refund.requested_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_refund_for_customer(self, customer_id: UUID, refund_id: UUID) -> Refund | None:
        stmt = select(Refund).where(Refund.id == refund_id, Refund.customer_id == customer_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_refund_by_id_internal(self, refund_id: UUID) -> Refund | None:
        stmt = select(Refund).where(Refund.id == refund_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_refund_by_id_locked(self, refund_id: UUID) -> Refund | None:
        """P6-AUD-06: Fetch refund row with SELECT FOR UPDATE to serialise concurrent approval calls."""
        stmt = select(Refund).where(Refund.id == refund_id).with_for_update()
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_refund_by_gateway_id_internal(self, gateway_refund_id: str) -> Refund | None:
        stmt = select(Refund).where(Refund.gateway_refund_id == gateway_refund_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_refund_by_idempotency(
        self, customer_id: UUID, idempotency_reference: str
    ) -> Refund | None:
        stmt = select(Refund).where(
            Refund.customer_id == customer_id,
            Refund.idempotency_reference == idempotency_reference,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def sum_committed_refunds_for_payment(self, payment_id: UUID) -> int:
        stmt = select(func.coalesce(func.sum(Refund.requested_amount_paise), 0)).where(
            Refund.payment_id == payment_id,
            Refund.refund_status.in_(("requested", "approved", "refund_pending", "processing", "completed")),
        )
        return int((await self.db.execute(stmt)).scalar_one() or 0)

    async def get_receipt_by_payment(self, payment_id: UUID) -> PaymentReceipt | None:
        stmt = select(PaymentReceipt).where(PaymentReceipt.payment_id == payment_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_audit_events_for_payment(
        self, customer_id: UUID, payment_id: UUID, order_id: UUID
    ) -> list[PaymentAuditEvent]:
        stmt = (
            select(PaymentAuditEvent)
            .where(
                PaymentAuditEvent.customer_id == customer_id,
                (PaymentAuditEvent.payment_id == payment_id)
                | (PaymentAuditEvent.payment_order_id == order_id),
            )
            .order_by(PaymentAuditEvent.created_at.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_unresolved_orders(self) -> list[PaymentOrder]:
        stmt = (
            select(PaymentOrder)
            .where(
                PaymentOrder.order_status.in_(
                    ("order_created", "checkout_initiated", "payment_pending", "verification_pending", "payment_authorized")
                )
            )
            .order_by(PaymentOrder.created_at.asc())
            .limit(100)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    def add_audit_event(
        self,
        *,
        customer_id: UUID,
        event_type: str,
        actor_type: str,
        actor_id: str | None = None,
        payment_order_id: UUID | None = None,
        payment_id: UUID | None = None,
        refund_id: UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> PaymentAuditEvent:
        ev = PaymentAuditEvent(
            customer_id=customer_id,
            payment_order_id=payment_order_id,
            payment_id=payment_id,
            refund_id=refund_id,
            event_type=event_type,
            actor_type=actor_type,
            actor_id=actor_id,
            details_json=details or {},
        )
        self.db.add(ev)
        return ev

    async def add_notification_safe(
        self,
        *,
        customer_id: UUID,
        notification_type: str,
        title: str,
        body: str,
        dedup_key: str,
        related_resource_id: UUID | None = None,
    ) -> None:
        existing = (
            await self.db.execute(
                select(Notification.id).where(
                    Notification.customer_id == customer_id,
                    Notification.channel == "in_app",
                    Notification.dedup_key == dedup_key,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return
        self.db.add(
            Notification(
                customer_id=customer_id,
                event_type=notification_type,
                channel="in_app",
                title=title,
                body=body,
                delivery_status="delivered",
                dedup_key=dedup_key,
            )
        )
        self.db.add(
            CustomerActivityEvent(
                customer_id=customer_id,
                event_type=notification_type,
                description=title,
                related_resource_type="payment",
                related_resource_id=related_resource_id,
                dedup_key=dedup_key,
            )
        )

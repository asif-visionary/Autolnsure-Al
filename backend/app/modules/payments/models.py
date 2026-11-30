"""Phase 6 SQLAlchemy ORM models: obligations, orders, attempts, payments, webhooks, refunds, receipts & audit."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PremiumObligation(Base):
    """Authoritative server-derived premium amount due for a policy, renewal, or quote."""

    __tablename__ = "premium_obligations"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_premium_obligations_positive_amount"),
        CheckConstraint("base_premium_paise >= 0", name="ck_premium_obligations_base_nonneg"),
        CheckConstraint("tax_paise >= 0", name="ck_premium_obligations_tax_nonneg"),
        CheckConstraint("discount_paise >= 0", name="ck_premium_obligations_discount_nonneg"),
        CheckConstraint(
            "obligation_type IN ('policy_premium', 'renewal_premium', 'endorsement_premium', 'quote_proposal')",
            name="ck_premium_obligations_type",
        ),
        CheckConstraint(
            "status IN ('unpaid', 'payment_pending', 'paid', 'failed', 'overdue', 'waived', 'cancelled')",
            name="ck_premium_obligations_status",
        ),
        Index("ix_premium_obligations_customer_status", "customer_id", "status", "created_at"),
        Index("ix_premium_obligations_policy", "policy_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    policy_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="RESTRICT"),
        nullable=True,
    )
    renewal_request_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("renewal_requests.id", ondelete="SET NULL"),
        nullable=True,
    )
    quote_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("insurance_quotes.id", ondelete="SET NULL"),
        nullable=True,
    )
    obligation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    base_premium_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tax_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    discount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="unpaid")
    source_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PaymentOrder(Base):
    """Gateway payment order bound to an authoritative PremiumObligation."""

    __tablename__ = "payment_orders"
    __table_args__ = (
        UniqueConstraint("gateway_order_id", name="uq_payment_orders_gateway_order_id"),
        UniqueConstraint(
            "customer_id",
            "idempotency_reference",
            name="uq_payment_orders_customer_idempotency",
        ),
        CheckConstraint("amount_paise > 0", name="ck_payment_orders_positive_amount"),
        Index("ix_payment_orders_obligation_status", "premium_obligation_id", "order_status"),
        Index("ix_payment_orders_customer_created", "customer_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    premium_obligation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("premium_obligations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    gateway: Mapped[str] = mapped_column(String(32), nullable=False, default="razorpay")
    gateway_order_id: Mapped[str] = mapped_column(String(128), nullable=False)
    receipt_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    order_status: Mapped[str] = mapped_column(String(32), nullable=False, default="order_created")
    idempotency_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PaymentAttempt(Base):
    """Individual checkout/gateway payment attempt linked to a PaymentOrder."""

    __tablename__ = "payment_attempts"
    __table_args__ = (
        Index("ix_payment_attempts_order", "payment_order_id", "attempt_number"),
        Index("ix_payment_attempts_customer", "customer_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    payment_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payment_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    gateway_payment_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payment_method_category: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    attempt_status: Mapped[str] = mapped_column(String(32), nullable=False, default="checkout_initiated")
    failure_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Payment(Base):
    """Authoritative verified payment record (never stores card numbers, CVVs, or UPI PINs)."""

    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("gateway_payment_id", name="uq_payments_gateway_payment_id"),
        CheckConstraint("amount_paise > 0", name="ck_payments_positive_amount"),
        CheckConstraint("refunded_amount_paise >= 0", name="ck_payments_refunded_nonneg"),
        CheckConstraint(
            "refunded_amount_paise <= amount_paise",
            name="ck_payments_refunded_lte_amount",
        ),
        Index("ix_payments_customer_status", "customer_id", "payment_status", "created_at"),
        Index("ix_payments_obligation", "premium_obligation_id", "payment_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    premium_obligation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("premium_obligations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    payment_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payment_orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    gateway_payment_id: Mapped[str] = mapped_column(String(128), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    refunded_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    payment_status: Mapped[str] = mapped_column(String(32), nullable=False)
    payment_method_category: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    merchant_settlement_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provider_metadata_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PaymentWebhookEvent(Base):
    """Durable webhook inbox with unique gateway_event_id deduplication (no customer access)."""

    __tablename__ = "payment_webhook_events"
    __table_args__ = (
        UniqueConstraint("gateway", "gateway_event_id", name="uq_payment_webhook_gateway_event"),
        Index("ix_payment_webhook_status", "processing_status", "received_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    gateway: Mapped[str] = mapped_column(String(32), nullable=False, default="razorpay")
    gateway_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_verification_status: Mapped[str] = mapped_column(String(24), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="received")
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    safe_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    safe_failure_category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Refund(Base):
    """Controlled refund request & gateway refund execution record."""

    __tablename__ = "refunds"
    __table_args__ = (
        UniqueConstraint("gateway_refund_id", name="uq_refunds_gateway_refund_id"),
        UniqueConstraint("customer_id", "idempotency_reference", name="uq_refunds_customer_idem"),
        CheckConstraint("requested_amount_paise > 0", name="ck_refunds_positive_amount"),
        Index("ix_refunds_payment_status", "payment_id", "refund_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    gateway_refund_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    requested_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    refund_status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested")
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    authorized_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    idempotency_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    safe_failure_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PaymentReceipt(Base):
    """Verified payment receipt record (distinct from insurer tax invoice)."""

    __tablename__ = "payment_receipts"
    __table_args__ = (
        UniqueConstraint("payment_id", name="uq_payment_receipts_payment_id"),
        UniqueConstraint("receipt_number", name="uq_payment_receipts_number"),
        Index("ix_payment_receipts_customer", "customer_id", "generated_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    receipt_number: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_object_key: Mapped[str] = mapped_column(Text, nullable=False)
    document_type: Mapped[str] = mapped_column(String(32), nullable=False, default="payment_receipt")
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PaymentAuditEvent(Base):
    """Append-only financial audit trail."""

    __tablename__ = "payment_audit_events"
    __table_args__ = (
        Index("ix_payment_audit_customer_time", "customer_id", "created_at"),
        Index("ix_payment_audit_order", "payment_order_id", "created_at"),
        Index("ix_payment_audit_payment", "payment_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    payment_order_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payment_orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    payment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", ondelete="SET NULL"),
        nullable=True,
    )
    refund_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("refunds.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

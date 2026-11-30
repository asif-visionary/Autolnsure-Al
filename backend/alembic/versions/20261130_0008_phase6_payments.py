"""Phase 6: Payment Gateway, Premium Obligations, Orders, Attempts, Webhooks, Refunds, Receipts & Audit Tables + RLS.

Revision ID: 20261130_0008
Revises: 20261130_0007
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0008"
down_revision: str | None = "20261130_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "premium_obligations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("renewal_request_id", sa.Uuid(as_uuid=True), sa.ForeignKey("renewal_requests.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quote_id", sa.Uuid(as_uuid=True), sa.ForeignKey("insurance_quotes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("obligation_type", sa.String(32), nullable=False),
        sa.Column("base_premium_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("discount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(32), nullable=False, server_default="unpaid"),
        sa.Column("source_reference", sa.String(128), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount_paise > 0", name="ck_premium_obligations_positive_amount"),
        sa.CheckConstraint("base_premium_paise >= 0", name="ck_premium_obligations_base_nonneg"),
        sa.CheckConstraint("tax_paise >= 0", name="ck_premium_obligations_tax_nonneg"),
        sa.CheckConstraint("discount_paise >= 0", name="ck_premium_obligations_discount_nonneg"),
        sa.CheckConstraint(
            "obligation_type IN ('policy_premium', 'renewal_premium', 'endorsement_premium', 'quote_proposal')",
            name="ck_premium_obligations_type",
        ),
        sa.CheckConstraint(
            "status IN ('unpaid', 'payment_pending', 'paid', 'failed', 'overdue', 'waived', 'cancelled')",
            name="ck_premium_obligations_status",
        ),
    )
    op.create_index("ix_premium_obligations_customer_status", "premium_obligations", ["customer_id", "status", "created_at"])
    op.create_index("ix_premium_obligations_policy", "premium_obligations", ["policy_id", "status"])

    op.create_table(
        "payment_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("premium_obligation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("premium_obligations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("gateway", sa.String(32), nullable=False, server_default="razorpay"),
        sa.Column("gateway_order_id", sa.String(128), nullable=False),
        sa.Column("receipt_ref", sa.String(64), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("order_status", sa.String(32), nullable=False, server_default="order_created"),
        sa.Column("idempotency_reference", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("gateway_order_id", name="uq_payment_orders_gateway_order_id"),
        sa.UniqueConstraint("customer_id", "idempotency_reference", name="uq_payment_orders_customer_idempotency"),
        sa.CheckConstraint("amount_paise > 0", name="ck_payment_orders_positive_amount"),
    )
    op.create_index("ix_payment_orders_obligation_status", "payment_orders", ["premium_obligation_id", "order_status"])
    op.create_index("ix_payment_orders_customer_created", "payment_orders", ["customer_id", "created_at"])

    op.create_table(
        "payment_attempts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("payment_order_id", sa.Uuid(as_uuid=True), sa.ForeignKey("payment_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("gateway_payment_id", sa.String(128), nullable=True),
        sa.Column("payment_method_category", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("attempt_status", sa.String(32), nullable=False, server_default="checkout_initiated"),
        sa.Column("failure_category", sa.String(64), nullable=True),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_payment_attempts_order", "payment_attempts", ["payment_order_id", "attempt_number"])
    op.create_index("ix_payment_attempts_customer", "payment_attempts", ["customer_id", "created_at"])

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("premium_obligation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("premium_obligations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_order_id", sa.Uuid(as_uuid=True), sa.ForeignKey("payment_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("gateway_payment_id", sa.String(128), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("refunded_amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("payment_status", sa.String(32), nullable=False),
        sa.Column("payment_method_category", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("merchant_settlement_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provider_metadata_reference", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("gateway_payment_id", name="uq_payments_gateway_payment_id"),
        sa.CheckConstraint("amount_paise > 0", name="ck_payments_positive_amount"),
        sa.CheckConstraint("refunded_amount_paise >= 0", name="ck_payments_refunded_nonneg"),
        sa.CheckConstraint("refunded_amount_paise <= amount_paise", name="ck_payments_refunded_lte_amount"),
    )
    op.create_index("ix_payments_customer_status", "payments", ["customer_id", "payment_status", "created_at"])
    op.create_index("ix_payments_obligation", "payments", ["premium_obligation_id", "payment_status"])

    op.create_table(
        "payment_webhook_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("gateway", sa.String(32), nullable=False, server_default="razorpay"),
        sa.Column("gateway_event_id", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("signature_verification_status", sa.String(24), nullable=False),
        sa.Column("processing_status", sa.String(24), nullable=False, server_default="received"),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("safe_summary_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("safe_failure_category", sa.String(128), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("gateway", "gateway_event_id", name="uq_payment_webhook_gateway_event"),
    )
    op.create_index("ix_payment_webhook_status", "payment_webhook_events", ["processing_status", "received_at"])

    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_id", sa.Uuid(as_uuid=True), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("gateway_refund_id", sa.String(128), nullable=True),
        sa.Column("requested_amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("refund_status", sa.String(32), nullable=False, server_default="requested"),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("authorized_by", sa.String(128), nullable=True),
        sa.Column("idempotency_reference", sa.String(128), nullable=False),
        sa.Column("safe_failure_reason", sa.String(255), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("gateway_refund_id", name="uq_refunds_gateway_refund_id"),
        sa.UniqueConstraint("customer_id", "idempotency_reference", name="uq_refunds_customer_idem"),
        sa.CheckConstraint("requested_amount_paise > 0", name="ck_refunds_positive_amount"),
    )
    op.create_index("ix_refunds_payment_status", "refunds", ["payment_id", "refund_status"])

    op.create_table(
        "payment_receipts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("payment_id", sa.Uuid(as_uuid=True), sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("receipt_number", sa.String(64), nullable=False),
        sa.Column("storage_object_key", sa.Text(), nullable=False),
        sa.Column("document_type", sa.String(32), nullable=False, server_default="payment_receipt"),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("payment_id", name="uq_payment_receipts_payment_id"),
        sa.UniqueConstraint("receipt_number", name="uq_payment_receipts_number"),
    )
    op.create_index("ix_payment_receipts_customer", "payment_receipts", ["customer_id", "generated_at"])

    op.create_table(
        "payment_audit_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_order_id", sa.Uuid(as_uuid=True), sa.ForeignKey("payment_orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("payment_id", sa.Uuid(as_uuid=True), sa.ForeignKey("payments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("refund_id", sa.Uuid(as_uuid=True), sa.ForeignKey("refunds.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("actor_type", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=True),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_payment_audit_customer_time", "payment_audit_events", ["customer_id", "created_at"])
    op.create_index("ix_payment_audit_order", "payment_audit_events", ["payment_order_id", "created_at"])
    op.create_index("ix_payment_audit_payment", "payment_audit_events", ["payment_id", "created_at"])

    if _is_postgres():
        customer_tables = (
            "premium_obligations",
            "payment_orders",
            "payment_attempts",
            "payments",
            "refunds",
            "payment_receipts",
            "payment_audit_events",
        )
        for tbl in customer_tables:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"REVOKE ALL ON {tbl} FROM PUBLIC, anon, authenticated;")
            op.execute(f"GRANT SELECT ON {tbl} TO authenticated;")
            op.execute(
                f"CREATE POLICY {tbl}_select_own ON {tbl} "
                f"FOR SELECT TO authenticated USING (customer_id = auth.uid());"
            )

        op.execute("ALTER TABLE payment_webhook_events ENABLE ROW LEVEL SECURITY;")
        op.execute("REVOKE ALL ON payment_webhook_events FROM PUBLIC, anon, authenticated;")


def downgrade() -> None:
    for tbl in (
        "payment_audit_events",
        "payment_receipts",
        "refunds",
        "payment_webhook_events",
        "payments",
        "payment_attempts",
        "payment_orders",
        "premium_obligations",
    ):
        op.drop_table(tbl)

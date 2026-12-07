"""Add finance settlement instructions, beneficiaries, payout attempts, and reconciliation tables.

Revision ID: 20261207_0025
Revises: 20261207_0024
Create Date: 2026-12-07 01:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20261207_0025"
down_revision = "20261207_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "beneficiary_payment_destinations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("beneficiary_reference", sa.String(length=48), nullable=False, unique=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("insurance_type", sa.String(length=16), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("destination_type", sa.String(length=24), nullable=False),
        sa.Column("account_holder_name", sa.String(length=160), nullable=False),
        sa.Column("masked_account_number", sa.String(length=32), nullable=False),
        sa.Column("bank_code_or_ifsc", sa.String(length=24), nullable=False),
        sa.Column("provider_beneficiary_token", sa.String(length=128), nullable=True),
        sa.Column("supporting_doc_reference", sa.String(length=128), nullable=True),
        sa.Column("verification_status", sa.String(length=28), nullable=False, server_default="PENDING"),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("verified_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_beneficiary_dest_claim", "beneficiary_payment_destinations", ["claim_id", "verification_status"])

    op.create_table(
        "finance_settlement_instructions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("settlement_reference", sa.String(length=48), nullable=False, unique=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("claim_reference", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("insurance_type", sa.String(length=16), nullable=False),
        sa.Column("decision_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("decision_reference", sa.String(length=64), nullable=True),
        sa.Column("beneficiary_id", sa.Uuid(as_uuid=True), sa.ForeignKey("beneficiary_payment_destinations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("settlement_type", sa.String(length=32), nullable=False),
        sa.Column("authorised_amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("gross_amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("deductible_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("adjustments_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("net_payable_paise", sa.BigInteger(), nullable=False),
        sa.Column("paid_amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column("breakdown_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("payment_provider", sa.String(length=32), nullable=False, server_default="razorpayx_sandbox"),
        sa.Column("settlement_status", sa.String(length=28), nullable=False, server_default="DRAFT"),
        sa.Column("hold_reason", sa.Text(), nullable=True),
        sa.Column("prepared_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("approved_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("rejected_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_fin_settlement_claim", "finance_settlement_instructions", ["claim_id", "settlement_status"])
    op.create_index("ix_fin_settlement_status_created", "finance_settlement_instructions", ["settlement_status", "created_at"])

    op.create_table(
        "finance_payment_attempts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("payment_reference", sa.String(length=48), nullable=False, unique=True),
        sa.Column("settlement_id", sa.Uuid(as_uuid=True), sa.ForeignKey("finance_settlement_instructions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False, unique=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_reference", sa.String(length=128), nullable=True),
        sa.Column("utr_reference", sa.String(length=128), nullable=True),
        sa.Column("requested_amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column("attempt_status", sa.String(length=24), nullable=False, server_default="INITIATED"),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column("safe_failure_reason", sa.Text(), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("initiated_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("initiated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_fin_pay_attempt_settlement", "finance_payment_attempts", ["settlement_id", "initiated_at"])
    op.create_index("ix_fin_pay_attempt_provider_ref", "finance_payment_attempts", ["provider_reference"])

    op.create_table(
        "finance_webhook_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False, unique=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("provider_reference", sa.String(length=128), nullable=True),
        sa.Column("signature_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("processing_status", sa.String(length=32), nullable=False, server_default="processed"),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "finance_reconciliation_batches",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("batch_reference", sa.String(length=48), nullable=False, unique=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("source_type", sa.String(length=24), nullable=False),
        sa.Column("source_period", sa.String(length=64), nullable=False),
        sa.Column("statement_checksum", sa.String(length=64), nullable=False),
        sa.Column("total_source_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_matched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_unmatched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_discrepancies", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_duplicates", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reconciliation_status", sa.String(length=36), nullable=False, server_default="CREATED"),
        sa.Column("imported_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "finance_reconciliation_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), sa.ForeignKey("finance_reconciliation_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_attempt_id", sa.Uuid(as_uuid=True), sa.ForeignKey("finance_payment_attempts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("settlement_id", sa.Uuid(as_uuid=True), sa.ForeignKey("finance_settlement_instructions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("external_reference", sa.String(length=128), nullable=False),
        sa.Column("utr_reference", sa.String(length=128), nullable=True),
        sa.Column("external_amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("external_currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column("external_status", sa.String(length=32), nullable=False),
        sa.Column("external_date", sa.String(length=32), nullable=True),
        sa.Column("match_status", sa.String(length=36), nullable=False, server_default="UNMATCHED"),
        sa.Column("discrepancy_reason", sa.Text(), nullable=True),
        sa.Column("resolved_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_fin_recon_item_batch_status", "finance_reconciliation_items", ["batch_id", "match_status"])

    op.create_table(
        "finance_audit_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("entity_type", sa.String(length=48), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("previous_state", sa.String(length=48), nullable=True),
        sa.Column("new_state", sa.String(length=48), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_fin_audit_entity", "finance_audit_events", ["entity_type", "entity_id", "occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_fin_audit_entity", table_name="finance_audit_events")
    op.drop_table("finance_audit_events")
    op.drop_index("ix_fin_recon_item_batch_status", table_name="finance_reconciliation_items")
    op.drop_table("finance_reconciliation_items")
    op.drop_table("finance_reconciliation_batches")
    op.drop_table("finance_webhook_events")
    op.drop_index("ix_fin_pay_attempt_provider_ref", table_name="finance_payment_attempts")
    op.drop_index("ix_fin_pay_attempt_settlement", table_name="finance_payment_attempts")
    op.drop_table("finance_payment_attempts")
    op.drop_index("ix_fin_settlement_status_created", table_name="finance_settlement_instructions")
    op.drop_index("ix_fin_settlement_claim", table_name="finance_settlement_instructions")
    op.drop_table("finance_settlement_instructions")
    op.drop_index("ix_beneficiary_dest_claim", table_name="beneficiary_payment_destinations")
    op.drop_table("beneficiary_payment_destinations")

"""Motor Authorised Claim Decisions, Evidence, Append-Only Audit Events, Approvals & Insurer Records.

Revision ID: 20261206_0022
Revises: 20261206_0021
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0022"
down_revision: str | None = "20261206_0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "motor_claim_decisions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("decision_reference", sa.String(48), nullable=False, unique=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_assessments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reviewer_role", sa.String(64), nullable=False),
        sa.Column("decision_type", sa.String(36), nullable=False, server_default="DEFERRED_OR_PENDING"),
        sa.Column("decision_status", sa.String(36), nullable=False, server_default="DRAFT"),
        sa.Column("decision_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("decision_justification", sa.Text(), nullable=False, server_default=""),
        sa.Column("rejection_reason_category", sa.String(64), nullable=True),
        sa.Column("policy_clause_reference", sa.String(255), nullable=True),
        sa.Column("customer_facing_explanation", sa.Text(), nullable=True),
        sa.Column("approved_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("deductible_paise", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("authority_reference", sa.String(128), nullable=True),
        sa.Column("decision_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "previous_decision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_decisions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_dec_claim_ver", "motor_claim_decisions", ["claim_id", "decision_version"])
    op.create_index("ix_motor_dec_reviewer_status", "motor_claim_decisions", ["reviewer_user_id", "decision_status"])

    op.create_table(
        "motor_claim_decision_evidence",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "decision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_decisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("evidence_category", sa.String(64), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "assessment_evidence_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_assessment_evidence.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("fraud_investigation_reference", sa.String(64), nullable=True),
        sa.Column("policy_document_reference", sa.String(128), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("added_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_dec_evidence_dec", "motor_claim_decision_evidence", ["decision_id", "created_at"])

    op.create_table(
        "motor_claim_decision_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "decision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_decisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("previous_status", sa.String(36), nullable=True),
        sa.Column("new_status", sa.String(36), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_dec_events_dec_created", "motor_claim_decision_events", ["decision_id", "created_at"])
    op.create_index("ix_motor_dec_events_claim_created", "motor_claim_decision_events", ["claim_id", "created_at"])

    op.create_table(
        "motor_claim_decision_approvals",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "decision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_decisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("approver_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("approval_status", sa.String(24), nullable=False),
        sa.Column("approval_reason", sa.Text(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_dec_approvals_dec", "motor_claim_decision_approvals", ["decision_id", "created_at"])

    op.create_table(
        "insurer_decision_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "internal_decision_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_decisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("insurer_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("insurer_decision_status", sa.String(48), nullable=False, server_default="REFERRED_PENDING_RESPONSE"),
        sa.Column("insurer_response_reference", sa.String(128), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_insurer_dec_claim", "insurer_decision_records", ["claim_id", "created_at"])

    if _is_postgres():
        for tbl in (
            "motor_claim_decisions",
            "motor_claim_decision_evidence",
            "motor_claim_decision_events",
            "motor_claim_decision_approvals",
            "insurer_decision_records",
        ):
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("insurer_decision_records")
    op.drop_table("motor_claim_decision_approvals")
    op.drop_table("motor_claim_decision_events")
    op.drop_table("motor_claim_decision_evidence")
    op.drop_table("motor_claim_decisions")

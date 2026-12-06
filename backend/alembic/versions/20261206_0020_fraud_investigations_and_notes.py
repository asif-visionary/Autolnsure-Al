"""Fraud Analyst Investigations, Immutable Notes, Evidence, Events & Outcomes tables.

Revision ID: 20261206_0020
Revises: 20261206_0019
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0020"
down_revision: str | None = "20261206_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "motor_fraud_investigations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("investigation_reference", sa.String(48), nullable=False, unique=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "fraud_assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_fraud_assessments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assigned_analyst_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("investigation_priority", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("investigation_status", sa.String(36), nullable=False, server_default="NEW"),
        sa.Column("assignment_status", sa.String(16), nullable=False, server_default="UNASSIGNED"),
        sa.Column("trigger_type", sa.String(48), nullable=False, server_default="ml_high_risk"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_motor_fraud_inv_claim", "motor_fraud_investigations", ["claim_id", "created_at"])
    op.create_index(
        "ix_motor_fraud_inv_analyst_status",
        "motor_fraud_investigations",
        ["assigned_analyst_id", "investigation_status"],
    )

    op.create_table(
        "fraud_investigation_notes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "investigation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_fraud_investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("author_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("note_category", sa.String(64), nullable=False),
        sa.Column("investigation_summary", sa.Text(), nullable=False),
        sa.Column("observations", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence_reviewed", sa.Text(), nullable=False, server_default=""),
        sa.Column("identified_inconsistencies", sa.Text(), nullable=False, server_default=""),
        sa.Column("potential_risk_indicators", sa.Text(), nullable=False, server_default=""),
        sa.Column("supporting_document_refs_json", sa.JSON(), nullable=False),
        sa.Column("additional_evidence_required", sa.Text(), nullable=False, server_default=""),
        sa.Column("recommended_next_action", sa.Text(), nullable=False, server_default=""),
        sa.Column("note_status", sa.String(16), nullable=False, server_default="submitted"),
        sa.Column(
            "parent_note_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("fraud_investigation_notes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_ai_assisted_draft", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_fraud_inv_notes_inv_created", "fraud_investigation_notes", ["investigation_id", "created_at"])

    op.create_table(
        "fraud_investigation_evidence",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "investigation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_fraud_investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "document_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("evidence_category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("source_reference", sa.String(255), nullable=False, server_default=""),
        sa.Column("added_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_fraud_inv_evidence_inv", "fraud_investigation_evidence", ["investigation_id", "created_at"])

    op.create_table(
        "fraud_investigation_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "investigation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_fraud_investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("previous_status", sa.String(36), nullable=True),
        sa.Column("new_status", sa.String(36), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_fraud_inv_events_inv_created", "fraud_investigation_events", ["investigation_id", "created_at"])

    op.create_table(
        "fraud_investigation_outcomes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "investigation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_fraud_investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("analyst_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("outcome_type", sa.String(64), nullable=False),
        sa.Column("outcome_summary", sa.Text(), nullable=False),
        sa.Column(
            "final_note_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("fraud_investigation_notes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_fraud_inv_outcomes_inv", "fraud_investigation_outcomes", ["investigation_id", "submitted_at"])

    if _is_postgres():
        for tbl in (
            "motor_fraud_investigations",
            "fraud_investigation_notes",
            "fraud_investigation_evidence",
            "fraud_investigation_events",
            "fraud_investigation_outcomes",
        ):
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("fraud_investigation_outcomes")
    op.drop_table("fraud_investigation_events")
    op.drop_table("fraud_investigation_evidence")
    op.drop_table("fraud_investigation_notes")
    op.drop_table("motor_fraud_investigations")

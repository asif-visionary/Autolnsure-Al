"""Motor Claims Officer Assessment, Section Reviews, Evidence, Events & Amendments tables.

Revision ID: 20261206_0021
Revises: 20261206_0020
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0021"
down_revision: str | None = "20261206_0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "motor_claim_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("assessment_reference", sa.String(48), nullable=False, unique=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "author_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "assigned_staff_assignment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_assignments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("assessment_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("review_category", sa.String(64), nullable=False, server_default="standard_motor_review"),
        sa.Column("assessment_status", sa.String(36), nullable=False, server_default="DRAFT"),
        sa.Column("assessment_outcome", sa.String(48), nullable=False, server_default="ASSESSMENT_INCOMPLETE"),
        sa.Column("assessment_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("key_findings", sa.Text(), nullable=False, server_default=""),
        sa.Column("supporting_evidence_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("unresolved_issues", sa.Text(), nullable=False, server_default=""),
        sa.Column("missing_information", sa.Text(), nullable=False, server_default=""),
        sa.Column("risk_discrepancy_observations", sa.Text(), nullable=False, server_default=""),
        sa.Column("recommended_next_action", sa.Text(), nullable=False, server_default=""),
        sa.Column("recommended_assessment_paise", sa.BigInteger(), nullable=True),
        sa.Column("recommended_assessment_basis", sa.String(128), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_claim_assess_claim_ver", "motor_claim_assessments", ["claim_id", "assessment_version"])
    op.create_index("ix_motor_claim_assess_author_status", "motor_claim_assessments", ["author_user_id", "assessment_status"])

    op.create_table(
        "motor_claim_assessment_reviews",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("review_category", sa.String(48), nullable=False),
        sa.Column("review_status", sa.String(36), nullable=False, server_default="NOT_VERIFIED"),
        sa.Column("findings", sa.Text(), nullable=False, server_default=""),
        sa.Column("observations", sa.Text(), nullable=False, server_default=""),
        sa.Column("checklist_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_assess_reviews_assess", "motor_claim_assessment_reviews", ["assessment_id", "review_category"])

    op.create_table(
        "motor_claim_assessment_evidence",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("ml_result_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "fraud_investigation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_fraud_investigations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("evidence_category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_reference", sa.String(255), nullable=False, server_default=""),
        sa.Column("added_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_assess_evidence_assess", "motor_claim_assessment_evidence", ["assessment_id", "created_at"])

    op.create_table(
        "motor_claim_assessment_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_assessments.id", ondelete="CASCADE"),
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
    op.create_index("ix_motor_assess_events_assess_created", "motor_claim_assessment_events", ["assessment_id", "created_at"])

    op.create_table(
        "motor_claim_assessment_amendments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "assessment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_claim_assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("author_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("amendment_reason", sa.Text(), nullable=False),
        sa.Column("amendment_notes", sa.Text(), nullable=False),
        sa.Column("recommended_outcome", sa.String(48), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_assess_amendments_assess", "motor_claim_assessment_amendments", ["assessment_id", "created_at"])

    if _is_postgres():
        for tbl in (
            "motor_claim_assessments",
            "motor_claim_assessment_reviews",
            "motor_claim_assessment_evidence",
            "motor_claim_assessment_events",
            "motor_claim_assessment_amendments",
        ):
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("motor_claim_assessment_amendments")
    op.drop_table("motor_claim_assessment_events")
    op.drop_table("motor_claim_assessment_evidence")
    op.drop_table("motor_claim_assessment_reviews")
    op.drop_table("motor_claim_assessments")

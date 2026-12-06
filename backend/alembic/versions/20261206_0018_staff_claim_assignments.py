"""Staff Availability, Claim Assignments, and Assignment Events tables.

Revision ID: 20261206_0018
Revises: 20261206_0017
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0018"
down_revision: str | None = "20261206_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "staff_availability",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "staff_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("maximum_active_assignments", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("availability_status", sa.String(24), nullable=False, server_default="available"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "availability_status IN ('available', 'busy', 'on_leave', 'offline')",
            name="ck_staff_availability_status",
        ),
        sa.CheckConstraint(
            "maximum_active_assignments >= 1 AND maximum_active_assignments <= 200",
            name="ck_staff_availability_max_load",
        ),
    )

    op.create_table(
        "staff_assignments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("claim_reference", sa.String(64), nullable=False),
        sa.Column(
            "staff_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("assigned_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("insurance_type", sa.String(16), nullable=False, server_default="motor"),
        sa.Column("assignment_status", sa.String(32), nullable=False, server_default="unassigned"),
        sa.Column("assignment_strategy", sa.String(24), nullable=False, server_default="automatic"),
        sa.Column("assignment_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("priority", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reassigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("insurance_type IN ('motor', 'health', 'life')", name="ck_staff_assignments_ins_type"),
        sa.CheckConstraint(
            "assignment_status IN ('unassigned', 'assigned', 'accepted', 'in_progress', 'waiting_for_information', 'completed', 'reassigned', 'cancelled')",
            name="ck_staff_assignments_status",
        ),
        sa.CheckConstraint("assignment_strategy IN ('automatic', 'manual')", name="ck_staff_assignments_strategy"),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'urgent')", name="ck_staff_assignments_priority"),
    )
    op.create_index("ix_staff_assignments_staff_current", "staff_assignments", ["staff_user_id", "is_current", "assignment_status"])
    op.create_index("ix_staff_assignments_claim_current", "staff_assignments", ["claim_id", "is_current"])
    if _is_postgres():
        op.execute(
            "CREATE UNIQUE INDEX uq_staff_assignments_current_claim ON staff_assignments (claim_id, insurance_type) WHERE is_current = true"
        )

    op.create_table(
        "staff_assignment_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "assignment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_assignments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("previous_staff_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("new_staff_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_staff_assignment_events_aid", "staff_assignment_events", ["assignment_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_staff_assignment_events_aid", table_name="staff_assignment_events")
    op.drop_table("staff_assignment_events")
    if _is_postgres():
        op.execute("DROP INDEX IF EXISTS uq_staff_assignments_current_claim")
    op.drop_index("ix_staff_assignments_claim_current", table_name="staff_assignments")
    op.drop_index("ix_staff_assignments_staff_current", table_name="staff_assignments")
    op.drop_table("staff_assignments")
    op.drop_table("staff_availability")

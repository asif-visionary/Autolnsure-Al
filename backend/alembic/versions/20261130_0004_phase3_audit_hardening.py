"""Phase 3 Audit Hardening: renewal idempotency uniqueness, chassis index & policy_documents checksum.

Revision ID: 20261130_0004
Revises: 20261130_0003
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0004"
down_revision: str | None = "20261130_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("policy_documents", sa.Column("sha256_checksum", sa.String(64), nullable=True))
    op.create_index("ix_vehicles_active_chassis", "vehicles", ["chassis_hash"])
    with op.batch_alter_table("renewal_requests") as batch_op:
        batch_op.create_unique_constraint(
            "uq_renewal_requests_idempotency",
            ["customer_id", "idempotency_key"],
        )


def downgrade() -> None:
    with op.batch_alter_table("renewal_requests") as batch_op:
        batch_op.drop_constraint("uq_renewal_requests_idempotency", type_="unique")
    op.drop_index("ix_vehicles_active_chassis", table_name="vehicles")
    op.drop_column("policy_documents", "sha256_checksum")

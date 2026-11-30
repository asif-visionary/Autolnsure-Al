"""Phase 4 Audit: Add missing claim child-table indexes (P4-AUD-01).

Revision ID: 20261130_0006
Revises: 20261130_0005
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261130_0006"
down_revision: str | None = "20261130_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Indexes missing from initial Phase 4 migration — discovered in P4 audit.
    # Prevents full table-scans on joins used by customer claim detail and listing queries.
    op.create_index("ix_claim_damage_details_claim_id", "claim_damage_details", ["claim_id"])
    op.create_index("ix_claim_information_responses_request_id", "claim_information_responses", ["request_id"])
    op.create_index("ix_claim_assessments_claim_id", "claim_assessments", ["claim_id", "is_customer_visible"])
    op.create_index("ix_claim_decisions_claim_id", "claim_decisions", ["claim_id"])
    op.create_index("ix_claim_settlements_claim_id", "claim_settlements", ["claim_id"])
    op.create_index("ix_claim_correction_requests_claim_id", "claim_correction_requests", ["claim_id"])


def downgrade() -> None:
    op.drop_index("ix_claim_correction_requests_claim_id", table_name="claim_correction_requests")
    op.drop_index("ix_claim_settlements_claim_id", table_name="claim_settlements")
    op.drop_index("ix_claim_decisions_claim_id", table_name="claim_decisions")
    op.drop_index("ix_claim_assessments_claim_id", table_name="claim_assessments")
    op.drop_index("ix_claim_information_responses_request_id", table_name="claim_information_responses")
    op.drop_index("ix_claim_damage_details_claim_id", table_name="claim_damage_details")

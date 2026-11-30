"""Phase 4: Motor Insurance Claims Wizard, Drafts, Damage Details, Evidence, Events, Info Requests, Assessments, Decisions, Settlements & RLS.

Revision ID: 20261130_0005
Revises: 20261130_0004
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0005"
down_revision: str | None = "20261130_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    for col in (
        sa.Column("insurer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("insurer_claim_reference", sa.String(128), nullable=True),
        sa.Column("insurer_registration_status", sa.String(32), nullable=False, server_default="not_registered"),
        sa.Column("claim_type", sa.String(32), nullable=False, server_default="accident_damage"),
        sa.Column("accident_timezone", sa.String(64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accident_description", sa.Text(), nullable=True),
        sa.Column("accident_location_address", sa.Text(), nullable=True),
        sa.Column("accident_city", sa.String(100), nullable=True),
        sa.Column("accident_state", sa.String(100), nullable=True),
        sa.Column("accident_postal_code", sa.String(20), nullable=True),
        sa.Column("accident_country", sa.String(2), nullable=False, server_default="IN"),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("location_consent_granted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("circumstances_json", sa.JSON(), nullable=True),
        sa.Column("third_party_details_json", sa.JSON(), nullable=True),
        sa.Column("eligibility_evaluation_status", sa.String(40), nullable=False, server_default="pending_review"),
        sa.Column("eligibility_notes", sa.Text(), nullable=True),
        sa.Column("customer_estimated_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("declaration_accepted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("declaration_version", sa.String(32), nullable=True),
        sa.Column("declaration_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("draft_step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    ):
        op.add_column("claims", col)

    with op.batch_alter_table("claims") as batch_op:
        batch_op.create_unique_constraint(
            "uq_claims_customer_idempotency",
            ["customer_id", "idempotency_key"],
        )

    op.create_table(
        "claim_damage_details",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("damage_category", sa.String(48), nullable=False),
        sa.Column("damage_location", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("customer_estimated_repair_paise", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "claim_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evidence_category", sa.String(48), nullable=False),
        sa.Column("storage_object_key", sa.Text(), unique=True, nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("sha256_checksum", sa.String(64), nullable=True),
        sa.Column("submission_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="upload_pending"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="pending_review"),
        sa.Column("retention_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "processing_status IN ('upload_pending', 'uploaded', 'verified', 'rejected', 'deleted')",
            name="ck_claim_documents_processing_status",
        ),
    )
    op.create_index("ix_claim_documents_claim_active", "claim_documents", ["claim_id", "deleted_at", "created_at"])

    op.create_table(
        "claim_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("previous_status", sa.String(40), nullable=True),
        sa.Column("new_status", sa.String(40), nullable=True),
        sa.Column("actor_type", sa.String(32), nullable=False, server_default="customer"),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_customer_visible", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source", sa.String(48), nullable=False, server_default="platform"),
        sa.Column("provider_event_reference", sa.String(128), nullable=True),
        sa.Column("dedup_key", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("claim_id", "dedup_key", name="uq_claim_events_dedup"),
    )
    op.create_index("ix_claim_events_claim_visible_time", "claim_events", ["claim_id", "is_customer_visible", "created_at"])

    op.create_table(
        "claim_information_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_reference", sa.String(64), unique=True, nullable=False),
        sa.Column("requested_by", sa.String(64), nullable=False, server_default="claims_review"),
        sa.Column("request_description", sa.Text(), nullable=False),
        sa.Column("requested_items_json", sa.JSON(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(40), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'response_submitted', 'under_review', 'additional_information_requested', 'satisfied', 'closed', 'expired')",
            name="ck_claim_info_req_status",
        ),
    )
    op.create_index("ix_claim_info_req_claim_status", "claim_information_requests", ["claim_id", "status"])

    op.create_table(
        "claim_information_responses",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("request_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claim_information_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("response_text", sa.Text(), nullable=False),
        sa.Column("attached_document_ids", sa.JSON(), nullable=False),
        sa.Column("submission_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("review_status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "claim_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assessment_type", sa.String(48), nullable=False),
        sa.Column("assessment_source", sa.String(64), nullable=False),
        sa.Column("assessment_status", sa.String(32), nullable=False, server_default="in_progress"),
        sa.Column("assessed_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("summary_text", sa.Text(), nullable=True),
        sa.Column("assessment_document_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_customer_visible", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "assessment_type IN ('surveyor_assessment', 'insurer_assessment', 'ai_indicative')",
            name="ck_claim_assessments_type",
        ),
    )

    op.create_table(
        "claim_decisions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision_type", sa.String(32), nullable=False),
        sa.Column("decided_by_type", sa.String(32), nullable=False),
        sa.Column("authorized_source", sa.String(64), nullable=False),
        sa.Column("customer_visible_reason", sa.Text(), nullable=True),
        sa.Column("conditions_or_deductions", sa.Text(), nullable=True),
        sa.Column("approved_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("decision_reference", sa.String(128), nullable=True),
        sa.Column("decision_date", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "decision_type IN ('pending_decision', 'approved', 'partially_approved', 'rejected')",
            name="ck_claim_decisions_type",
        ),
    )

    op.create_table(
        "claim_settlements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("settlement_reference", sa.String(128), unique=True, nullable=False),
        sa.Column("gross_amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("deductible_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("other_deductions_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("net_payable_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("settlement_method", sa.String(48), nullable=True),
        sa.Column("settlement_status", sa.String(32), nullable=False, server_default="settlement_pending"),
        sa.Column("payment_reference", sa.String(128), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "settlement_status IN ('settlement_pending', 'settlement_initiated', 'partially_settled', 'settled', 'payment_failed', 'payment_reversed')",
            name="ck_claim_settlements_status",
        ),
    )

    op.create_table(
        "claim_correction_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_changes_json", sa.JSON(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "claim_provider_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_code", sa.String(64), nullable=False),
        sa.Column("provider_event_id", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="processed"),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("provider_code", "provider_event_id", name="uq_claim_provider_event_id"),
    )

    if _is_postgres():
        customer_tables = (
            "claim_damage_details",
            "claim_documents",
            "claim_events",
            "claim_information_requests",
            "claim_information_responses",
            "claim_assessments",
            "claim_decisions",
            "claim_settlements",
            "claim_correction_requests",
        )
        for tbl in customer_tables:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"REVOKE ALL ON {tbl} FROM PUBLIC, anon, authenticated;")
            op.execute(f"GRANT SELECT ON {tbl} TO authenticated;")
            op.execute(
                f"CREATE POLICY {tbl}_select_own ON {tbl} "
                f"FOR SELECT TO authenticated USING (customer_id = auth.uid());"
            )
        op.execute("REVOKE ALL ON claim_provider_events FROM PUBLIC, anon, authenticated;")
        # Re-affirm column-restricted SELECT on claims omitting internal_status & fraud_review_flagged
        op.execute(
            """
            REVOKE ALL ON claims FROM authenticated;
            GRANT SELECT (
                id, claim_number, customer_id, policy_id, vehicle_id,
                insurer_id, insurer_claim_reference, insurer_registration_status, claim_type,
                customer_status, accident_at, accident_timezone, reported_at, accident_type,
                accident_description, accident_location_address, accident_city, accident_state,
                accident_postal_code, accident_country, location_consent_granted,
                eligibility_evaluation_status, eligibility_notes, customer_estimated_amount_paise,
                currency, declaration_accepted, declaration_version, declaration_accepted_at,
                draft_step, version, submitted_at, created_at, updated_at
            ) ON claims TO authenticated;
            """
        )


def downgrade() -> None:
    if _is_postgres():
        for tbl in (
            "claim_correction_requests",
            "claim_settlements",
            "claim_decisions",
            "claim_assessments",
            "claim_information_responses",
            "claim_information_requests",
            "claim_events",
            "claim_documents",
            "claim_damage_details",
        ):
            op.execute(f"DROP POLICY IF EXISTS {tbl}_select_own ON {tbl};")

    op.drop_table("claim_provider_events")
    op.drop_table("claim_correction_requests")
    op.drop_table("claim_settlements")
    op.drop_table("claim_decisions")
    op.drop_table("claim_assessments")
    op.drop_table("claim_information_responses")
    op.drop_table("claim_information_requests")
    op.drop_index("ix_claim_events_claim_visible_time", table_name="claim_events")
    op.drop_table("claim_events")
    op.drop_index("ix_claim_documents_claim_active", table_name="claim_documents")
    op.drop_table("claim_documents")
    op.drop_table("claim_damage_details")

    with op.batch_alter_table("claims") as batch_op:
        batch_op.drop_constraint("uq_claims_customer_idempotency", type_="unique")

    for col_name in (
        "version",
        "idempotency_key",
        "draft_step",
        "declaration_accepted_at",
        "declaration_version",
        "declaration_accepted",
        "currency",
        "customer_estimated_amount_paise",
        "eligibility_notes",
        "eligibility_evaluation_status",
        "third_party_details_json",
        "circumstances_json",
        "location_consent_granted",
        "longitude",
        "latitude",
        "accident_country",
        "accident_postal_code",
        "accident_state",
        "accident_city",
        "accident_location_address",
        "accident_description",
        "reported_at",
        "accident_timezone",
        "claim_type",
        "insurer_registration_status",
        "insurer_claim_reference",
        "insurer_id",
    ):
        op.drop_column("claims", col_name)

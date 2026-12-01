"""Health Insurance Management Module tables, RLS policies, and runtime role grants.

Revision ID: 20261201_0014
Revises: 20261130_0013
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261201_0014"
down_revision: str | None = "20261130_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


CUSTOMER_TABLES = (
    "health_insurance_quotes",
    "health_insurance_policies",
    "health_insured_members",
    "health_insurance_claims",
    "health_insurance_claim_documents",
)


def upgrade() -> None:
    op.create_table(
        "health_insurance_products",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("insurer_name", sa.String(120), nullable=False),
        sa.Column("product_type", sa.String(32), nullable=False),
        sa.Column("min_sum_insured_paise", sa.BigInteger(), nullable=False),
        sa.Column("max_sum_insured_paise", sa.BigInteger(), nullable=False),
        sa.Column("min_entry_age", sa.Integer(), nullable=False, server_default="18"),
        sa.Column("max_entry_age", sa.Integer(), nullable=False, server_default="65"),
        sa.Column("policy_duration_months", sa.Integer(), nullable=False, server_default="12"),
        sa.Column("copayment_percent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("room_rent_limit", sa.String(160), nullable=False),
        sa.Column("icu_limit", sa.String(160), nullable=False),
        sa.Column("initial_waiting_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("ped_waiting_months", sa.Integer(), nullable=False, server_default="36"),
        sa.Column("specific_disease_waiting_months", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("pre_hospitalisation_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("post_hospitalisation_days", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("daycare_covered", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("ambulance_limit_paise", sa.BigInteger(), nullable=False, server_default="200000"),
        sa.Column("ayush_covered", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("modern_treatment_covered", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("ncb_summary", sa.String(200), nullable=False),
        sa.Column("network_hospitals_info", sa.String(200), nullable=False),
        sa.Column("exclusions_json", sa.JSON(), nullable=False),
        sa.Column("renewal_conditions", sa.Text(), nullable=False),
        sa.Column("base_annual_rate_bps", sa.Integer(), nullable=False, server_default="160"),
        sa.Column("source_reference", sa.String(200), nullable=False),
        sa.Column("last_verified_date", sa.String(32), nullable=False),
        sa.Column("is_reference_only", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "product_type IN ('individual', 'family_floater', 'parents', 'senior_citizen', 'arogya_sanjeevani', 'super_top_up')",
            name="ck_health_products_type",
        ),
    )

    op.create_table(
        "health_insurance_plans",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("health_insurance_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_name", sa.String(160), nullable=False),
        sa.Column("sum_insured_paise", sa.BigInteger(), nullable=False),
        sa.Column("indicative_base_premium_paise", sa.BigInteger(), nullable=False),
        sa.Column("deductible_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("highlights_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "health_insurance_quotes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("product_type", sa.String(32), nullable=False),
        sa.Column("pincode", sa.String(6), nullable=False),
        sa.Column("applicant_age", sa.Integer(), nullable=False),
        sa.Column("members_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sum_insured_paise", sa.BigInteger(), nullable=False),
        sa.Column("deductible_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("policy_duration_years", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("has_pre_existing_conditions", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("recommendations_json", sa.JSON(), nullable=False),
        sa.Column("is_indicative", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_health_quotes_customer", "health_insurance_quotes", ["customer_id", "created_at"])

    op.create_table(
        "health_insurance_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("health_insurance_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("policy_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("product_type", sa.String(32), nullable=False),
        sa.Column("insurer_name", sa.String(120), nullable=False),
        sa.Column("plan_name", sa.String(160), nullable=False),
        sa.Column("pincode", sa.String(6), nullable=False),
        sa.Column("sum_insured_paise", sa.BigInteger(), nullable=False),
        sa.Column("base_premium_paise", sa.BigInteger(), nullable=False),
        sa.Column("gst_paise", sa.BigInteger(), nullable=False),
        sa.Column("total_premium_paise", sa.BigInteger(), nullable=False),
        sa.Column("policy_duration_years", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("policy_status", sa.String(32), nullable=False, server_default="application_submitted"),
        sa.Column("is_demonstration", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("medical_disclosure_consent", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expiry_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "policy_status IN ('application_submitted', 'payment_pending', 'demo_issued', 'active', 'renewal_pending', 'expired', 'cancelled')",
            name="ck_health_policies_status",
        ),
        sa.UniqueConstraint("customer_id", "idempotency_key", name="uq_health_policies_idem"),
    )
    op.create_index("ix_health_policies_customer", "health_insurance_policies", ["customer_id", "created_at"])

    op.create_table(
        "health_insured_members",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("health_insurance_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("relationship", sa.String(32), nullable=False),
        sa.Column("age", sa.Integer(), nullable=False),
        sa.Column("date_of_birth", sa.String(16), nullable=True),
        sa.Column("gender", sa.String(24), nullable=True),
        sa.Column("medical_disclosures", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_health_members_policy", "health_insured_members", ["policy_id"])

    op.create_table(
        "health_insurance_claims",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("health_insurance_policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("claim_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("insured_member_name", sa.String(120), nullable=False),
        sa.Column("claim_type", sa.String(32), nullable=False),
        sa.Column("hospital_name", sa.String(160), nullable=False),
        sa.Column("hospital_location", sa.String(160), nullable=False),
        sa.Column("admission_date", sa.String(16), nullable=False),
        sa.Column("discharge_date", sa.String(16), nullable=True),
        sa.Column("treatment_category", sa.String(80), nullable=False),
        sa.Column("provider_diagnosis", sa.Text(), nullable=True),
        sa.Column("claimed_amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("claim_status", sa.String(40), nullable=False, server_default="submitted"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "claim_type IN ('cashless', 'reimbursement', 'daycare', 'pre_post_hospitalisation')",
            name="ck_health_claims_type",
        ),
        sa.CheckConstraint(
            "claim_status IN ('draft', 'submitted', 'documents_pending', 'under_review', 'additional_information_required', 'forwarded_to_insurer', 'approved', 'partially_approved', 'rejected', 'settled')",
            name="ck_health_claims_status",
        ),
    )
    op.create_index("ix_health_claims_customer", "health_insurance_claims", ["customer_id", "created_at"])

    op.create_table(
        "health_insurance_claim_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("health_insurance_claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_category", sa.String(48), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("sha256_checksum", sa.String(64), nullable=False),
        sa.Column("ocr_status", sa.String(32), nullable=False, server_default="pending_review"),
        sa.Column("extracted_fields_json", sa.JSON(), nullable=False),
        sa.Column("customer_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("claim_id", "sha256_checksum", name="uq_health_claim_doc_sha256"),
    )
    op.create_index("ix_health_claim_docs_claim", "health_insurance_claim_documents", ["claim_id"])

    op.create_table(
        "health_insurance_audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(32), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("resource_type", sa.String(48), nullable=False),
        sa.Column("resource_id", sa.String(64), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_health_audit_customer", "health_insurance_audit_logs", ["customer_id", "created_at"])

    if _is_postgres():
        for tbl in CUSTOMER_TABLES:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"CREATE POLICY {tbl}_select_own ON {tbl} FOR SELECT USING (customer_id = auth.uid());"
            )
            op.execute(
                f"CREATE POLICY {tbl}_insert_own ON {tbl} FOR INSERT WITH CHECK (customer_id = auth.uid());"
            )
            op.execute(
                f"CREATE POLICY {tbl}_update_own ON {tbl} FOR UPDATE USING (customer_id = auth.uid()) WITH CHECK (customer_id = auth.uid());"
            )
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tbl} TO autoinsure_app;")

        for ref_tbl in ("health_insurance_products", "health_insurance_plans"):
            op.execute(f"ALTER TABLE {ref_tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(
                f"CREATE POLICY {ref_tbl}_public_read ON {ref_tbl} FOR SELECT USING (true);"
            )
            op.execute(f"GRANT SELECT ON {ref_tbl} TO autoinsure_app;")

        op.execute("ALTER TABLE health_insurance_audit_logs ENABLE ROW LEVEL SECURITY;")
        op.execute("REVOKE ALL ON health_insurance_audit_logs FROM PUBLIC, anon, authenticated;")
        op.execute("GRANT INSERT, SELECT ON health_insurance_audit_logs TO autoinsure_app;")


def downgrade() -> None:
    op.drop_index("ix_health_audit_customer", table_name="health_insurance_audit_logs")
    op.drop_table("health_insurance_audit_logs")
    op.drop_index("ix_health_claim_docs_claim", table_name="health_insurance_claim_documents")
    op.drop_table("health_insurance_claim_documents")
    op.drop_index("ix_health_claims_customer", table_name="health_insurance_claims")
    op.drop_table("health_insurance_claims")
    op.drop_index("ix_health_members_policy", table_name="health_insured_members")
    op.drop_table("health_insured_members")
    op.drop_index("ix_health_policies_customer", table_name="health_insurance_policies")
    op.drop_table("health_insurance_policies")
    op.drop_index("ix_health_quotes_customer", table_name="health_insurance_quotes")
    op.drop_table("health_insurance_quotes")
    op.drop_table("health_insurance_plans")
    op.drop_table("health_insurance_products")

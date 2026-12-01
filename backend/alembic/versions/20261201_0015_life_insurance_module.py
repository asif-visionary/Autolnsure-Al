"""Life Insurance Management Module tables, RLS policies, and runtime role grants.

Revision ID: 20261201_0015
Revises: 20261201_0014
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261201_0015"
down_revision: str | None = "20261201_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


CUSTOMER_TABLES = (
    "life_insurance_applications",
    "life_insurance_policies",
    "life_insurance_nominees",
    "life_insurance_claims",
    "life_insurance_claim_documents",
)


def upgrade() -> None:
    op.create_table(
        "life_insurance_products",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("insurer_name", sa.String(120), nullable=False),
        sa.Column("product_category", sa.String(32), nullable=False),
        sa.Column("orientation", sa.String(32), nullable=False, server_default="protection"),
        sa.Column("min_sum_assured_paise", sa.BigInteger(), nullable=False),
        sa.Column("max_sum_assured_paise", sa.BigInteger(), nullable=False),
        sa.Column("min_entry_age", sa.Integer(), nullable=False, server_default="18"),
        sa.Column("max_entry_age", sa.Integer(), nullable=False, server_default="65"),
        sa.Column("min_policy_term_years", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("max_policy_term_years", sa.Integer(), nullable=False, server_default="40"),
        sa.Column("payment_modes_json", sa.JSON(), nullable=False),
        sa.Column("death_benefit_summary", sa.String(240), nullable=False),
        sa.Column("maturity_benefit_summary", sa.String(240), nullable=False),
        sa.Column("return_of_premium_available", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("flexible_cover_supported", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("riders_json", sa.JSON(), nullable=False),
        sa.Column("medical_underwriting_summary", sa.String(240), nullable=False),
        sa.Column("exclusions_json", sa.JSON(), nullable=False),
        sa.Column("grace_period_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("revival_window_years", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("free_look_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("base_rate_per_lakh_paise", sa.Integer(), nullable=False, server_default="9500"),
        sa.Column("source_reference", sa.String(200), nullable=False),
        sa.Column("last_verified_date", sa.String(32), nullable=False),
        sa.Column("is_reference_only", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "product_category IN ('term_life', 'trop', 'flexible_term', 'whole_life', 'ulip', 'endowment', 'money_back', 'child_plan', 'pension_annuity')",
            name="ck_life_products_category",
        ),
    )

    op.create_table(
        "life_insurance_applications",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("life_insurance_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("application_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("applicant_name", sa.String(120), nullable=False),
        sa.Column("applicant_age", sa.Integer(), nullable=False),
        sa.Column("tobacco_user", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("occupation", sa.String(120), nullable=False),
        sa.Column("annual_income_paise", sa.BigInteger(), nullable=False),
        sa.Column("sum_assured_paise", sa.BigInteger(), nullable=False),
        sa.Column("policy_term_years", sa.Integer(), nullable=False),
        sa.Column("payment_frequency", sa.String(24), nullable=False, server_default="annual"),
        sa.Column("selected_riders_json", sa.JSON(), nullable=False),
        sa.Column("medical_disclosures", sa.Text(), nullable=True),
        sa.Column("consent_accepted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("application_status", sa.String(40), nullable=False, server_default="submitted"),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "application_status IN ('draft', 'information_pending', 'submitted', 'kyc_pending', 'medical_assessment_pending', 'financial_underwriting_pending', 'additional_information_required', 'under_review', 'approved', 'rejected', 'policy_issued', 'cancelled')",
            name="ck_life_applications_status",
        ),
        sa.UniqueConstraint("customer_id", "idempotency_key", name="uq_life_apps_idem"),
    )
    op.create_index("ix_life_apps_customer", "life_insurance_applications", ["customer_id", "created_at"])

    op.create_table(
        "life_insurance_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("life_insurance_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("application_id", sa.Uuid(as_uuid=True), sa.ForeignKey("life_insurance_applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("insurer_name", sa.String(120), nullable=False),
        sa.Column("plan_name", sa.String(160), nullable=False),
        sa.Column("life_assured_name", sa.String(120), nullable=False),
        sa.Column("sum_assured_paise", sa.BigInteger(), nullable=False),
        sa.Column("policy_term_years", sa.Integer(), nullable=False),
        sa.Column("annual_premium_paise", sa.BigInteger(), nullable=False),
        sa.Column("gst_paise", sa.BigInteger(), nullable=False),
        sa.Column("total_premium_paise", sa.BigInteger(), nullable=False),
        sa.Column("payment_frequency", sa.String(24), nullable=False, server_default="annual"),
        sa.Column("policy_status", sa.String(32), nullable=False, server_default="demo_issued"),
        sa.Column("is_demonstration", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("commencement_date", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("next_due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "policy_status IN ('demo_issued', 'active', 'grace_period', 'lapsed', 'matured', 'cancelled')",
            name="ck_life_policies_status",
        ),
    )
    op.create_index("ix_life_policies_customer", "life_insurance_policies", ["customer_id", "created_at"])

    op.create_table(
        "life_insurance_nominees",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("life_insurance_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("relationship", sa.String(48), nullable=False),
        sa.Column("date_of_birth", sa.String(16), nullable=False),
        sa.Column("share_percent", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("appointee_name", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_life_nominees_policy", "life_insurance_nominees", ["policy_id"])

    op.create_table(
        "life_insurance_claims",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("life_insurance_policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("claim_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("life_assured_name", sa.String(120), nullable=False),
        sa.Column("date_of_death", sa.String(16), nullable=False),
        sa.Column("cause_of_death", sa.String(240), nullable=True),
        sa.Column("claimant_name", sa.String(120), nullable=False),
        sa.Column("claimant_relationship", sa.String(48), nullable=False),
        sa.Column("claim_status", sa.String(40), nullable=False, server_default="submitted"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "claim_status IN ('draft', 'submitted', 'documents_pending', 'under_review', 'additional_information_required', 'investigation_in_progress', 'approved', 'rejected', 'payment_processing', 'settled')",
            name="ck_life_claims_status",
        ),
    )
    op.create_index("ix_life_claims_customer", "life_insurance_claims", ["customer_id", "created_at"])

    op.create_table(
        "life_insurance_claim_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("life_insurance_claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_category", sa.String(48), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("sha256_checksum", sa.String(64), nullable=False),
        sa.Column("ocr_status", sa.String(32), nullable=False, server_default="extracted_for_verification"),
        sa.Column("extracted_fields_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("claim_id", "sha256_checksum", name="uq_life_claim_doc_sha256"),
    )
    op.create_index("ix_life_claim_docs_claim", "life_insurance_claim_documents", ["claim_id"])

    op.create_table(
        "life_insurance_audit_logs",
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
    op.create_index("ix_life_audit_customer", "life_insurance_audit_logs", ["customer_id", "created_at"])

    if _is_postgres():
        for tbl in CUSTOMER_TABLES:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
            op.execute(f"CREATE POLICY {tbl}_select_own ON {tbl} FOR SELECT USING (customer_id = auth.uid());")
            op.execute(f"CREATE POLICY {tbl}_insert_own ON {tbl} FOR INSERT WITH CHECK (customer_id = auth.uid());")
            op.execute(f"CREATE POLICY {tbl}_update_own ON {tbl} FOR UPDATE USING (customer_id = auth.uid()) WITH CHECK (customer_id = auth.uid());")
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tbl} TO autoinsure_app;")

        op.execute("ALTER TABLE life_insurance_products ENABLE ROW LEVEL SECURITY;")
        op.execute("CREATE POLICY life_insurance_products_public_read ON life_insurance_products FOR SELECT USING (true);")
        op.execute("GRANT SELECT ON life_insurance_products TO autoinsure_app;")

        op.execute("ALTER TABLE life_insurance_audit_logs ENABLE ROW LEVEL SECURITY;")
        op.execute("REVOKE ALL ON life_insurance_audit_logs FROM PUBLIC, anon, authenticated;")
        op.execute("GRANT INSERT, SELECT ON life_insurance_audit_logs TO autoinsure_app;")


def downgrade() -> None:
    op.drop_index("ix_life_audit_customer", table_name="life_insurance_audit_logs")
    op.drop_table("life_insurance_audit_logs")
    op.drop_index("ix_life_claim_docs_claim", table_name="life_insurance_claim_documents")
    op.drop_table("life_insurance_claim_documents")
    op.drop_index("ix_life_claims_customer", table_name="life_insurance_claims")
    op.drop_table("life_insurance_claims")
    op.drop_index("ix_life_nominees_policy", table_name="life_insurance_nominees")
    op.drop_table("life_insurance_nominees")
    op.drop_index("ix_life_policies_customer", table_name="life_insurance_policies")
    op.drop_table("life_insurance_policies")
    op.drop_index("ix_life_apps_customer", table_name="life_insurance_applications")
    op.drop_table("life_insurance_applications")
    op.drop_table("life_insurance_products")

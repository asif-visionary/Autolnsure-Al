"""Phase 3: Extended vehicles/policies, insurers, documents, associations, coverages, renewals, changes, cancellations, quotes, proposals + RLS.

Revision ID: 20261130_0003
Revises: 20261130_0002
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0003"
down_revision: str | None = "20261130_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "insurers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("provider_code", sa.String(64), unique=True, nullable=False),
        sa.Column("display_name", sa.String(150), nullable=False),
        sa.Column("integration_status", sa.String(32), nullable=False, server_default="unavailable"),
        sa.Column("supported_capabilities", sa.JSON(), nullable=False),
        sa.Column("contact_info_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "integration_status IN ('unavailable', 'sandbox_fixture', 'partner_live')",
            name="ck_insurers_integration_status",
        ),
    )

    # Extend vehicles
    for col in (
        sa.Column("display_registration_number", sa.String(28), nullable=True),
        sa.Column("registration_state", sa.String(64), nullable=True),
        sa.Column("body_type", sa.String(48), nullable=True),
        sa.Column("engine_cc", sa.Integer(), nullable=True),
        sa.Column("transmission", sa.String(24), nullable=True),
        sa.Column("odometer_km", sa.Integer(), nullable=True),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("estimated_value_paise", sa.BigInteger(), nullable=True),
        sa.Column("vin_masked", sa.String(24), nullable=True),
        sa.Column("vin_encrypted", sa.Text(), nullable=True),
        sa.Column("chassis_hash", sa.String(64), nullable=True),
        sa.Column("chassis_encrypted", sa.Text(), nullable=True),
        sa.Column("engine_hash", sa.String(64), nullable=True),
        sa.Column("engine_encrypted", sa.Text(), nullable=True),
        sa.Column("vehicle_description", sa.Text(), nullable=True),
        sa.Column("vehicle_status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("verification_source", sa.String(64), nullable=True),
        sa.Column("ownership_declaration", sa.String(48), nullable=False, server_default="registered_owner"),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    ):
        op.add_column("vehicles", col)

    # Extend policies
    for col in (
        sa.Column("insurer_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("policy_number_masked", sa.String(32), nullable=True),
        sa.Column("product_name", sa.String(150), nullable=True),
        sa.Column("insurer_raw_status", sa.String(40), nullable=True),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="customer_declared"),
        sa.Column("information_source", sa.String(48), nullable=False, server_default="customer_provided"),
        sa.Column("tax_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_premium_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("compulsory_deductible_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("voluntary_deductible_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("ncb_percentage", sa.SmallInteger(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("insurer_contact_json", sa.JSON(), nullable=True),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("issue_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
    ):
        op.add_column("policies", col)

    if _is_postgres():
        op.execute("ALTER TABLE policies ALTER COLUMN idv_paise TYPE BIGINT, ALTER COLUMN premium_amount_paise TYPE BIGINT;")
        op.execute("ALTER TABLE vehicles DROP CONSTRAINT IF EXISTS ck_vehicles_verification_status;")
        op.execute(
            "ALTER TABLE vehicles ADD CONSTRAINT ck_vehicles_verification_status CHECK "
            "(verification_status IN ('unverified', 'not_submitted', 'pending_verification', 'verified', 'verification_failed', 'additional_info_required', 'manually_reviewed', 'verification_unavailable', 'ocr_matched', 'partner_verified', 'mismatch_flagged', 'archived'));"
        )
        op.execute("ALTER TABLE policies DROP CONSTRAINT IF EXISTS ck_policies_status;")
        op.execute(
            "ALTER TABLE policies ADD CONSTRAINT ck_policies_status CHECK "
            "(status IN ('pending_verification', 'verified', 'pending_activation', 'active', 'expiring_soon', 'expired', 'cancelled', 'cancellation_pending', 'suspended', 'lapsed'));"
        )

    op.create_table(
        "vehicle_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("vehicle_id", sa.Uuid(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_type", sa.String(48), nullable=False),
        sa.Column("storage_object_key", sa.Text(), unique=True, nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("sha256_checksum", sa.String(64), nullable=True),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="upload_pending"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="pending_review"),
        sa.Column("ocr_observed_fields_json", sa.JSON(), nullable=True),
        sa.Column("ocr_confidence", sa.Numeric(4, 3), nullable=True),
        sa.Column("retention_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "document_type IN ('rc_book', 'purchase_invoice', 'inspection_report', 'previous_policy', 'vehicle_photo', 'supporting_document')",
            name="ck_vehicle_documents_type",
        ),
        sa.CheckConstraint(
            "processing_status IN ('upload_pending', 'uploaded', 'verified', 'rejected', 'ocr_completed', 'ocr_mismatch', 'deleted')",
            name="ck_vehicle_documents_processing_status",
        ),
    )
    op.create_index("ix_vehicle_documents_vehicle_active", "vehicle_documents", ["vehicle_id", "deleted_at", "created_at"])

    op.create_table(
        "vehicle_verification_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("vehicle_id", sa.Uuid(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("verification_source", sa.String(64), nullable=False),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("verification_status", sa.String(32), nullable=False),
        sa.Column("verification_result_reference", sa.String(128), nullable=True),
        sa.Column("failure_category", sa.String(64), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_vehicle_verifications_vehicle_time", "vehicle_verification_records", ["vehicle_id", "requested_at"])

    op.create_table(
        "policy_coverages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("coverage_code", sa.String(64), nullable=False),
        sa.Column("coverage_name", sa.String(150), nullable=False),
        sa.Column("availability_state", sa.String(24), nullable=False, server_default="unknown"),
        sa.Column("sum_insured_paise", sa.BigInteger(), nullable=True),
        sa.Column("deductible_paise", sa.BigInteger(), nullable=True),
        sa.Column("clause_reference", sa.String(128), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source", sa.String(48), nullable=False, server_default="customer_provided"),
        sa.UniqueConstraint("policy_id", "coverage_code", name="uq_policy_coverages_code"),
        sa.CheckConstraint(
            "availability_state IN ('covered', 'not_covered', 'unavailable', 'unknown', 'not_applicable')",
            name="ck_policy_coverages_state",
        ),
    )

    op.create_table(
        "policy_addons",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("addon_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("limit_paise", sa.BigInteger(), nullable=True),
        sa.Column("terms_reference", sa.String(128), nullable=True),
        sa.Column("source", sa.String(48), nullable=False, server_default="customer_provided"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="customer_declared"),
    )

    op.create_table(
        "policy_exclusions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exclusion_category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_document_reference", sa.String(150), nullable=True),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="customer_declared"),
    )

    op.create_table(
        "policy_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_type", sa.String(48), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("private_object_key", sa.Text(), unique=True, nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False, server_default="application/pdf"),
        sa.Column("file_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source", sa.String(48), nullable=False, server_default="customer_uploaded"),
        sa.Column("is_official_contract", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="document_uploaded"),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "document_type IN ('policy_schedule', 'renewal_document', 'endorsement', 'cancellation_document', 'system_summary', 'supporting_pdf')",
            name="ck_policy_documents_type",
        ),
    )
    op.create_index("ix_policy_documents_policy_ver", "policy_documents", ["policy_id", "version"])

    op.create_table(
        "policy_vehicle_associations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("association_status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="customer_declared"),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("policy_id", "vehicle_id", name="uq_policy_vehicle_assoc"),
    )
    op.create_index("ix_policy_vehicle_assoc_vehicle", "policy_vehicle_associations", ["vehicle_id", "association_status"])

    op.create_table(
        "renewal_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_status", sa.String(32), nullable=False, server_default="eligibility_pending"),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("quote_reference", sa.String(128), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_renewal_requests_customer_policy", "renewal_requests", ["customer_id", "policy_id", "request_status"])

    op.create_table(
        "policy_change_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("change_type", sa.String(48), nullable=False),
        sa.Column("proposed_data_json", sa.JSON(), nullable=False),
        sa.Column("supporting_document_refs", sa.JSON(), nullable=False),
        sa.Column("request_status", sa.String(40), nullable=False, server_default="submitted"),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("effective_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completion_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_policy_change_requests_policy", "policy_change_requests", ["customer_id", "policy_id", "request_status"])

    op.create_table(
        "policy_cancellation_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cancellation_reason", sa.Text(), nullable=False),
        sa.Column("supporting_refs", sa.JSON(), nullable=False),
        sa.Column("request_status", sa.String(40), nullable=False, server_default="submitted"),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("terms_acknowledged", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("confirmed_cancellation_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refund_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("refund_status", sa.String(32), nullable=False, server_default="unavailable"),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_policy_cancellation_requests_policy", "policy_cancellation_requests", ["customer_id", "policy_id", "request_status"])

    op.create_table(
        "insurance_quotes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("insurer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("insurers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_code", sa.String(64), nullable=False),
        sa.Column("insurer_name", sa.String(150), nullable=False),
        sa.Column("product_type", sa.String(32), nullable=False),
        sa.Column("product_name", sa.String(150), nullable=False),
        sa.Column("quote_status", sa.String(32), nullable=False, server_default="requested"),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="unavailable"),
        sa.Column("base_premium_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_premium_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("idv_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("compulsory_deductible_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("voluntary_deductible_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("coverage_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("addons_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("exclusions_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("terms_url", sa.String(255), nullable=True),
        sa.Column("provider_quote_reference", sa.String(128), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_insurance_quotes_customer_vehicle", "insurance_quotes", ["customer_id", "vehicle_id", "quote_status"])

    op.create_table(
        "insurance_proposals",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("quote_id", sa.Uuid(as_uuid=True), sa.ForeignKey("insurance_quotes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_code", sa.String(64), nullable=False),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("proposal_status", sa.String(32), nullable=False, server_default="proposal_pending"),
        sa.Column("terms_acknowledged", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("payment_reference", sa.String(128), nullable=True),
        sa.Column("issuance_status", sa.String(32), nullable=False, server_default="issuance_pending"),
        sa.Column("issued_policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "idempotency_key", name="uq_insurance_proposals_idempotency"),
    )
    op.create_index("ix_insurance_proposals_customer", "insurance_proposals", ["customer_id", "proposal_status"])

    if _is_postgres():
        customer_tables = (
            "vehicle_documents",
            "vehicle_verification_records",
            "policy_coverages",
            "policy_addons",
            "policy_exclusions",
            "policy_documents",
            "policy_vehicle_associations",
            "renewal_requests",
            "policy_change_requests",
            "policy_cancellation_requests",
            "insurance_quotes",
            "insurance_proposals",
        )
        for tbl in customer_tables:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"REVOKE ALL ON {tbl} FROM PUBLIC, anon, authenticated;")
            op.execute(f"GRANT SELECT ON {tbl} TO authenticated;")
            op.execute(
                f"CREATE POLICY {tbl}_select_own ON {tbl} "
                f"FOR SELECT TO authenticated USING (customer_id = auth.uid());"
            )
        op.execute("REVOKE ALL ON insurers FROM PUBLIC, anon, authenticated;")
        op.execute("GRANT SELECT ON insurers TO authenticated;")
        # Protect raw VIN/chassis/engine ciphertexts on vehicles from direct authenticated SQL reads
        op.execute(
            """
            REVOKE ALL ON vehicles FROM authenticated;
            GRANT SELECT (
                id, customer_id, registration_number, display_registration_number, registration_state,
                make, model, variant, manufacturing_year, fuel_type, vehicle_category, body_type,
                engine_cc, transmission, odometer_km, usage_type, purchase_date, estimated_value_paise,
                vin_masked, vehicle_description, vehicle_status, verification_status, verification_source,
                ownership_declaration, deleted_at, archived_at, created_at, updated_at
            ) ON vehicles TO authenticated;
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'storage' AND table_name = 'objects'
                ) THEN
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_schema = 'storage' AND table_name = 'buckets'
                    ) THEN
                        INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
                        VALUES (
                            'customer-documents',
                            'customer-documents',
                            false,
                            10485760,
                            ARRAY['application/pdf', 'image/jpeg', 'image/png', 'image/webp']
                        )
                        ON CONFLICT (id) DO NOTHING;
                    END IF;

                    EXECUTE 'DROP POLICY IF EXISTS customer_documents_select_own ON storage.objects';
                    EXECUTE 'DROP POLICY IF EXISTS customer_documents_insert_own ON storage.objects';
                    EXECUTE 'DROP POLICY IF EXISTS customer_documents_delete_own ON storage.objects';

                    EXECUTE $p$
                        CREATE POLICY customer_documents_select_own ON storage.objects
                        FOR SELECT TO authenticated
                        USING (
                            bucket_id = 'customer-documents'
                            AND (storage.foldername(name))[1] = auth.uid()::text
                        )
                    $p$;
                    EXECUTE $p$
                        CREATE POLICY customer_documents_insert_own ON storage.objects
                        FOR INSERT TO authenticated
                        WITH CHECK (
                            bucket_id = 'customer-documents'
                            AND (storage.foldername(name))[1] = auth.uid()::text
                        )
                    $p$;
                    EXECUTE $p$
                        CREATE POLICY customer_documents_delete_own ON storage.objects
                        FOR DELETE TO authenticated
                        USING (
                            bucket_id = 'customer-documents'
                            AND (storage.foldername(name))[1] = auth.uid()::text
                        )
                    $p$;
                END IF;
            EXCEPTION WHEN insufficient_privilege THEN
                NULL;
            END $$;
            """
        )


def downgrade() -> None:
    if _is_postgres():
        for tbl in (
            "insurance_proposals",
            "insurance_quotes",
            "policy_cancellation_requests",
            "policy_change_requests",
            "renewal_requests",
            "policy_vehicle_associations",
            "policy_documents",
            "policy_exclusions",
            "policy_addons",
            "policy_coverages",
            "vehicle_verification_records",
            "vehicle_documents",
        ):
            op.execute(f"DROP POLICY IF EXISTS {tbl}_select_own ON {tbl};")
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'storage' AND table_name = 'objects'
                ) THEN
                    EXECUTE 'DROP POLICY IF EXISTS customer_documents_select_own ON storage.objects';
                    EXECUTE 'DROP POLICY IF EXISTS customer_documents_insert_own ON storage.objects';
                    EXECUTE 'DROP POLICY IF EXISTS customer_documents_delete_own ON storage.objects';
                END IF;
            EXCEPTION WHEN insufficient_privilege THEN
                NULL;
            END $$;
            """
        )

    op.drop_index("ix_insurance_proposals_customer", table_name="insurance_proposals")
    op.drop_table("insurance_proposals")
    op.drop_index("ix_insurance_quotes_customer_vehicle", table_name="insurance_quotes")
    op.drop_table("insurance_quotes")
    op.drop_index("ix_policy_cancellation_requests_policy", table_name="policy_cancellation_requests")
    op.drop_table("policy_cancellation_requests")
    op.drop_index("ix_policy_change_requests_policy", table_name="policy_change_requests")
    op.drop_table("policy_change_requests")
    op.drop_index("ix_renewal_requests_customer_policy", table_name="renewal_requests")
    op.drop_table("renewal_requests")
    op.drop_index("ix_policy_vehicle_assoc_vehicle", table_name="policy_vehicle_associations")
    op.drop_table("policy_vehicle_associations")
    op.drop_index("ix_policy_documents_policy_ver", table_name="policy_documents")
    op.drop_table("policy_documents")
    op.drop_table("policy_exclusions")
    op.drop_table("policy_addons")
    op.drop_table("policy_coverages")
    op.drop_index("ix_vehicle_verifications_vehicle_time", table_name="vehicle_verification_records")
    op.drop_table("vehicle_verification_records")
    op.drop_index("ix_vehicle_documents_vehicle_active", table_name="vehicle_documents")
    op.drop_table("vehicle_documents")

    with op.batch_alter_table("policies") as batch_op:
        for col_name in (
            "verified_at",
            "issue_date",
            "provider_reference",
            "insurer_contact_json",
            "currency",
            "ncb_percentage",
            "voluntary_deductible_paise",
            "compulsory_deductible_paise",
            "total_premium_paise",
            "tax_paise",
            "information_source",
            "verification_status",
            "insurer_raw_status",
            "product_name",
            "policy_number_masked",
            "insurer_id",
        ):
            batch_op.drop_column(col_name)

    with op.batch_alter_table("vehicles") as batch_op:
        for col_name in (
            "archived_at",
            "ownership_declaration",
            "verification_source",
            "vehicle_status",
            "vehicle_description",
            "engine_encrypted",
            "engine_hash",
            "chassis_encrypted",
            "chassis_hash",
            "vin_encrypted",
            "vin_masked",
            "estimated_value_paise",
            "purchase_date",
            "odometer_km",
            "transmission",
            "engine_cc",
            "body_type",
            "registration_state",
            "display_registration_number",
        ):
            batch_op.drop_column(col_name)

    op.drop_table("insurers")

"""Phase 5: Document Intelligence, PaddleOCR Results, Extracted Fields, Verification, Claim Checklists & ML Claim Prediction Tables + RLS.

Revision ID: 20261130_0007
Revises: 20261130_0006
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0007"
down_revision: str | None = "20261130_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="SET NULL"), nullable=True),
        sa.Column("vehicle_id", sa.Uuid(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("document_type", sa.String(48), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_object_key", sa.Text(), unique=True, nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("file_hash", sa.String(64), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("upload_status", sa.String(32), nullable=False, server_default="upload_pending"),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="uploaded"),
        sa.Column("verification_status", sa.String(40), nullable=False, server_default="pending"),
        sa.Column("malware_scan_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("predicted_document_type", sa.String(48), nullable=True),
        sa.Column("classification_confidence", sa.Numeric(5, 4), nullable=True),
        sa.Column("classification_mismatch", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("retention_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "upload_status IN ('upload_pending', 'uploaded', 'expired', 'failed', 'deleted')",
            name="ck_documents_upload_status",
        ),
        sa.CheckConstraint(
            "processing_status IN ('uploaded', 'validation_pending', 'quarantined', 'queued', 'processing', 'extraction_completed', 'validation_completed', 'review_required', 'completed', 'failed', 'cancelled')",
            name="ck_documents_processing_status",
        ),
        sa.CheckConstraint(
            "verification_status IN ('pending', 'automated_checks_passed', 'mismatch_detected', 'low_confidence', 'review_required', 'source_verification_pending', 'verified_by_authorized_reviewer', 'verified_by_authorized_provider', 'rejected', 'verification_unavailable')",
            name="ck_documents_verification_status",
        ),
        sa.CheckConstraint(
            "malware_scan_status IN ('pending', 'clean', 'infected', 'scan_skipped_unconfigured', 'scan_error')",
            name="ck_documents_malware_status",
        ),
    )
    op.create_index("ix_documents_customer_created", "documents", ["customer_id", "created_at"])
    op.create_index("ix_documents_claim_active", "documents", ["claim_id", "deleted_at"])
    op.create_index("ix_documents_customer_hash", "documents", ["customer_id", "file_hash"])

    op.create_table(
        "document_processing_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(48), nullable=False, server_default="ocr_and_verify"),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("maximum_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_category", sa.String(64), nullable=True),
        sa.Column("safe_error_message", sa.Text(), nullable=True),
        sa.Column("worker_reference", sa.String(128), nullable=True),
        sa.CheckConstraint(
            "processing_status IN ('uploaded', 'validation_pending', 'quarantined', 'queued', 'processing', 'extraction_completed', 'validation_completed', 'review_required', 'completed', 'failed', 'cancelled')",
            name="ck_doc_jobs_processing_status",
        ),
    )
    op.create_index("ix_doc_jobs_doc_queued", "document_processing_jobs", ["document_id", "queued_at"])
    op.create_index("ix_doc_jobs_customer_status", "document_processing_jobs", ["customer_id", "processing_status"])

    op.create_table(
        "document_ocr_results",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ocr_provider", sa.String(64), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False),
        sa.Column("language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("processing_status", sa.String(32), nullable=False),
        sa.Column("extracted_text_redacted", sa.Text(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("processing_duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("mean_confidence", sa.Numeric(5, 4), nullable=True),
        sa.Column("pages_metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_doc_ocr_results_doc_created", "document_ocr_results", ["document_id", "created_at"])

    op.create_table(
        "document_extracted_fields",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_name", sa.String(64), nullable=False),
        sa.Column("extracted_value", sa.Text(), nullable=True),
        sa.Column("data_type", sa.String(32), nullable=False, server_default="string"),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=False, server_default="0.0"),
        sa.Column("page_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("bounding_coordinates_json", sa.JSON(), nullable=True),
        sa.Column("extraction_method", sa.String(48), nullable=False, server_default="paddleocr_rule"),
        sa.Column("validation_status", sa.String(24), nullable=False, server_default="unverified"),
        sa.Column("review_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("validation_status IN ('valid', 'invalid', 'missing', 'unverified')", name="ck_doc_ext_fields_val_status"),
        sa.CheckConstraint("review_status IN ('pending', 'accepted', 'corrected', 'rejected')", name="ck_doc_ext_fields_rev_status"),
    )
    op.create_index("ix_doc_ext_fields_doc", "document_extracted_fields", ["document_id", "field_name"])

    op.create_table(
        "document_verification_results",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("verification_type", sa.String(48), nullable=False),
        sa.Column("verification_status", sa.String(40), nullable=False),
        sa.Column("validation_rule", sa.String(100), nullable=False),
        sa.Column("result_summary", sa.Text(), nullable=False),
        sa.Column("source_reference", sa.String(128), nullable=True),
        sa.Column("reviewed_by", sa.String(128), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "verification_status IN ('automated_checks_passed', 'mismatch_detected', 'low_confidence', 'review_required', 'source_verification_pending', 'verified_by_authorized_reviewer', 'verified_by_authorized_provider', 'rejected', 'verification_unavailable')",
            name="ck_doc_verif_status",
        ),
    )
    op.create_index("ix_doc_verif_doc_created", "document_verification_results", ["document_id", "created_at"])

    op.create_table(
        "document_correction_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_document_type", sa.String(48), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_doc_corr_req_doc", "document_correction_requests", ["document_id", "created_at"])

    op.create_table(
        "claim_document_requirements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requirement_type", sa.String(48), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("status", sa.String(40), nullable=False, server_default="missing"),
        sa.Column("source_rule", sa.String(100), nullable=False),
        sa.Column("linked_document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("satisfied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('required', 'not_required', 'missing', 'uploaded', 'processing', 'review_required', 'accepted', 'rejected', 'additional_information_required')",
            name="ck_claim_doc_req_status",
        ),
    )
    op.create_index("ix_claim_doc_req_claim", "claim_document_requirements", ["claim_id", "requirement_type"])

    op.create_table(
        "claim_model_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("model_name", sa.String(64), nullable=False),
        sa.Column("version", sa.String(64), unique=True, nullable=False),
        sa.Column("algorithm", sa.String(64), nullable=False),
        sa.Column("artifact_reference", sa.Text(), nullable=False),
        sa.Column("feature_schema_version", sa.String(32), nullable=False, server_default="v1"),
        sa.Column("training_dataset_reference", sa.String(128), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("deployment_status", sa.String(32), nullable=False, server_default="candidate"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "deployment_status IN ('candidate', 'evaluated', 'approved', 'deployed', 'retired', 'rejected')",
            name="ck_claim_model_deployment_status",
        ),
    )
    op.create_index("ix_claim_model_versions_status", "claim_model_versions", ["model_name", "deployment_status"])

    op.create_table(
        "claim_predictions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_version_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claim_model_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("prediction_status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("predicted_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("lower_estimate_paise", sa.BigInteger(), nullable=True),
        sa.Column("upper_estimate_paise", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("feature_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("claim_version_at_prediction", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_stale", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("customer_readable_summary", sa.Text(), nullable=False),
        sa.Column("disclaimer", sa.Text(), nullable=False),
        sa.Column("predicted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "prediction_status IN ('queued', 'processing', 'completed', 'unavailable', 'failed', 'expired', 'superseded')",
            name="ck_claim_predictions_status",
        ),
    )
    op.create_index("ix_claim_predictions_claim_created", "claim_predictions", ["claim_id", "created_at"])
    op.create_index("ix_claim_predictions_customer", "claim_predictions", ["customer_id", "created_at"])

    op.create_table(
        "claim_prediction_explanations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("prediction_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claim_predictions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("explanation_method", sa.String(48), nullable=False),
        sa.Column("feature_contributions_json", sa.JSON(), nullable=False),
        sa.Column("customer_summary", sa.Text(), nullable=False),
        sa.Column("explanation_status", sa.String(24), nullable=False, server_default="completed"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "explanation_status IN ('completed', 'fallback', 'failed')",
            name="ck_claim_pred_expl_status",
        ),
    )
    op.create_index("ix_claim_pred_expl_pred", "claim_prediction_explanations", ["prediction_id"])

    op.create_table(
        "claim_prediction_outcomes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("prediction_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claim_predictions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actual_assessed_paise", sa.BigInteger(), nullable=True),
        sa.Column("actual_settled_paise", sa.BigInteger(), nullable=True),
        sa.Column("absolute_error_paise", sa.BigInteger(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_claim_pred_outcomes_claim", "claim_prediction_outcomes", ["claim_id", "recorded_at"])

    if _is_postgres():
        customer_tables = (
            "documents",
            "document_processing_jobs",
            "document_ocr_results",
            "document_extracted_fields",
            "document_verification_results",
            "document_correction_requests",
            "claim_document_requirements",
            "claim_predictions",
            "claim_prediction_explanations",
            "claim_prediction_outcomes",
        )
        for tbl in customer_tables:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"REVOKE ALL ON {tbl} FROM PUBLIC, anon, authenticated;")
            op.execute(f"GRANT SELECT ON {tbl} TO authenticated;")
            op.execute(
                f"CREATE POLICY {tbl}_select_own ON {tbl} "
                f"FOR SELECT TO authenticated USING (customer_id = auth.uid());"
            )
        op.execute("REVOKE ALL ON claim_model_versions FROM PUBLIC, anon, authenticated;")


def downgrade() -> None:
    if _is_postgres():
        for tbl in (
            "claim_prediction_outcomes",
            "claim_prediction_explanations",
            "claim_predictions",
            "claim_document_requirements",
            "document_correction_requests",
            "document_verification_results",
            "document_extracted_fields",
            "document_ocr_results",
            "document_processing_jobs",
            "documents",
        ):
            op.execute(f"DROP POLICY IF EXISTS {tbl}_select_own ON {tbl};")

    op.drop_table("claim_prediction_outcomes")
    op.drop_table("claim_prediction_explanations")
    op.drop_table("claim_predictions")
    op.drop_table("claim_model_versions")
    op.drop_table("claim_document_requirements")
    op.drop_table("document_correction_requests")
    op.drop_table("document_verification_results")
    op.drop_table("document_extracted_fields")
    op.drop_table("document_ocr_results")
    op.drop_table("document_processing_jobs")
    op.drop_table("documents")

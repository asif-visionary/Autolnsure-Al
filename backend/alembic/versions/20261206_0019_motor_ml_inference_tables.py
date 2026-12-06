"""Motor Insurance ML Inference, Model Registry, Predictions, Fraud Assessments, Reserves & Review Events.

Revision ID: 20261206_0019
Revises: 20261206_0018
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0019"
down_revision: str | None = "20261206_0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "motor_ml_model_registry",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("model_name", sa.String(64), nullable=False),
        sa.Column("model_type", sa.String(32), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False),
        sa.Column("artifact_reference", sa.Text(), nullable=True),
        sa.Column("artifact_checksum", sa.String(128), nullable=True),
        sa.Column("feature_schema_version", sa.String(32), nullable=False, server_default="v1"),
        sa.Column("preprocessing_version", sa.String(32), nullable=False, server_default="v1"),
        sa.Column("evaluation_metrics_json", sa.JSON(), nullable=False),
        sa.Column("validation_status", sa.String(24), nullable=False, server_default="VALIDATED"),
        sa.Column("deployment_status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("model_name", "model_version", name="uq_motor_ml_registry_name_ver"),
    )
    op.create_index(
        "ix_motor_ml_registry_type_status",
        "motor_ml_model_registry",
        ["model_type", "deployment_status"],
    )

    op.create_table(
        "motor_ml_processing_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("claim_prediction_status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("fraud_assessment_status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("reserve_estimation_status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("requested_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("safe_error_message", sa.Text(), nullable=True),
        sa.Column("missing_fields_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_ml_jobs_claim_created", "motor_ml_processing_jobs", ["claim_id", "created_at"])

    op.create_table(
        "motor_claim_predictions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "processing_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_ml_processing_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "model_registry_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_ml_model_registry.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("predicted_claim_amount_paise", sa.BigInteger(), nullable=True),
        sa.Column("lower_estimate_paise", sa.BigInteger(), nullable=True),
        sa.Column("upper_estimate_paise", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("uncertainty_metadata_json", sa.JSON(), nullable=False),
        sa.Column("feature_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("execution_status", sa.String(24), nullable=False, server_default="COMPLETED"),
        sa.Column("prediction_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("feature_schema_version", sa.String(32), nullable=False, server_default="v1"),
        sa.Column("model_version", sa.String(64), nullable=False, server_default="unknown"),
        sa.Column("disclaimer", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_claim_pred_claim_created", "motor_claim_predictions", ["claim_id", "created_at"])

    op.create_table(
        "motor_fraud_assessments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "processing_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_ml_processing_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "model_registry_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_ml_model_registry.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("score_type", sa.String(48), nullable=False, server_default="anomaly_and_rule_indicator"),
        sa.Column("risk_score", sa.Float(), nullable=True),
        sa.Column("risk_category", sa.String(16), nullable=False, server_default="LOW"),
        sa.Column("risk_indicators_json", sa.JSON(), nullable=False),
        sa.Column("explanation_metadata_json", sa.JSON(), nullable=False),
        sa.Column("execution_status", sa.String(24), nullable=False, server_default="COMPLETED"),
        sa.Column("assessment_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("human_review_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("model_version", sa.String(64), nullable=False, server_default="unknown"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_fraud_claim_created", "motor_fraud_assessments", ["claim_id", "created_at"])

    op.create_table(
        "motor_reserve_estimates",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "processing_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_ml_processing_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "model_registry_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("motor_ml_model_registry.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("estimated_reserve_paise", sa.BigInteger(), nullable=True),
        sa.Column("lower_bound_paise", sa.BigInteger(), nullable=True),
        sa.Column("upper_bound_paise", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("estimation_method", sa.String(48), nullable=False, server_default="deterministic_rule"),
        sa.Column("methodology_version", sa.String(64), nullable=False, server_default="deterministic_reserve_v1"),
        sa.Column("assumptions_json", sa.JSON(), nullable=False),
        sa.Column("input_reference_json", sa.JSON(), nullable=False),
        sa.Column("execution_status", sa.String(24), nullable=False, server_default="COMPLETED"),
        sa.Column("estimation_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_reserve_claim_created", "motor_reserve_estimates", ["claim_id", "created_at"])

    op.create_table(
        "motor_ml_review_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ml_result_type", sa.String(32), nullable=False),
        sa.Column("reviewer_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("review_outcome", sa.String(48), nullable=False),
        sa.Column("review_notes", sa.Text(), nullable=False),
        sa.Column("previous_result_reference", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_motor_ml_review_claim_created", "motor_ml_review_events", ["claim_id", "created_at"])

    if _is_postgres():
        for tbl in (
            "motor_ml_model_registry",
            "motor_ml_processing_jobs",
            "motor_claim_predictions",
            "motor_fraud_assessments",
            "motor_reserve_estimates",
            "motor_ml_review_events",
        ):
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("motor_ml_review_events")
    op.drop_table("motor_reserve_estimates")
    op.drop_table("motor_fraud_assessments")
    op.drop_table("motor_claim_predictions")
    op.drop_table("motor_ml_processing_jobs")
    op.drop_table("motor_ml_model_registry")

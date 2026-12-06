"""SQLAlchemy 2.x ORM models for Motor Insurance ML Inference, Registry, Jobs & Human Review."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MotorMLModelRegistry(Base):
    __tablename__ = "motor_ml_model_registry"
    __table_args__ = (
        UniqueConstraint("model_name", "model_version", name="uq_motor_ml_registry_name_ver"),
        CheckConstraint(
            "model_type IN ('claim_prediction', 'fraud_detection', 'reserve_estimation')",
            name="ck_motor_ml_registry_type",
        ),
        CheckConstraint(
            "validation_status IN ('DEVELOPMENT', 'VALIDATED', 'ACTIVE', 'RETIRED', 'DISABLED')",
            name="ck_motor_ml_registry_val_status",
        ),
        CheckConstraint(
            "deployment_status IN ('DEVELOPMENT', 'VALIDATED', 'ACTIVE', 'RETIRED', 'DISABLED')",
            name="ck_motor_ml_registry_dep_status",
        ),
        Index("ix_motor_ml_registry_type_status", "model_type", "deployment_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_type: Mapped[str] = mapped_column(String(32), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    artifact_checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)
    feature_schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    preprocessing_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    evaluation_metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="VALIDATED")
    deployment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MotorMLProcessingJob(Base):
    __tablename__ = "motor_ml_processing_jobs"
    __table_args__ = (
        CheckConstraint(
            "job_status IN ('PENDING', 'WAITING_FOR_DOCUMENTS', 'DATA_PENDING', 'DATA_VALIDATION', "
            "'PROCESSING', 'PARTIALLY_COMPLETED', 'COMPLETED', 'FAILED', 'MODEL_UNAVAILABLE', 'REVIEW_REQUIRED')",
            name="ck_motor_ml_jobs_status",
        ),
        Index("ix_motor_ml_jobs_claim_created", "claim_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    claim_prediction_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    fraud_assessment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    reserve_estimation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    requested_by_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    safe_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    missing_fields_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class MotorClaimPrediction(Base):
    __tablename__ = "motor_claim_predictions"
    __table_args__ = (
        Index("ix_motor_claim_pred_claim_created", "claim_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    processing_job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_ml_processing_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    model_registry_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_ml_model_registry.id", ondelete="SET NULL"),
        nullable=True,
    )
    predicted_claim_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    lower_estimate_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    upper_estimate_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    uncertainty_metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    feature_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    execution_status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    prediction_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    feature_schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MotorFraudAssessment(Base):
    __tablename__ = "motor_fraud_assessments"
    __table_args__ = (
        CheckConstraint(
            "risk_category IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="ck_motor_fraud_risk_cat",
        ),
        Index("ix_motor_fraud_claim_created", "claim_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    processing_job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_ml_processing_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    model_registry_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_ml_model_registry.id", ondelete="SET NULL"),
        nullable=True,
    )
    score_type: Mapped[str] = mapped_column(
        String(48), nullable=False, default="anomaly_and_rule_indicator"
    )
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_category: Mapped[str] = mapped_column(String(16), nullable=False, default="LOW")
    risk_indicators_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    explanation_metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    execution_status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    assessment_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    human_review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MotorReserveEstimate(Base):
    __tablename__ = "motor_reserve_estimates"
    __table_args__ = (
        Index("ix_motor_reserve_claim_created", "claim_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    processing_job_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_ml_processing_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    model_registry_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("motor_ml_model_registry.id", ondelete="SET NULL"),
        nullable=True,
    )
    estimated_reserve_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    lower_bound_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    upper_bound_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    estimation_method: Mapped[str] = mapped_column(String(48), nullable=False, default="deterministic_rule")
    methodology_version: Mapped[str] = mapped_column(
        String(64), nullable=False, default="deterministic_reserve_v1"
    )
    assumptions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    input_reference_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    execution_status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    estimation_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MotorMLReviewEvent(Base):
    __tablename__ = "motor_ml_review_events"
    __table_args__ = (
        CheckConstraint(
            "ml_result_type IN ('claim_prediction', 'fraud_assessment', 'reserve_estimate', 'combined')",
            name="ck_motor_ml_review_type",
        ),
        Index("ix_motor_ml_review_claim_created", "claim_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    ml_result_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    review_outcome: Mapped[str] = mapped_column(String(48), nullable=False)
    review_notes: Mapped[str] = mapped_column(Text, nullable=False)
    previous_result_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

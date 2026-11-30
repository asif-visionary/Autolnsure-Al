"""SQLAlchemy 2.x models for Phase 5 ML Claim Model Registry, Predictions, Explanations & Outcomes."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ClaimModelVersion(Base):
    __tablename__ = "claim_model_versions"
    __table_args__ = (
        CheckConstraint(
            "deployment_status IN ('candidate', 'evaluated', 'approved', 'deployed', 'retired', 'rejected')",
            name="ck_claim_model_deployment_status",
        ),
        Index("ix_claim_model_versions_status", "model_name", "deployment_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_reference: Mapped[str] = mapped_column(Text, nullable=False)
    feature_schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    training_dataset_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    deployment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="candidate")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ClaimPrediction(Base):
    __tablename__ = "claim_predictions"
    __table_args__ = (
        CheckConstraint(
            "prediction_status IN ('queued', 'processing', 'completed', 'unavailable', 'failed', 'expired', 'superseded')",
            name="ck_claim_predictions_status",
        ),
        Index("ix_claim_predictions_claim_created", "claim_id", "created_at"),
        Index("ix_claim_predictions_customer", "customer_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    model_version_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claim_model_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    prediction_status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    predicted_amount_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    lower_estimate_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    upper_estimate_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    feature_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    claim_version_at_prediction: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    customer_readable_summary: Mapped[str] = mapped_column(Text, nullable=False)
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    predicted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimPredictionExplanation(Base):
    __tablename__ = "claim_prediction_explanations"
    __table_args__ = (
        CheckConstraint(
            "explanation_status IN ('completed', 'fallback', 'failed')",
            name="ck_claim_pred_expl_status",
        ),
        Index("ix_claim_pred_expl_pred", "prediction_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    prediction_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claim_predictions.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    explanation_method: Mapped[str] = mapped_column(String(48), nullable=False)
    feature_contributions_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    customer_summary: Mapped[str] = mapped_column(Text, nullable=False)
    explanation_status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ClaimPredictionOutcome(Base):
    __tablename__ = "claim_prediction_outcomes"
    __table_args__ = (
        Index("ix_claim_pred_outcomes_claim", "claim_id", "recorded_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    prediction_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claim_predictions.id", ondelete="CASCADE"),
        nullable=False,
    )
    claim_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    actual_assessed_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actual_settled_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    absolute_error_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

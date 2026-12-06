"""MotorClaimMLOrchestrator coordinating feature prep, independent model execution, partial-success persistence, and staff notifications."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.modules.dashboard.models import Claim, Policy
from app.modules.motor.ml.claim_prediction.adapter import ClaimPredictionAdapter
from app.modules.motor.ml.feature_pipeline import extract_motor_claim_features
from app.modules.motor.ml.fraud_detection.adapter import FraudDetectionAdapter
from app.modules.motor.ml.model_registry import MotorMLModelRegistryService
from app.modules.motor.ml.models import (
    MotorClaimPrediction,
    MotorFraudAssessment,
    MotorMLProcessingJob,
    MotorMLReviewEvent,
    MotorReserveEstimate,
)
from app.modules.motor.ml.reserve_estimation.adapter import ReserveEstimationAdapter
from app.modules.staff.models import StaffAssignment, StaffAuditLog, StaffNotification


class MotorClaimMLOrchestrator:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings | None = None,
        prediction_adapter: ClaimPredictionAdapter | None = None,
        fraud_adapter: FraudDetectionAdapter | None = None,
        reserve_adapter: ReserveEstimationAdapter | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.registry = MotorMLModelRegistryService(db, self.settings)
        self.prediction_adapter = prediction_adapter or ClaimPredictionAdapter(self.settings)
        self.fraud_adapter = fraud_adapter or FraudDetectionAdapter()
        self.reserve_adapter = reserve_adapter or ReserveEstimationAdapter()

    async def enqueue_or_get_job(
        self,
        *,
        claim_id: UUID,
        requested_by_user_id: UUID | None,
        force_reprocess: bool = False,
    ) -> MotorMLProcessingJob:
        claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Motor claim not found.", status.HTTP_404_NOT_FOUND)

        if not force_reprocess:
            existing = await self.db.scalar(
                select(MotorMLProcessingJob)
                .where(
                    MotorMLProcessingJob.claim_id == claim_id,
                    MotorMLProcessingJob.job_status.in_(
                        ("PENDING", "DATA_VALIDATION", "PROCESSING", "COMPLETED", "PARTIALLY_COMPLETED")
                    ),
                )
                .order_by(MotorMLProcessingJob.created_at.desc())
            )
            if existing is not None:
                return existing

        job = MotorMLProcessingJob(
            claim_id=claim_id,
            job_status="PENDING",
            requested_by_user_id=requested_by_user_id,
            missing_fields_json=[],
        )
        self.db.add(job)
        await self.db.commit()
        await self.db.refresh(job)
        return job

    async def _load_peer_fraud_rows(self, exclude_claim_id: UUID) -> list[list[float]]:
        claims = (
            await self.db.scalars(
                select(Claim)
                .where(Claim.id != exclude_claim_id)
                .order_by(Claim.created_at.desc())
                .limit(50)
            )
        ).all()
        if not claims:
            return []
        policy_ids = list({c.policy_id for c in claims})
        policies = (await self.db.scalars(select(Policy).where(Policy.id.in_(policy_ids)))).all()
        pol_map = {p.id: p for p in policies}

        rows: list[list[float]] = []
        for c in claims:
            pol = pol_map.get(c.policy_id)
            idv = float(pol.idv_paise if pol and pol.idv_paise > 0 else 500_000_00)
            est = float(c.customer_estimated_amount_paise or 0)
            ratio = est / max(idv, 1.0)
            days_from_start = 30.0
            if pol and pol.effective_from and c.accident_at:
                eff = pol.effective_from.replace(tzinfo=UTC) if pol.effective_from.tzinfo is None else pol.effective_from
                acc = c.accident_at.replace(tzinfo=UTC) if c.accident_at.tzinfo is None else c.accident_at
                days_from_start = max(0.0, (acc - eff).total_seconds() / 86400.0)
            rows.append([ratio, days_from_start, 1.0, est / 100.0])
        return rows

    async def execute_job(self, job_id: UUID) -> MotorMLProcessingJob:
        job = await self.db.scalar(select(MotorMLProcessingJob).where(MotorMLProcessingJob.id == job_id))
        if job is None:
            raise AppError("ML_JOB_NOT_FOUND", "ML processing job not found.", status.HTTP_404_NOT_FOUND)

        t0 = time.monotonic()
        now = datetime.now(UTC)
        job.job_status = "PROCESSING"
        job.started_at = now
        job.attempt_count += 1
        await self.db.commit()

        bundle = await extract_motor_claim_features(self.db, job.claim_id)
        if bundle is None:
            job.job_status = "FAILED"
            job.error_code = "CLAIM_NOT_FOUND"
            job.safe_error_message = "Associated motor claim no longer exists."
            job.completed_at = datetime.now(UTC)
            await self.db.commit()
            await self.db.refresh(job)
            return job

        if bundle.missing_required_fields:
            job.job_status = "DATA_PENDING"
            job.missing_fields_json = bundle.missing_required_fields
            job.safe_error_message = "Missing required vehicle or policy records for ML inference."
            job.completed_at = datetime.now(UTC)
            await self.db.commit()
            await self.db.refresh(job)
            return job

        pred_reg = await self.registry.get_active_model("claim_prediction")
        fraud_reg = await self.registry.get_active_model("fraud_detection")
        reserve_reg = await self.registry.get_active_model("reserve_estimation")

        # 1. Claim Amount Prediction
        if bundle.prediction_valid:
            pred_res = self.prediction_adapter.execute(
                features=bundle.prediction_features,
                registry_entry=pred_reg,
            )
        else:
            from app.modules.intelligence.features import (
                FEATURE_SCHEMA_VERSION,
                MANDATORY_PREDICTION_DISCLAIMER,
            )
            from app.modules.motor.ml.claim_prediction.schemas import ClaimPredictionAdapterResult

            pred_res = ClaimPredictionAdapterResult(
                execution_status="DATA_PENDING",
                predicted_claim_amount_paise=None,
                lower_estimate_paise=None,
                upper_estimate_paise=None,
                currency="INR",
                model_version=pred_reg.model_version if pred_reg else "none",
                feature_schema_version=FEATURE_SCHEMA_VERSION,
                uncertainty_metadata={},
                disclaimer=MANDATORY_PREDICTION_DISCLAIMER,
                error_message="; ".join(bundle.prediction_invalid_reasons),
            )

        self.db.add(
            MotorClaimPrediction(
                claim_id=bundle.claim_id,
                processing_job_id=job.id,
                model_registry_id=pred_reg.id if pred_reg else None,
                predicted_claim_amount_paise=pred_res.predicted_claim_amount_paise,
                lower_estimate_paise=pred_res.lower_estimate_paise,
                upper_estimate_paise=pred_res.upper_estimate_paise,
                currency=pred_res.currency,
                uncertainty_metadata_json={
                    **pred_res.uncertainty_metadata,
                    "data_provenance": bundle.data_provenance,
                    "error_message": pred_res.error_message,
                },
                feature_snapshot_json=bundle.prediction_features,
                execution_status=pred_res.execution_status,
                prediction_timestamp=now if pred_res.execution_status == "COMPLETED" else None,
                feature_schema_version=pred_res.feature_schema_version,
                model_version=pred_res.model_version,
                disclaimer=pred_res.disclaimer,
            )
        )
        job.claim_prediction_status = pred_res.execution_status

        # 2. Fraud Risk Assessment
        peer_rows = await self._load_peer_fraud_rows(bundle.claim_id)
        fraud_res = self.fraud_adapter.execute(
            features=bundle.fraud_features,
            peer_feature_rows=peer_rows,
            registry_entry=fraud_reg,
        )
        fraud_row = MotorFraudAssessment(
            claim_id=bundle.claim_id,
            processing_job_id=job.id,
            model_registry_id=fraud_reg.id if fraud_reg else None,
            score_type=fraud_res.score_type,
            risk_score=fraud_res.risk_score,
            risk_category=fraud_res.risk_category,
            risk_indicators_json=fraud_res.risk_indicators,
            explanation_metadata_json={
                **fraud_res.explanation_metadata,
                "error_message": fraud_res.error_message,
            },
            execution_status=fraud_res.execution_status,
            assessment_timestamp=now if fraud_res.execution_status == "COMPLETED" else None,
            human_review_status="pending",
            model_version=fraud_res.model_version,
        )
        self.db.add(fraud_row)
        job.fraud_assessment_status = fraud_res.execution_status

        # 3. Reserve Estimation (deterministic business rule)
        reserve_res = self.reserve_adapter.execute(
            inputs=bundle.reserve_inputs,
            predicted_claim_amount_paise=pred_res.predicted_claim_amount_paise,
            registry_entry=reserve_reg,
        )
        self.db.add(
            MotorReserveEstimate(
                claim_id=bundle.claim_id,
                processing_job_id=job.id,
                model_registry_id=None,  # Deterministic rule, not a trained ML artifact
                estimated_reserve_paise=reserve_res.estimated_reserve_paise,
                lower_bound_paise=reserve_res.lower_bound_paise,
                upper_bound_paise=reserve_res.upper_bound_paise,
                currency=reserve_res.currency,
                estimation_method=reserve_res.estimation_method,
                methodology_version=reserve_res.methodology_version,
                assumptions_json=reserve_res.assumptions,
                input_reference_json={
                    **reserve_res.input_reference,
                    "error_message": reserve_res.error_message,
                },
                execution_status=reserve_res.execution_status,
                estimation_timestamp=now if reserve_res.execution_status == "COMPLETED" else None,
            )
        )
        job.reserve_estimation_status = reserve_res.execution_status

        statuses = [pred_res.execution_status, fraud_res.execution_status, reserve_res.execution_status]
        completed_count = sum(1 for s in statuses if s == "COMPLETED")
        if completed_count == 3:
            job.job_status = "COMPLETED"
        elif completed_count > 0:
            job.job_status = "PARTIALLY_COMPLETED"
            errors = [e for e in (pred_res.error_message, fraud_res.error_message, reserve_res.error_message) if e]
            job.safe_error_message = "; ".join(errors) if errors else "One or more ML components did not complete."
        else:
            job.job_status = "FAILED"
            errors = [e for e in (pred_res.error_message, fraud_res.error_message, reserve_res.error_message) if e]
            job.safe_error_message = "; ".join(errors) if errors else "All ML components failed."

        job.duration_ms = max(1, int((time.monotonic() - t0) * 1000))
        job.completed_at = datetime.now(UTC)

        # Notify assigned staff if a StaffAssignment exists for this claim
        assigned = await self.db.scalar(
            select(StaffAssignment).where(
                StaffAssignment.claim_id == bundle.claim_id,
                StaffAssignment.is_current.is_(True),
                StaffAssignment.staff_user_id.is_not(None),
            )
        )
        if assigned and assigned.staff_user_id:
            self.db.add(
                StaffNotification(
                    staff_id=assigned.staff_user_id,
                    title=f"ML Assessment {job.job_status.replace('_', ' ').title()}",
                    body=f"Motor claim ML inference finished with status {job.job_status}. Human review required.",
                    category="claim",
                    severity="info",
                    related_entity_type="claim",
                    related_entity_id=bundle.claim_id,
                )
            )

        await self.db.commit()
        await self.db.refresh(job)

        if fraud_res.execution_status == "COMPLETED" and fraud_res.risk_category in ("HIGH", "CRITICAL"):
            from app.modules.fraud.service import FraudInvestigationService

            await FraudInvestigationService(self.db).create_investigation_if_triggered(
                claim_id=bundle.claim_id,
                fraud_assessment_id=fraud_row.id,
                trigger_type="ml_critical_anomaly" if fraud_res.risk_category == "CRITICAL" else "ml_high_risk",
                risk_category=fraud_res.risk_category,
                actor_user_id=job.requested_by_user_id or bundle.customer_id,
            )
        return job

    async def record_human_review(
        self,
        *,
        claim_id: UUID,
        reviewer_user_id: UUID,
        reviewer_role: str,
        ml_result_type: str,
        review_outcome: str,
        review_notes: str,
    ) -> MotorMLReviewEvent:
        claim = await self.db.scalar(select(Claim).where(Claim.id == claim_id))
        if claim is None:
            raise AppError("CLAIM_NOT_FOUND", "Motor claim not found.", status.HTTP_404_NOT_FOUND)

        latest_fraud = await self.db.scalar(
            select(MotorFraudAssessment)
            .where(MotorFraudAssessment.claim_id == claim_id)
            .order_by(MotorFraudAssessment.created_at.desc())
        )
        if ml_result_type in ("fraud_assessment", "combined") and latest_fraud is not None:
            if review_outcome == "escalated_to_fraud":
                latest_fraud.human_review_status = "escalated"
            elif review_outcome in ("verified", "acknowledged"):
                latest_fraud.human_review_status = "cleared"

        event = MotorMLReviewEvent(
            claim_id=claim_id,
            ml_result_type=ml_result_type,
            reviewer_user_id=reviewer_user_id,
            review_outcome=review_outcome,
            review_notes=review_notes,
            previous_result_reference=str(latest_fraud.id) if latest_fraud else None,
        )
        self.db.add(event)
        self.db.add(
            StaffAuditLog(
                actor_id=reviewer_user_id,
                actor_role=reviewer_role,
                action="motor_ml.human_review_recorded",
                resource_type="claim",
                resource_id=str(claim_id),
                details_json={"ml_result_type": ml_result_type, "review_outcome": review_outcome},
            )
        )
        await self.db.commit()
        await self.db.refresh(event)

        if review_outcome == "escalated_to_fraud":
            from app.modules.fraud.service import FraudInvestigationService

            await FraudInvestigationService(self.db).create_investigation_if_triggered(
                claim_id=claim_id,
                fraud_assessment_id=latest_fraud.id if latest_fraud else None,
                trigger_type="claims_officer_escalation",
                risk_category=latest_fraud.risk_category if latest_fraud else "HIGH",
                actor_user_id=reviewer_user_id,
            )
        return event

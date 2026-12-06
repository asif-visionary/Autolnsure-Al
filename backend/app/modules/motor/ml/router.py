"""FastAPI routes for Motor Insurance ML Inference, Staff ML Review & Admin ML Operations."""

from __future__ import annotations

import hmac
from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db, get_session_factory
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.modules.motor.ml.model_monitoring import MotorMLMonitoringService
from app.modules.motor.ml.model_registry import MotorMLModelRegistryService
from app.modules.motor.ml.models import (
    MotorClaimPrediction,
    MotorFraudAssessment,
    MotorMLProcessingJob,
    MotorMLReviewEvent,
    MotorReserveEstimate,
)
from app.modules.motor.ml.orchestrator import MotorClaimMLOrchestrator
from app.modules.motor.ml.schemas import (
    MotorClaimPredictionResponse,
    MotorFraudAssessmentResponse,
    MotorMLCombinedResultsResponse,
    MotorMLHumanReviewRequest,
    MotorMLJobStatusResponse,
    MotorMLProcessRequest,
    MotorMLRegistryStatusUpdateRequest,
    MotorMLReviewEventResponse,
    MotorReserveEstimateResponse,
)
from app.modules.staff.models import StaffAuditLog
from app.modules.staff.rbac import StaffPrincipal, require_staff_permissions

logger = get_logger(__name__)

router = APIRouter(tags=["Motor ML Inference"])


def _verify_internal_token(
    x_internal_service_token: str = Header(default="", alias="X-Internal-Service-Token"),
) -> None:
    expected = get_settings().internal_service_token
    if not x_internal_service_token or not hmac.compare_digest(x_internal_service_token, expected):
        raise AppError("FORBIDDEN_INTERNAL_ENDPOINT", "Internal service authorization required.", status.HTTP_403_FORBIDDEN)


async def run_motor_ml_job_in_background(job_id: UUID) -> None:
    try:
        session_factory = get_session_factory()
        async with session_factory() as session:
            await MotorClaimMLOrchestrator(session).execute_job(job_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("background_motor_ml_job_error", job_id=str(job_id), err=type(exc).__name__)


def _job_to_dto(j: MotorMLProcessingJob) -> MotorMLJobStatusResponse:
    return MotorMLJobStatusResponse(
        id=j.id,
        claim_id=j.claim_id,
        job_status=j.job_status,
        claim_prediction_status=j.claim_prediction_status,
        fraud_assessment_status=j.fraud_assessment_status,
        reserve_estimation_status=j.reserve_estimation_status,
        attempt_count=j.attempt_count,
        duration_ms=j.duration_ms,
        error_code=j.error_code,
        safe_error_message=j.safe_error_message,
        missing_fields=list(j.missing_fields_json or []),
        requested_at=j.requested_at,
        started_at=j.started_at,
        completed_at=j.completed_at,
    )


def _pred_to_dto(p: MotorClaimPrediction) -> MotorClaimPredictionResponse:
    return MotorClaimPredictionResponse(
        id=p.id,
        claim_id=p.claim_id,
        processing_job_id=p.processing_job_id,
        predicted_claim_amount_paise=p.predicted_claim_amount_paise,
        lower_estimate_paise=p.lower_estimate_paise,
        upper_estimate_paise=p.upper_estimate_paise,
        currency=p.currency,
        uncertainty_metadata=dict(p.uncertainty_metadata_json or {}),
        execution_status=p.execution_status,
        prediction_timestamp=p.prediction_timestamp,
        feature_schema_version=p.feature_schema_version,
        model_version=p.model_version,
        disclaimer=p.disclaimer,
    )


def _fraud_to_dto(f: MotorFraudAssessment) -> MotorFraudAssessmentResponse:
    return MotorFraudAssessmentResponse(
        id=f.id,
        claim_id=f.claim_id,
        processing_job_id=f.processing_job_id,
        score_type=f.score_type,
        risk_score=f.risk_score,
        risk_category=f.risk_category,
        risk_indicators=list(f.risk_indicators_json or []),
        explanation_metadata=dict(f.explanation_metadata_json or {}),
        execution_status=f.execution_status,
        assessment_timestamp=f.assessment_timestamp,
        human_review_status=f.human_review_status,
        model_version=f.model_version,
    )


def _reserve_to_dto(r: MotorReserveEstimate) -> MotorReserveEstimateResponse:
    return MotorReserveEstimateResponse(
        id=r.id,
        claim_id=r.claim_id,
        processing_job_id=r.processing_job_id,
        estimated_reserve_paise=r.estimated_reserve_paise,
        lower_bound_paise=r.lower_bound_paise,
        upper_bound_paise=r.upper_bound_paise,
        currency=r.currency,
        estimation_method=r.estimation_method,
        methodology_version=r.methodology_version,
        assumptions=list(r.assumptions_json or []),
        input_reference=dict(r.input_reference_json or {}),
        execution_status=r.execution_status,
        estimation_timestamp=r.estimation_timestamp,
    )


@router.post(
    "/motor/claims/{claim_id}/ml-process",
    response_model=MotorMLJobStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def enqueue_motor_claim_ml(
    claim_id: UUID,
    background_tasks: BackgroundTasks,
    payload: MotorMLProcessRequest = MotorMLProcessRequest(),
    execute_now: bool = Query(default=False),
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorMLJobStatusResponse:
    orch = MotorClaimMLOrchestrator(db)
    job = await orch.enqueue_or_get_job(
        claim_id=claim_id,
        requested_by_user_id=staff.user_id,
        force_reprocess=payload.force_reprocess,
    )
    if execute_now and job.job_status in ("PENDING", "DATA_VALIDATION"):
        job = await orch.execute_job(job.id)
    elif job.job_status == "PENDING":
        background_tasks.add_task(run_motor_ml_job_in_background, job.id)
    return _job_to_dto(job)


@router.post(
    "/internal/motor-ml-jobs/{job_id}/execute",
    response_model=MotorMLJobStatusResponse,
    dependencies=[Depends(_verify_internal_token)],
    tags=["Internal ML Workers"],
)
async def internal_execute_motor_ml_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> MotorMLJobStatusResponse:
    job = await MotorClaimMLOrchestrator(db).execute_job(job_id)
    return _job_to_dto(job)


@router.get("/motor/claims/{claim_id}/ml-status", response_model=MotorMLJobStatusResponse)
async def get_motor_claim_ml_status(
    claim_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorMLJobStatusResponse:
    job = await db.scalar(
        select(MotorMLProcessingJob)
        .where(MotorMLProcessingJob.claim_id == claim_id)
        .order_by(MotorMLProcessingJob.created_at.desc())
    )
    if job is None:
        raise AppError("ML_JOB_NOT_FOUND", "No ML processing job found for this claim.", status.HTTP_404_NOT_FOUND)
    return _job_to_dto(job)


@router.get("/motor/claims/{claim_id}/prediction", response_model=MotorClaimPredictionResponse)
async def get_motor_claim_prediction(
    claim_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorClaimPredictionResponse:
    row = await db.scalar(
        select(MotorClaimPrediction)
        .where(MotorClaimPrediction.claim_id == claim_id)
        .order_by(MotorClaimPrediction.created_at.desc())
    )
    if row is None:
        raise AppError("ML_PREDICTION_NOT_FOUND", "No claim prediction found.", status.HTTP_404_NOT_FOUND)
    return _pred_to_dto(row)


@router.get("/motor/claims/{claim_id}/fraud-assessment", response_model=MotorFraudAssessmentResponse)
async def get_motor_claim_fraud_assessment(
    claim_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorFraudAssessmentResponse:
    row = await db.scalar(
        select(MotorFraudAssessment)
        .where(MotorFraudAssessment.claim_id == claim_id)
        .order_by(MotorFraudAssessment.created_at.desc())
    )
    if row is None:
        raise AppError("ML_FRAUD_NOT_FOUND", "No fraud risk assessment found.", status.HTTP_404_NOT_FOUND)
    return _fraud_to_dto(row)


@router.get("/motor/claims/{claim_id}/reserve-estimate", response_model=MotorReserveEstimateResponse)
async def get_motor_claim_reserve_estimate(
    claim_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorReserveEstimateResponse:
    row = await db.scalar(
        select(MotorReserveEstimate)
        .where(MotorReserveEstimate.claim_id == claim_id)
        .order_by(MotorReserveEstimate.created_at.desc())
    )
    if row is None:
        raise AppError("ML_RESERVE_NOT_FOUND", "No reserve estimate found.", status.HTTP_404_NOT_FOUND)
    return _reserve_to_dto(row)


@router.get("/motor/claims/{claim_id}/ml-results", response_model=MotorMLCombinedResultsResponse)
async def get_motor_claim_ml_results(
    claim_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorMLCombinedResultsResponse:
    job = await db.scalar(
        select(MotorMLProcessingJob)
        .where(MotorMLProcessingJob.claim_id == claim_id)
        .order_by(MotorMLProcessingJob.created_at.desc())
    )
    pred = await db.scalar(
        select(MotorClaimPrediction)
        .where(MotorClaimPrediction.claim_id == claim_id)
        .order_by(MotorClaimPrediction.created_at.desc())
    )
    fraud = await db.scalar(
        select(MotorFraudAssessment)
        .where(MotorFraudAssessment.claim_id == claim_id)
        .order_by(MotorFraudAssessment.created_at.desc())
    )
    reserve = await db.scalar(
        select(MotorReserveEstimate)
        .where(MotorReserveEstimate.claim_id == claim_id)
        .order_by(MotorReserveEstimate.created_at.desc())
    )
    reviews = (
        await db.scalars(
            select(MotorMLReviewEvent)
            .where(MotorMLReviewEvent.claim_id == claim_id)
            .order_by(MotorMLReviewEvent.created_at.desc())
        )
    ).all()

    return MotorMLCombinedResultsResponse(
        claim_id=claim_id,
        latest_job=_job_to_dto(job) if job else None,
        prediction=_pred_to_dto(pred) if pred else None,
        fraud_assessment=_fraud_to_dto(fraud) if fraud else None,
        reserve_estimate=_reserve_to_dto(reserve) if reserve else None,
        review_history=[
            MotorMLReviewEventResponse(
                id=rv.id,
                claim_id=rv.claim_id,
                ml_result_type=rv.ml_result_type,
                reviewer_user_id=rv.reviewer_user_id,
                review_outcome=rv.review_outcome,
                review_notes=rv.review_notes,
                previous_result_reference=rv.previous_result_reference,
                created_at=rv.created_at,
            )
            for rv in reviews
        ],
    )


@router.post(
    "/staff/motor/claims/{claim_id}/ml-review",
    response_model=MotorMLReviewEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_staff_motor_ml_review(
    claim_id: UUID,
    payload: MotorMLHumanReviewRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("claims.read")),
    db: AsyncSession = Depends(get_db),
) -> MotorMLReviewEventResponse:
    rv = await MotorClaimMLOrchestrator(db).record_human_review(
        claim_id=claim_id,
        reviewer_user_id=staff.user_id,
        reviewer_role=staff.role,
        ml_result_type=payload.ml_result_type,
        review_outcome=payload.review_outcome,
        review_notes=payload.review_notes,
    )
    return MotorMLReviewEventResponse(
        id=rv.id,
        claim_id=rv.claim_id,
        ml_result_type=rv.ml_result_type,
        reviewer_user_id=rv.reviewer_user_id,
        review_outcome=rv.review_outcome,
        review_notes=rv.review_notes,
        previous_result_reference=rv.previous_result_reference,
        created_at=rv.created_at,
    )


@router.get("/admin/ml/operations")
async def get_admin_ml_operations(
    _staff: StaffPrincipal = Depends(require_staff_permissions("admin.ai.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await MotorMLMonitoringService(db).get_operations_overview()


@router.patch("/admin/ml/registry/{registry_id}/status")
async def update_admin_ml_registry_status(
    registry_id: UUID,
    payload: MotorMLRegistryStatusUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("admin.ai.manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = await MotorMLModelRegistryService(db).set_deployment_status(
        registry_id, payload.deployment_status
    )
    db.add(
        StaffAuditLog(
            actor_id=staff.user_id,
            actor_role=staff.role,
            action="admin.ml_registry.status_updated",
            resource_type="motor_ml_model_registry",
            resource_id=str(row.id),
            details_json={
                "model_name": row.model_name,
                "model_version": row.model_version,
                "deployment_status": row.deployment_status,
            },
        )
    )
    await db.commit()
    return {
        "id": str(row.id),
        "model_name": row.model_name,
        "model_version": row.model_version,
        "deployment_status": row.deployment_status,
    }

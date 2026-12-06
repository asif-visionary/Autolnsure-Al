"""ML Operations & Monitoring aggregation service for Admin Portal."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.motor.ml.model_registry import MotorMLModelRegistryService
from app.modules.motor.ml.models import MotorMLProcessingJob


class MotorMLMonitoringService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_operations_overview(self) -> dict[str, Any]:
        models = await MotorMLModelRegistryService(self.db).list_models()

        total_jobs = int(await self.db.scalar(select(func.count()).select_from(MotorMLProcessingJob)) or 0)
        completed_jobs = int(
            await self.db.scalar(
                select(func.count())
                .select_from(MotorMLProcessingJob)
                .where(MotorMLProcessingJob.job_status == "COMPLETED")
            )
            or 0
        )
        partial_jobs = int(
            await self.db.scalar(
                select(func.count())
                .select_from(MotorMLProcessingJob)
                .where(MotorMLProcessingJob.job_status == "PARTIALLY_COMPLETED")
            )
            or 0
        )
        failed_jobs = int(
            await self.db.scalar(
                select(func.count())
                .select_from(MotorMLProcessingJob)
                .where(MotorMLProcessingJob.job_status.in_(("FAILED", "MODEL_UNAVAILABLE")))
            )
            or 0
        )
        data_pending_jobs = int(
            await self.db.scalar(
                select(func.count())
                .select_from(MotorMLProcessingJob)
                .where(MotorMLProcessingJob.job_status == "DATA_PENDING")
            )
            or 0
        )
        avg_duration_ms = await self.db.scalar(
            select(func.avg(MotorMLProcessingJob.duration_ms)).where(
                MotorMLProcessingJob.duration_ms.is_not(None)
            )
        )

        recent_jobs = (
            await self.db.scalars(
                select(MotorMLProcessingJob).order_by(MotorMLProcessingJob.created_at.desc()).limit(25)
            )
        ).all()

        return {
            "models": [
                {
                    "id": str(m.id),
                    "model_name": m.model_name,
                    "model_type": m.model_type,
                    "model_version": m.model_version,
                    "artifact_reference": m.artifact_reference,
                    "artifact_checksum": m.artifact_checksum,
                    "feature_schema_version": m.feature_schema_version,
                    "preprocessing_version": m.preprocessing_version,
                    "evaluation_metrics": m.evaluation_metrics_json,
                    "validation_status": m.validation_status,
                    "deployment_status": m.deployment_status,
                    "created_at": m.created_at.isoformat(),
                }
                for m in models
            ],
            "metrics": {
                "total_jobs": total_jobs,
                "completed_jobs": completed_jobs,
                "partially_completed_jobs": partial_jobs,
                "failed_jobs": failed_jobs,
                "data_pending_jobs": data_pending_jobs,
                "average_duration_ms": round(float(avg_duration_ms), 1) if avg_duration_ms is not None else None,
            },
            "recent_jobs": [
                {
                    "id": str(j.id),
                    "claim_id": str(j.claim_id),
                    "job_status": j.job_status,
                    "claim_prediction_status": j.claim_prediction_status,
                    "fraud_assessment_status": j.fraud_assessment_status,
                    "reserve_estimation_status": j.reserve_estimation_status,
                    "attempt_count": j.attempt_count,
                    "duration_ms": j.duration_ms,
                    "error_code": j.error_code,
                    "safe_error_message": j.safe_error_message,
                    "created_at": j.created_at.isoformat(),
                }
                for j in recent_jobs
            ],
        }

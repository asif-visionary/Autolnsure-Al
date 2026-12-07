"""Server-side pilot feature flag and cohort allowlist enforcement."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.modules.admin.models import FeatureFlag


async def enforce_pilot_feature_gate(
    db: AsyncSession,
    *,
    flag_key: str,
    principal_user_id: UUID,
    principal_role: str,
    allowed_roles: Collection[str] | None = None,
    allowed_cohort_user_ids: Collection[UUID] | None = None,
) -> FeatureFlag:
    """Enforce backend-only feature flag, role eligibility, and cohort allowlist."""
    settings = get_settings()
    flag = (
        await db.execute(select(FeatureFlag).where(FeatureFlag.flag_key == flag_key))
    ).scalar_one_or_none()

    if flag is None or not flag.enabled:
        raise AppError(
            code="PILOT_FEATURE_DISABLED",
            message=f"Feature '{flag_key}' is currently disabled.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if flag.environment not in {"all", settings.app_env}:
        raise AppError(
            code="PILOT_FEATURE_ENV_MISMATCH",
            message=f"Feature '{flag_key}' is not enabled in environment '{settings.app_env}'.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if allowed_roles is not None and principal_role not in allowed_roles:
        raise AppError(
            code="PILOT_ROLE_NOT_ELIGIBLE",
            message="Your role is not eligible for this pilot capability.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if allowed_cohort_user_ids is not None and principal_user_id not in allowed_cohort_user_ids:
        raise AppError(
            code="PILOT_COHORT_ACCESS_DENIED",
            message="Access is restricted to approved pilot cohort participants.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    return flag

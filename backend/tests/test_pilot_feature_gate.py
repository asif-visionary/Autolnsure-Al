"""Tests for server-side pilot feature flag and cohort allowlist enforcement."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.pilot import enforce_pilot_feature_gate
from app.modules.admin.models import FeatureFlag


def _mock_db_with_flag(flag: FeatureFlag | None) -> AsyncMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = flag
    db = AsyncMock()
    db.execute = AsyncMock(return_value=result)
    return db


@pytest.mark.asyncio
async def test_pilot_gate_blocks_missing_or_disabled_flag() -> None:
    get_settings.cache_clear()
    uid = uuid4()
    with pytest.raises(AppError) as exc1:
        await enforce_pilot_feature_gate(
            _mock_db_with_flag(None),
            flag_key="pilot.motor_claims",
            principal_user_id=uid,
            principal_role="customer",
        )
    assert exc1.value.code == "PILOT_FEATURE_DISABLED"

    disabled_flag = FeatureFlag(
        flag_key="pilot.motor_claims",
        name="Pilot Motor Claims",
        enabled=False,
        environment="all",
    )
    with pytest.raises(AppError) as exc2:
        await enforce_pilot_feature_gate(
            _mock_db_with_flag(disabled_flag),
            flag_key="pilot.motor_claims",
            principal_user_id=uid,
            principal_role="customer",
        )
    assert exc2.value.code == "PILOT_FEATURE_DISABLED"


@pytest.mark.asyncio
async def test_pilot_gate_blocks_wrong_env_role_and_non_cohort_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "test")
    uid_invited = uuid4()
    uid_outsider = uuid4()

    wrong_env = FeatureFlag(
        flag_key="pilot.motor_claims",
        name="Pilot Motor Claims",
        enabled=True,
        environment="staging",
    )
    with pytest.raises(AppError) as exc_env:
        await enforce_pilot_feature_gate(
            _mock_db_with_flag(wrong_env),
            flag_key="pilot.motor_claims",
            principal_user_id=uid_invited,
            principal_role="customer",
        )
    assert exc_env.value.code == "PILOT_FEATURE_ENV_MISMATCH"

    active_flag = FeatureFlag(
        flag_key="pilot.motor_claims",
        name="Pilot Motor Claims",
        enabled=True,
        environment="test",
    )
    with pytest.raises(AppError) as exc_role:
        await enforce_pilot_feature_gate(
            _mock_db_with_flag(active_flag),
            flag_key="pilot.motor_claims",
            principal_user_id=uid_invited,
            principal_role="underwriter",
            allowed_roles={"customer"},
        )
    assert exc_role.value.code == "PILOT_ROLE_NOT_ELIGIBLE"

    with pytest.raises(AppError) as exc_cohort:
        await enforce_pilot_feature_gate(
            _mock_db_with_flag(active_flag),
            flag_key="pilot.motor_claims",
            principal_user_id=uid_outsider,
            principal_role="customer",
            allowed_roles={"customer"},
            allowed_cohort_user_ids={uid_invited},
        )
    assert exc_cohort.value.code == "PILOT_COHORT_ACCESS_DENIED"

    allowed = await enforce_pilot_feature_gate(
        _mock_db_with_flag(active_flag),
        flag_key="pilot.motor_claims",
        principal_user_id=uid_invited,
        principal_role="customer",
        allowed_roles={"customer"},
        allowed_cohort_user_ids={uid_invited},
    )
    assert allowed.flag_key == "pilot.motor_claims"
    get_settings.cache_clear()

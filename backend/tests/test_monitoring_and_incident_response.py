"""Synthetic monitoring, alerting, and incident-response tests."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.telemetry import telemetry_registry
from app.main import create_app
from app.modules.admin.super_admin_models import PlatformAlert
from app.modules.admin.super_admin_service import SuperAdminGovernanceService


def test_request_telemetry_trace_headers_and_latency_percentiles() -> None:
    telemetry_registry.reset()
    get_settings.cache_clear()
    client = TestClient(create_app())

    resp = client.get(
        "/api/v1/health/live",
        headers={"X-Request-ID": "req_test_123", "X-Trace-ID": "tr_test_456"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID") == "req_test_123"
    assert resp.headers.get("X-Trace-ID") == "tr_test_456"

    snap = telemetry_registry.snapshot()
    assert snap["total_requests"] >= 1
    assert snap["latency_ms"]["sample_count"] >= 1
    assert snap["latency_ms"]["p95"] >= snap["latency_ms"]["p50"]


def test_synthetic_failures_trigger_alert_rules() -> None:
    telemetry_registry.reset()
    for _ in range(5):
        telemetry_registry.record_http_request(path="/api/v1/claims", status_code=500, duration_ms=120.0)
    for _ in range(15):
        telemetry_registry.record_http_request(path="/api/v1/auth/me", status_code=401, duration_ms=15.0)
    for _ in range(10):
        telemetry_registry.record_http_request(path="/api/v1/admin/staff", status_code=403, duration_ms=10.0)
    for _ in range(3):
        telemetry_registry.record_http_request(path="/api/v1/webhooks/razorpay", status_code=401, duration_ms=12.0)
    telemetry_registry.record_dependency_failure("database")
    telemetry_registry.record_dependency_failure("database")

    keys = {c.idempotency_key for c in telemetry_registry.evaluate_alert_candidates()}
    assert "rule:api_5xx_spike" in keys
    assert "rule:auth_401_anomaly" in keys
    assert "rule:authz_403_anomaly" in keys
    assert "rule:webhook_signature_failures" in keys
    assert "rule:dependency_failure:database" in keys


@pytest.mark.asyncio
async def test_alert_evaluation_deduplicates_existing_open_alerts() -> None:
    telemetry_registry.reset()
    for _ in range(6):
        telemetry_registry.record_http_request(path="/api/v1/claims", status_code=500, duration_ms=90.0)

    existing_alert = PlatformAlert(
        id=uuid4(),
        alert_reference="ALT-EXISTING",
        idempotency_key="rule:api_5xx_spike",
        category="AVAILABILITY",
        severity="HIGH",
        service_name="fastapi_backend",
        message="Old message",
        status="OPEN",
        detected_at=datetime.now(UTC),
    )
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = existing_alert

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    actor = SimpleNamespace(user_id=uuid4(), role="super_admin")
    res = await SuperAdminGovernanceService(db).evaluate_and_create_alerts(actor)  # type: ignore[arg-type]
    assert res["evaluated_rules"] == 1
    assert res["created_count"] == 0
    assert res["deduplicated_count"] == 1
    assert existing_alert.status == "OPEN"
    assert "API 5xx spike detected" in existing_alert.message


def test_client_telemetry_ingestion_and_protected_monitoring_routes() -> None:
    telemetry_registry.reset()
    client = TestClient(create_app())

    ok = client.post(
        "/api/v1/telemetry/client-events",
        json={
            "event_type": "js_error",
            "route": "/claims/new?token=should_be_stripped",
            "error_code": "REACT_ERROR_BOUNDARY",
            "duration_ms": 12.5,
            "message": "Render failed",
        },
    )
    assert ok.status_code == 202
    assert telemetry_registry.snapshot()["frontend_error_count"] == 1

    rejected = client.post(
        "/api/v1/telemetry/client-events",
        json={
            "event_type": "js_error",
            "route": "/",
            "access_token": "should_not_be_allowed",
        },
    )
    assert rejected.status_code == 422

    assert client.get("/api/v1/super-admin/monitoring/metrics").status_code == 401
    assert client.post("/api/v1/super-admin/monitoring/evaluate-alerts").status_code == 401

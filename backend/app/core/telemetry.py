"""In-process telemetry, SLI metrics, latency percentiles, and alert rule evaluation."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock
from typing import Any


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = (len(sorted_values) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_values[lo], 2)
    frac = idx - lo
    return round(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac, 2)


@dataclass
class AlertCandidate:
    idempotency_key: str
    category: str
    severity: str
    service_name: str
    message: str


@dataclass
class TelemetryRegistry:
    """Thread-safe bounded sliding-window telemetry store (no PII or secrets)."""

    _lock: Lock = field(default_factory=Lock)
    _latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=2000))
    _total_requests: int = 0
    _error_5xx_count: int = 0
    _auth_401_count: int = 0
    _authz_403_count: int = 0
    _rate_limit_429_count: int = 0
    _webhook_failure_count: int = 0
    _frontend_error_count: int = 0
    _dependency_failures: dict[str, int] = field(default_factory=dict)
    _started_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def reset(self) -> None:
        with self._lock:
            self._latencies_ms.clear()
            self._total_requests = 0
            self._error_5xx_count = 0
            self._auth_401_count = 0
            self._authz_403_count = 0
            self._rate_limit_429_count = 0
            self._webhook_failure_count = 0
            self._frontend_error_count = 0
            self._dependency_failures.clear()
            self._started_at = datetime.now(UTC)

    def record_http_request(
        self,
        *,
        path: str,
        status_code: int,
        duration_ms: float,
    ) -> None:
        with self._lock:
            self._total_requests += 1
            self._latencies_ms.append(max(0.0, duration_ms))
            if status_code >= 500:
                self._error_5xx_count += 1
            elif status_code == 401:
                self._auth_401_count += 1
                if "/webhooks/" in path:
                    self._webhook_failure_count += 1
            elif status_code == 403:
                self._authz_403_count += 1
            elif status_code == 429:
                self._rate_limit_429_count += 1

    def record_dependency_failure(self, dependency: str) -> None:
        with self._lock:
            self._dependency_failures[dependency] = self._dependency_failures.get(dependency, 0) + 1

    def record_frontend_error(self) -> None:
        with self._lock:
            self._frontend_error_count += 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            lat_sorted = sorted(self._latencies_ms)
            total = self._total_requests
            err_rate = round((self._error_5xx_count / total) * 100.0, 2) if total > 0 else 0.0
            return {
                "started_at": self._started_at.isoformat(),
                "total_requests": total,
                "error_5xx_count": self._error_5xx_count,
                "error_5xx_rate_pct": err_rate,
                "auth_401_count": self._auth_401_count,
                "authz_403_count": self._authz_403_count,
                "rate_limit_429_count": self._rate_limit_429_count,
                "webhook_failure_count": self._webhook_failure_count,
                "frontend_error_count": self._frontend_error_count,
                "latency_ms": {
                    "sample_count": len(lat_sorted),
                    "p50": _percentile(lat_sorted, 50),
                    "p95": _percentile(lat_sorted, 95),
                    "p99": _percentile(lat_sorted, 99),
                },
                "dependency_failures": dict(self._dependency_failures),
            }

    def evaluate_alert_candidates(self) -> list[AlertCandidate]:
        snap = self.snapshot()
        candidates: list[AlertCandidate] = []
        total = int(snap["total_requests"])
        err_5xx = int(snap["error_5xx_count"])
        err_rate = float(snap["error_5xx_rate_pct"])
        if err_5xx >= 5 and err_rate >= 5.0:
            candidates.append(
                AlertCandidate(
                    idempotency_key="rule:api_5xx_spike",
                    category="AVAILABILITY",
                    severity="HIGH",
                    service_name="fastapi_backend",
                    message=f"API 5xx spike detected: {err_5xx}/{total} requests ({err_rate}%).",
                )
            )
        if int(snap["auth_401_count"]) >= 15:
            candidates.append(
                AlertCandidate(
                    idempotency_key="rule:auth_401_anomaly",
                    category="SECURITY",
                    severity="MEDIUM",
                    service_name="supabase_auth",
                    message=f"Elevated authentication failures detected ({snap['auth_401_count']} 401 responses).",
                )
            )
        if int(snap["authz_403_count"]) >= 10:
            candidates.append(
                AlertCandidate(
                    idempotency_key="rule:authz_403_anomaly",
                    category="SECURITY",
                    severity="MEDIUM",
                    service_name="rbac_authorization",
                    message=f"Repeated authorization denials detected ({snap['authz_403_count']} 403 responses).",
                )
            )
        if int(snap["webhook_failure_count"]) >= 3:
            candidates.append(
                AlertCandidate(
                    idempotency_key="rule:webhook_signature_failures",
                    category="INTEGRATION",
                    severity="HIGH",
                    service_name="webhooks",
                    message=f"Webhook signature/auth failures detected ({snap['webhook_failure_count']}).",
                )
            )
        for dep, count in snap["dependency_failures"].items():
            if count >= 2:
                candidates.append(
                    AlertCandidate(
                        idempotency_key=f"rule:dependency_failure:{dep}",
                        category="DEPENDENCY",
                        severity="HIGH",
                        service_name=dep,
                        message=f"Dependency '{dep}' recorded {count} health/connectivity failures.",
                    )
                )
        return candidates


telemetry_registry = TelemetryRegistry()

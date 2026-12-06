"""Schemas for Motor Claim Reserve Estimation adapter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ReserveEstimationAdapterResult:
    execution_status: str  # "COMPLETED" | "FAILED" | "UNAVAILABLE" | "DATA_PENDING"
    estimated_reserve_paise: int | None
    lower_bound_paise: int | None
    upper_bound_paise: int | None
    currency: str
    estimation_method: str
    methodology_version: str
    assumptions: list[str]
    input_reference: dict[str, Any]
    error_message: str | None = None

"""Strict Pydantic schemas for Policy Link Requests."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.policy_links.crypto import normalize_policy_number, normalize_registration_number


class PolicyLinkCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=2, max_length=120)
    policy_number: str = Field(min_length=4, max_length=64)
    vehicle_registration_number: str = Field(min_length=4, max_length=20)
    holder_dob: date | None = None

    @field_validator("policy_number")
    @classmethod
    def validate_policy_number(cls, v: str) -> str:
        norm = normalize_policy_number(v)
        if len(norm) < 4:
            raise ValueError("Policy number is too short.")
        return norm

    @field_validator("vehicle_registration_number")
    @classmethod
    def validate_reg(cls, v: str) -> str:
        norm = normalize_registration_number(v)
        if len(norm) < 4:
            raise ValueError("Vehicle registration number is invalid.")
        return norm


class PolicyLinkVerificationChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verification_code: str = Field(min_length=2, max_length=32)


class PolicyLinkResponse(BaseModel):
    id: UUID
    provider: str
    policy_number_masked: str
    vehicle_registration_normalized: str
    verification_status: str
    attempt_count: int
    requested_at: datetime
    expires_at: datetime | None
    verified_at: datetime | None
    failure_category: str | None
    provider_summary_json: dict[str, Any] | None
    message: str | None = None


class PolicyLinkListResponse(BaseModel):
    items: list[PolicyLinkResponse]
    total_items: int

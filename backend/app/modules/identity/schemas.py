"""Strict Pydantic v2 schemas for Identity, Auth Context, Audit Activity, and Admin Roles."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

import phonenumbers
from pydantic import BaseModel, ConfigDict, Field, field_validator


def normalize_e164_phone(raw_phone: str | None) -> str | None:
    if raw_phone is None:
        return None
    cleaned = raw_phone.strip()
    if not cleaned:
        return None
    try:
        parsed = phonenumbers.parse(cleaned, "IN")
    except phonenumbers.NumberParseException as exc:
        raise ValueError("Invalid phone number format.") from exc
    if not phonenumbers.is_valid_number(parsed):
        raise ValueError("Phone number is not valid.")
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


class SessionSyncRequest(BaseModel):
    """Rejects unknown fields (such as injected role or account_status) via extra='forbid'."""

    model_config = ConfigDict(extra="forbid")

    provider: str | None = Field(default=None, max_length=32)
    display_name: str | None = Field(default=None, max_length=150)
    preferred_language: Literal["en", "ta"] | None = None
    phone_e164: str | None = Field(default=None, max_length=20)
    accepted_terms_version: str | None = Field(default=None, max_length=32)
    accepted_privacy_version: str | None = Field(default=None, max_length=32)

    @field_validator("phone_e164")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        return normalize_e164_phone(v)


class AuthEventCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: Literal[
        "mfa_enrolled",
        "mfa_unenrolled",
        "mfa_challenge_passed",
        "mfa_challenge_failed",
        "password_reset_completed",
        "provider_linked",
        "provider_unlinked",
        "email_verified",
        "phone_verified",
    ]
    provider: str | None = Field(default=None, max_length=32)
    outcome: Literal["success", "failure", "blocked"] = "success"
    safe_metadata: dict[str, str | int | bool] | None = None


class AuthContextResponse(BaseModel):
    user_id: UUID
    email: str | None
    email_verified: bool
    phone_e164: str | None
    phone_verified: bool
    role: str
    account_status: str
    aal: str
    onboarding_step: int
    onboarding_completed: bool
    onboarding_completed_at: datetime | None
    preferred_language: str
    display_name: str | None


class AuthStatusResponse(BaseModel):
    authenticated: bool
    user_id: UUID
    role: str
    email_verified: bool
    phone_verified: bool
    aal: str
    account_status: str
    onboarding_completed: bool


class AuthAuditEventResponse(BaseModel):
    id: UUID
    event_type: str
    provider: str | None
    event_time: datetime
    outcome: str
    safe_metadata: dict[str, Any] | None


class SecurityActivityResponse(BaseModel):
    items: list[AuthAuditEventResponse]
    total_items: int
    note: str = (
        "Application-recorded authentication and security events. "
        "Does not represent a complete list of external Supabase token sessions."
    )


class LogoutAllResponse(BaseModel):
    revoked_at: datetime
    message: str


class AdminRoleAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal[
        "customer",
        "claims_officer",
        "underwriter",
        "document_verifier",
        "fraud_investigator",
        "customer_support",
        "finance_manager",
        "operations_supervisor",
        "admin",
        "super_admin",
    ]
    reason: str = Field(min_length=5, max_length=255)


class AdminRoleAssignResponse(BaseModel):
    user_id: UUID
    role: str
    assigned_by: UUID
    assigned_at: datetime

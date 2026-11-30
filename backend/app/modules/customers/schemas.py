"""Strict Pydantic schemas for Customer Profile, Multi-Step Onboarding, Consents, and Security."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProfileFieldRequirement(BaseModel):
    field: str
    label: str
    completed: bool
    reason: str


class ProfileCompletionSummary(BaseModel):
    percentage: int
    completed_count: int
    total_required_count: int
    is_complete: bool
    missing_fields: list[ProfileFieldRequirement]


class CustomerProfileResponse(BaseModel):
    id: UUID
    email: str | None
    email_verified: bool
    first_name: str | None
    last_name: str | None
    display_name: str | None
    date_of_birth: date | None
    phone_e164: str | None
    phone_verified: bool
    phone_verified_at: datetime | None
    address_line_1: str | None
    address_line_2: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    country_code: str
    preferred_language: str
    has_avatar: bool
    avatar_url: str | None
    avatar_url_expires_at: datetime | None
    avatar_updated_at: datetime | None
    account_status: str
    onboarding_step: int
    onboarding_completed: bool
    onboarding_completed_at: datetime | None
    profile_completion: ProfileCompletionSummary
    created_at: datetime
    updated_at: datetime


class AvatarUploadUrlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=160)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"]
    file_size_bytes: int = Field(ge=1, le=5_242_880)


class AvatarUploadUrlResponse(BaseModel):
    upload_id: UUID
    upload_url: str
    expires_at: datetime
    max_size_bytes: int
    required_headers: dict[str, str]


class AvatarCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload_id: UUID


class CustomerProfileUpdateRequest(BaseModel):
    """Forbids privilege/verification/avatar-path fields (role, account_status, email, phone_verified_at)."""

    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    display_name: str | None = Field(default=None, min_length=1, max_length=150)
    date_of_birth: date | None = None
    address_line_1: str | None = Field(default=None, min_length=3, max_length=255)
    address_line_2: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    postal_code: str | None = Field(default=None, min_length=4, max_length=20)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    preferred_language: Literal["en", "ta"] | None = None
    expected_updated_at: datetime | None = None

    @field_validator(
        "first_name",
        "last_name",
        "display_name",
        "address_line_1",
        "address_line_2",
        "city",
        "state",
        "postal_code",
    )
    @classmethod
    def strip_text(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        return stripped if stripped else None

    @field_validator("country_code")
    @classmethod
    def uppercase_country(cls, v: str | None) -> str | None:
        return v.strip().upper() if v else None

    @field_validator("date_of_birth")
    @classmethod
    def check_adult_dob(cls, v: date | None) -> date | None:
        if v is None:
            return None
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 18 or age > 120:
            raise ValueError("Customer must be at least 18 years old.")
        return v


class OnboardingStatusResponse(BaseModel):
    onboarding_step: int
    onboarding_completed: bool
    onboarding_completed_at: datetime | None
    email_verified: bool
    phone_verified: bool
    missing_required_fields: list[str]
    profile: CustomerProfileResponse


class OnboardingStepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: int = Field(ge=1, le=4)
    # Step 1 fields
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    display_name: str | None = Field(default=None, min_length=1, max_length=150)
    date_of_birth: date | None = None
    preferred_language: Literal["en", "ta"] | None = None
    # Step 3 fields
    address_line_1: str | None = Field(default=None, min_length=3, max_length=255)
    address_line_2: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    postal_code: str | None = Field(default=None, min_length=4, max_length=20)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    # Step 4 choice
    has_existing_policy: bool | None = None

    @field_validator("date_of_birth")
    @classmethod
    def check_adult_dob(cls, v: date | None) -> date | None:
        if v is None:
            return None
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 18 or age > 120:
            raise ValueError("Customer must be at least 18 years old.")
        return v


class ConsentItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent_type: Literal[
        "terms_of_service",
        "privacy_policy",
        "email_marketing",
        "sms_alerts",
        "whatsapp_alerts",
        "ai_assistant_data",
    ]
    consent_version: str = Field(min_length=1, max_length=32)
    granted: bool


class OnboardingCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consents: list[ConsentItemInput] = Field(min_length=1)


class ConsentRecordResponse(BaseModel):
    id: UUID
    consent_type: str
    consent_version: str
    granted: bool
    granted_at: datetime
    revoked_at: datetime | None
    collection_context: str


class SecuritySettingsResponse(BaseModel):
    user_id: UUID
    email: str | None
    email_verified: bool
    phone_e164: str | None
    phone_verified: bool
    aal: str
    mfa_recommended: bool
    role: str
    account_status: str
    onboarding_completed: bool
    sessions_revoked_after: datetime | None
    consents: list[ConsentRecordResponse]

"""Pydantic v2 schemas for the Life Insurance Management Module."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LifeRiderInfo(BaseModel):
    code: str
    name: str
    description: str
    waiting_period_days: int
    limitations: str
    additional_rate_bps: int


class LifeProductResponse(BaseModel):
    id: UUID
    code: str
    name: str
    insurer_name: str
    product_category: str
    orientation: str
    min_sum_assured_paise: int
    max_sum_assured_paise: int
    min_entry_age: int
    max_entry_age: int
    min_policy_term_years: int
    max_policy_term_years: int
    payment_modes: list[str]
    death_benefit_summary: str
    maturity_benefit_summary: str
    return_of_premium_available: bool
    flexible_cover_supported: bool
    riders: list[LifeRiderInfo]
    medical_underwriting_summary: str
    exclusions: list[str]
    grace_period_days: int
    revival_window_years: int
    free_look_days: int
    base_rate_per_lakh_paise: int
    source_reference: str
    last_verified_date: str
    is_reference_only: bool


class AdminLifeProductUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=3, max_length=160)
    insurer_name: str = Field(min_length=2, max_length=120)
    product_category: str = Field(
        pattern="^(term_life|trop|flexible_term|whole_life|ulip|endowment|money_back|child_plan|pension_annuity)$"
    )
    orientation: str = Field(default="protection", pattern="^(protection|savings|market_linked|retirement)$")
    min_sum_assured_paise: int = Field(ge=10_000_000)
    max_sum_assured_paise: int = Field(ge=10_000_000)
    min_entry_age: int = Field(default=18, ge=0, le=80)
    max_entry_age: int = Field(default=65, ge=18, le=99)
    min_policy_term_years: int = Field(default=5, ge=1, le=50)
    max_policy_term_years: int = Field(default=40, ge=5, le=85)
    death_benefit_summary: str = Field(min_length=5, max_length=240)
    maturity_benefit_summary: str = Field(min_length=5, max_length=240)
    return_of_premium_available: bool = False
    flexible_cover_supported: bool = False
    medical_underwriting_summary: str = Field(min_length=5, max_length=240)
    base_rate_per_lakh_paise: int = Field(default=9_500, ge=500, le=200_000)
    source_reference: str = Field(min_length=3, max_length=200)
    last_verified_date: str = Field(min_length=8, max_length=32)


class TermPremiumCalcRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID | None = None
    age: int = Field(ge=18, le=75)
    gender: str = Field(default="unspecified", max_length=24)
    sum_assured_paise: int = Field(ge=50_000_000, le=20_000_000_000)
    policy_term_years: int = Field(ge=5, le=45)
    payment_frequency: str = Field(default="annual", pattern="^(annual|semi_annual|quarterly|monthly)$")
    tobacco_user: bool = False
    selected_riders: list[str] = Field(default_factory=list)


class TermPremiumCalcResponse(BaseModel):
    product_name: str
    sum_assured_paise: int
    policy_term_years: int
    payment_frequency: str
    annual_base_premium_paise: int
    rider_premium_paise: int
    gst_paise: int
    total_annual_premium_paise: int
    monthly_equivalent_paise: int
    total_outlay_over_term_paise: int
    selected_riders: list[str]
    factors: list[str]
    underwriting_note: str
    is_demonstration: bool
    disclaimer: str
    calculated_at: datetime


class LifeCoverCalcRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    annual_income_inr: int = Field(ge=0, le=1_000_000_000)
    monthly_household_expenses_inr: int = Field(ge=0, le=10_000_000)
    support_years: int = Field(default=20, ge=1, le=50)
    inflation_rate_percent: float = Field(default=6.0, ge=0.0, le=15.0)
    investment_return_percent: float = Field(default=8.0, ge=0.0, le=20.0)
    total_liabilities_inr: int = Field(default=0, ge=0, le=1_000_000_000)
    future_goals_inr: int = Field(default=0, ge=0, le=1_000_000_000)
    existing_assets_inr: int = Field(default=0, ge=0, le=1_000_000_000)
    existing_life_cover_inr: int = Field(default=0, ge=0, le=1_000_000_000)


class LifeCoverCalcResponse(BaseModel):
    pv_family_needs_inr: int
    total_liabilities_inr: int
    future_goals_inr: int
    existing_resources_inr: int
    recommended_life_cover_inr: int
    educational_benchmark_range_inr: tuple[int, int]
    assumptions_summary: str
    disclaimer: str


class LifeCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_ids: list[UUID] = Field(min_length=1, max_length=3)


class LifeNomineeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=120)
    relationship: str = Field(min_length=2, max_length=48)
    date_of_birth: str = Field(min_length=8, max_length=16)
    share_percent: int = Field(default=100, ge=1, le=100)
    appointee_name: str | None = Field(default=None, max_length=120)


class LifeApplicationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    applicant_name: str = Field(min_length=2, max_length=120)
    applicant_age: int = Field(ge=18, le=75)
    tobacco_user: bool = False
    occupation: str = Field(min_length=2, max_length=120)
    annual_income_paise: int = Field(gt=0)
    sum_assured_paise: int = Field(ge=50_000_000)
    policy_term_years: int = Field(ge=5, le=45)
    payment_frequency: str = Field(default="annual", pattern="^(annual|semi_annual|quarterly|monthly)$")
    selected_riders: list[str] = Field(default_factory=list)
    medical_disclosures: str | None = Field(default=None, max_length=1000)
    consent_accepted: bool
    nominee: LifeNomineeInput


class LifeNomineeResponse(LifeNomineeInput):
    id: UUID
    policy_id: UUID


class LifePolicyResponse(BaseModel):
    id: UUID
    policy_reference: str
    application_id: UUID
    insurer_name: str
    plan_name: str
    life_assured_name: str
    sum_assured_paise: int
    policy_term_years: int
    annual_premium_paise: int
    gst_paise: int
    total_premium_paise: int
    payment_frequency: str
    policy_status: str
    is_demonstration: bool
    nominees: list[LifeNomineeResponse] = Field(default_factory=list)
    commencement_date: datetime
    next_due_date: datetime | None


class LifeClaimCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: UUID
    life_assured_name: str = Field(min_length=2, max_length=120)
    date_of_death: str = Field(min_length=8, max_length=16)
    cause_of_death: str | None = Field(default=None, max_length=240)
    claimant_name: str = Field(min_length=2, max_length=120)
    claimant_relationship: str = Field(min_length=2, max_length=48)


class LifeClaimDocumentUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_category: str = Field(default="death_certificate", min_length=2, max_length=48)
    original_filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=100)
    file_base64: str = Field(min_length=4)


class LifeClaimDocumentResponse(BaseModel):
    id: UUID
    claim_id: UUID
    document_category: str
    original_filename: str
    sha256_checksum: str
    ocr_status: str
    extracted_fields: dict[str, Any]
    created_at: datetime


class LifeClaimResponse(BaseModel):
    id: UUID
    policy_id: UUID
    claim_reference: str
    life_assured_name: str
    date_of_death: str
    claimant_name: str
    claimant_relationship: str
    claim_status: str
    documents: list[LifeClaimDocumentResponse] = Field(default_factory=list)
    created_at: datetime


class LifeTaxEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    financial_year: str = Field(default="2025-26", max_length=16)
    tax_regime: str = Field(pattern="^(old_regime|new_regime)$")
    annual_life_premium_inr: int = Field(ge=0, le=50_000_000)
    sum_assured_inr: int = Field(gt=0, le=1_000_000_000)
    policy_type: str = Field(default="term_life", pattern="^(term_life|trop|ulip|endowment|whole_life)$")
    issued_on_or_after_apr_2023: bool = True
    other_80c_investments_inr: int = Field(default=0, ge=0, le=2_000_000)


class LifeTaxEstimateResponse(BaseModel):
    financial_year: str
    tax_regime: str
    eligible_80c_life_premium_inr: int
    eligible_80c_total_inr: int
    section_10_10d_maturity_status: str
    section_10_10d_death_benefit_note: str
    conditions: list[str]
    disclaimer: str


class LifeAssistantChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=2, max_length=1000)
    language: str = Field(default="auto", pattern="^(auto|en|ta)$")


class LifeAssistantChatResponse(BaseModel):
    reply: str
    detected_language: str
    source_document: str
    last_verified_date: str
    human_handover_recommended: bool
    disclaimer: str

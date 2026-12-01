"""Pydantic v2 request and response schemas for the Health Insurance Management Module."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class HealthProductResponse(BaseModel):
    id: UUID
    code: str
    name: str
    insurer_name: str
    product_type: str
    min_sum_insured_paise: int
    max_sum_insured_paise: int
    min_entry_age: int
    max_entry_age: int
    policy_duration_months: int
    copayment_percent: int
    room_rent_limit: str
    icu_limit: str
    initial_waiting_days: int
    ped_waiting_months: int
    specific_disease_waiting_months: int
    pre_hospitalisation_days: int
    post_hospitalisation_days: int
    daycare_covered: bool
    ambulance_limit_paise: int
    ayush_covered: bool
    modern_treatment_covered: bool
    ncb_summary: str
    network_hospitals_info: str
    exclusions: list[str]
    renewal_conditions: str
    base_annual_rate_bps: int
    source_reference: str
    last_verified_date: str
    is_reference_only: bool


class AdminHealthProductUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=3, max_length=160)
    insurer_name: str = Field(min_length=2, max_length=120)
    product_type: str = Field(
        pattern="^(individual|family_floater|parents|senior_citizen|arogya_sanjeevani|super_top_up)$"
    )
    min_sum_insured_paise: int = Field(ge=5_000_000)
    max_sum_insured_paise: int = Field(ge=5_000_000)
    min_entry_age: int = Field(default=18, ge=0, le=99)
    max_entry_age: int = Field(default=75, ge=1, le=120)
    copayment_percent: int = Field(default=0, ge=0, le=50)
    room_rent_limit: str = Field(min_length=2, max_length=160)
    icu_limit: str = Field(min_length=2, max_length=160)
    initial_waiting_days: int = Field(default=30, ge=0, le=180)
    ped_waiting_months: int = Field(default=36, ge=0, le=60)
    specific_disease_waiting_months: int = Field(default=24, ge=0, le=60)
    pre_hospitalisation_days: int = Field(default=30, ge=0, le=180)
    post_hospitalisation_days: int = Field(default=60, ge=0, le=365)
    base_annual_rate_bps: int = Field(default=160, ge=10, le=2000)
    source_reference: str = Field(min_length=3, max_length=200)
    last_verified_date: str = Field(min_length=8, max_length=32)


class HealthMemberInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=120)
    relationship: str = Field(pattern="^(self|spouse|child|parent)$")
    age: int = Field(ge=0, le=110)
    date_of_birth: str | None = Field(default=None, max_length=16)
    gender: str | None = Field(default=None, max_length=24)
    medical_disclosures: str | None = Field(default=None, max_length=500)


class HealthQuoteEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_type: str = Field(
        pattern="^(individual|family_floater|parents|senior_citizen|arogya_sanjeevani|super_top_up)$"
    )
    applicant_age: int = Field(ge=18, le=100)
    pincode: str = Field(pattern="^\\d{6}$")
    members_count: int = Field(default=1, ge=1, le=8)
    member_relationships: list[str] = Field(default_factory=lambda: ["self"])
    sum_insured_paise: int = Field(ge=5_000_000, le=5_000_000_000)
    deductible_paise: int = Field(default=0, ge=0, le=500_000_000)
    policy_duration_years: int = Field(default=1, ge=1, le=3)
    has_pre_existing_conditions: bool = False
    budget_paise: int | None = Field(default=None, ge=0)


class HealthRecommendationItem(BaseModel):
    product_id: UUID
    plan_name: str
    insurer_name: str
    product_type: str
    fit_score: int
    base_premium_paise: int
    gst_paise: int
    total_premium_paise: int
    relevance_reason: str
    coverage_highlights: list[str]
    waiting_periods_summary: str
    copayment_percent: int
    major_exclusions: list[str]
    limitations: str
    is_reference_only: bool


class HealthQuoteEstimateResponse(BaseModel):
    quote_id: UUID
    is_indicative: bool
    disclaimer: str
    pricing_factors: list[str]
    recommendations: list[HealthRecommendationItem]


class HealthCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_ids: list[UUID] = Field(min_length=1, max_length=3)


class HealthPolicyApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    pincode: str = Field(pattern="^\\d{6}$")
    sum_insured_paise: int = Field(ge=5_000_000)
    policy_duration_years: int = Field(default=1, ge=1, le=3)
    medical_disclosure_consent: bool
    members: list[HealthMemberInput] = Field(min_length=1, max_length=8)


class HealthPolicyResponse(BaseModel):
    id: UUID
    policy_reference: str
    product_id: UUID
    product_type: str
    insurer_name: str
    plan_name: str
    pincode: str
    sum_insured_paise: int
    base_premium_paise: int
    gst_paise: int
    total_premium_paise: int
    policy_duration_years: int
    policy_status: str
    is_demonstration: bool
    members: list[HealthMemberInput]
    start_date: datetime | None
    expiry_date: datetime | None
    created_at: datetime


class HealthClaimCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: UUID
    insured_member_name: str = Field(min_length=2, max_length=120)
    claim_type: str = Field(pattern="^(cashless|reimbursement|daycare|pre_post_hospitalisation)$")
    hospital_name: str = Field(min_length=2, max_length=160)
    hospital_location: str = Field(min_length=2, max_length=160)
    admission_date: str = Field(min_length=8, max_length=16)
    discharge_date: str | None = Field(default=None, max_length=16)
    treatment_category: str = Field(min_length=2, max_length=80)
    provider_diagnosis: str | None = Field(default=None, max_length=500)
    claimed_amount_paise: int = Field(gt=0, le=5_000_000_000)


class HealthClaimDocumentUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_category: str = Field(default="hospital_bill", min_length=2, max_length=48)
    original_filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=100)
    file_base64: str = Field(min_length=4)


class HealthClaimDocumentResponse(BaseModel):
    id: UUID
    claim_id: UUID
    document_category: str
    original_filename: str
    content_type: str
    file_size: int
    sha256_checksum: str
    ocr_status: str
    extracted_fields: dict[str, Any]
    customer_confirmed: bool
    created_at: datetime


class HealthClaimResponse(BaseModel):
    id: UUID
    policy_id: UUID
    claim_reference: str
    insured_member_name: str
    claim_type: str
    hospital_name: str
    hospital_location: str
    admission_date: str
    discharge_date: str | None
    treatment_category: str
    claimed_amount_paise: int
    claim_status: str
    documents: list[HealthClaimDocumentResponse] = Field(default_factory=list)
    created_at: datetime


class HealthTaxEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    financial_year: str = Field(default="2025-26", max_length=16)
    tax_regime: str = Field(pattern="^(old_regime|new_regime)$")
    self_family_senior: bool = False
    parents_senior: bool = False
    self_family_premium_inr: int = Field(default=0, ge=0, le=1_000_000)
    parents_premium_inr: int = Field(default=0, ge=0, le=1_000_000)
    preventive_checkup_inr: int = Field(default=0, ge=0, le=100_000)
    policy_duration_years: int = Field(default=1, ge=1, le=5)
    section_80c_investments_inr: int = Field(default=0, ge=0, le=2_000_000)


class HealthTaxEstimateResponse(BaseModel):
    financial_year: str
    tax_regime: str
    eligible_80d_self_family_inr: int
    eligible_80d_parents_inr: int
    eligible_80d_total_inr: int
    eligible_80c_inr: int
    annual_proportional_self_premium_inr: int
    annual_proportional_parents_premium_inr: int
    notes: list[str]
    disclaimer: str


class HealthAssistantChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=2, max_length=1000)
    language: str = Field(default="auto", pattern="^(auto|en|ta)$")


class HealthAssistantChatResponse(BaseModel):
    reply: str
    detected_language: str
    source_document: str
    last_verified_date: str
    human_handover_recommended: bool
    disclaimer: str

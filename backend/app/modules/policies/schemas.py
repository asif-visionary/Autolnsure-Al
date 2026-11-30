"""Strict Pydantic schemas for Phase 3 Policies, Coverages, Documents, Workflows, Quotes & Proposals."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PolicyCoverageItemResponse(BaseModel):
    id: UUID
    coverage_code: str
    coverage_name: str
    availability_state: Literal["covered", "not_covered", "unavailable", "unknown", "not_applicable"]
    sum_insured_paise: int | None
    deductible_paise: int | None
    clause_reference: str | None
    description: str | None
    source: str


class PolicyAddonItemResponse(BaseModel):
    id: UUID
    addon_type: str
    description: str
    limit_paise: int | None
    terms_reference: str | None
    source: str
    verification_status: str


class PolicyExclusionItemResponse(BaseModel):
    id: UUID
    exclusion_category: str
    description: str
    source_document_reference: str | None
    verification_status: str


class PolicyDocumentResponse(BaseModel):
    id: UUID
    policy_id: UUID
    document_type: str
    version: int
    original_filename: str
    content_type: str
    file_size: int
    source: str
    is_official_contract: bool
    verification_status: str
    issued_at: datetime | None
    created_at: datetime


class PolicyDocumentDownloadResponse(BaseModel):
    document_id: UUID
    download_url: str
    expires_at: datetime
    original_filename: str
    is_official_contract: bool
    notice: str | None = None


class PolicySummaryResponse(BaseModel):
    id: UUID
    vehicle_id: UUID
    vehicle_display: str
    vehicle_registration_normalized: str
    masked_policy_number: str
    insurer_name: str
    insurer_code: str
    policy_type: str
    product_name: str | None
    status: str
    insurer_raw_status: str | None
    verification_status: str
    information_source: str
    source_type: str
    idv_paise: int
    premium_amount_paise: int
    tax_paise: int
    total_premium_paise: int
    compulsory_deductible_paise: int
    voluntary_deductible_paise: int
    ncb_percentage: int | None
    currency: str
    issue_date: datetime | None
    effective_from: datetime
    effective_to: datetime | None
    verified_at: datetime | None
    renewal_status: str | None
    created_at: datetime


class PolicyListResponse(BaseModel):
    items: list[PolicySummaryResponse]
    total_items: int
    page: int
    page_size: int
    total_pages: int


class PolicyCoverageResponse(BaseModel):
    policy_id: UUID
    verification_status: str
    information_source: str
    coverages: list[PolicyCoverageItemResponse]
    addons: list[PolicyAddonItemResponse]
    exclusions: list[PolicyExclusionItemResponse]
    notes: str | None = None


class PolicyDetailResponse(BaseModel):
    policy: PolicySummaryResponse
    insurer_contact: dict[str, Any] | None
    coverages: list[PolicyCoverageItemResponse]
    addons: list[PolicyAddonItemResponse]
    exclusions: list[PolicyExclusionItemResponse]
    documents: list[PolicyDocumentResponse]


class RenewalRequestResponse(BaseModel):
    id: UUID
    policy_id: UUID
    request_status: str
    provider_reference: str | None
    quote_reference: str | None
    failure_reason: str | None
    requested_at: datetime
    updated_at: datetime
    message: str | None = None


class PolicyChangeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_type: Literal[
        "address_correction",
        "contact_correction",
        "vehicle_detail_correction",
        "nominee_update",
    ]
    proposed_data: dict[str, str] = Field(min_length=1, max_length=10)
    supporting_document_refs: list[str] = Field(default_factory=list, max_length=10)
    notes: str | None = Field(default=None, max_length=500)


class PolicyChangeRequestResponse(BaseModel):
    id: UUID
    policy_id: UUID
    change_type: str
    proposed_data_json: dict[str, Any]
    supporting_document_refs: list[str]
    request_status: str
    provider_reference: str | None
    notes: str | None
    effective_date: datetime | None
    requested_at: datetime
    completion_date: datetime | None
    updated_at: datetime


class PolicyCancellationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cancellation_reason: str = Field(min_length=10, max_length=1000)
    supporting_refs: list[str] = Field(default_factory=list, max_length=10)
    terms_acknowledged: Literal[True]


class PolicyCancellationRequestResponse(BaseModel):
    id: UUID
    policy_id: UUID
    cancellation_reason: str
    request_status: str
    provider_reference: str | None
    terms_acknowledged: bool
    confirmed_cancellation_date: datetime | None
    refund_amount_paise: int | None
    refund_status: str
    requested_at: datetime
    updated_at: datetime


class QuoteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle_id: UUID
    product_type: Literal["comprehensive", "third_party", "standalone_od"] = "comprehensive"


class QuoteResponse(BaseModel):
    id: UUID
    vehicle_id: UUID
    provider_code: str
    insurer_name: str
    product_type: str
    product_name: str
    quote_status: str
    source_type: str
    base_premium_paise: int
    tax_paise: int
    total_premium_paise: int
    currency: str
    idv_paise: int
    compulsory_deductible_paise: int
    voluntary_deductible_paise: int
    coverage_snapshot_json: dict[str, Any]
    addons_snapshot_json: list[dict[str, Any]]
    exclusions_snapshot_json: list[str]
    provider_quote_reference: str | None
    expires_at: datetime
    created_at: datetime


class QuoteListResponse(BaseModel):
    items: list[QuoteResponse]
    provider_available: bool
    provider_status_message: str
    total_items: int


class QuoteCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote_ids: list[UUID] = Field(min_length=2, max_length=4)


class QuoteCompareItem(BaseModel):
    quote: QuoteResponse
    is_expired: bool
    missing_fields: list[str]


class QuoteCompareResponse(BaseModel):
    items: list[QuoteCompareItem]
    compatible_products: bool
    compatibility_warning: str | None
    neutral_note: str


class ProposalCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote_id: UUID
    terms_acknowledged: Literal[True]
    idempotency_key: str | None = Field(default=None, max_length=128)


class ProposalResponse(BaseModel):
    id: UUID
    quote_id: UUID
    provider_code: str
    provider_reference: str | None
    proposal_status: str
    terms_acknowledged: bool
    payment_reference: str | None
    issuance_status: str
    issued_policy_id: UUID | None
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime

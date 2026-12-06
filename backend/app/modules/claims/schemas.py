"""Strict Pydantic schemas for Phase 4 Claims Wizard, Drafts, Evidence, Timeline, Info Requests, Assessments, Decisions & Settlements."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AccidentTypeLiteral = Literal[
    "collision",
    "single_vehicle",
    "multi_vehicle",
    "theft",
    "fire",
    "flood_natural_event",
    "other_covered",
]

EvidenceCategoryLiteral = Literal[
    "accident_photo",
    "damage_photo",
    "accident_video",
    "fir_police_report",
    "repair_estimate",
    "inspection_document",
    "driving_licence",
    "rc_book",
    "policy_document",
    "supporting_evidence",
]


class ClaimCircumstancesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicles_involved: int = Field(default=1, ge=1, le=20)
    third_party_involved: bool = False
    injury_reported: bool = False
    emergency_services_called: bool = False
    police_report_available: bool = False
    fir_number: str | None = Field(default=None, max_length=64)
    witness_summary: str | None = Field(default=None, max_length=500)
    vehicle_drivable: bool = True
    towing_needed: bool = False
    repair_garage_name: str | None = Field(default=None, max_length=150)
    driver_name: str | None = Field(default=None, max_length=120)
    driver_relationship: str | None = Field(default=None, max_length=48)
    driving_licence_available: bool | None = None


class ClaimThirdPartyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    third_party_vehicle_reg: str | None = Field(default=None, max_length=24)
    third_party_insurer: str | None = Field(default=None, max_length=120)
    property_damage_description: str | None = Field(default=None, max_length=500)
    contact_reference: str | None = Field(default=None, max_length=100)


class ClaimDamageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    damage_category: str = Field(min_length=2, max_length=48)
    damage_location: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=3, max_length=1000)
    customer_estimated_repair_paise: int | None = Field(default=None, ge=0, le=500_000_000)


class ClaimDraftCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle_id: UUID
    policy_id: UUID
    claim_type: Literal["accident_damage", "theft", "fire", "natural_calamity", "third_party"] = (
        "accident_damage"
    )
    accident_at: datetime | None = None
    accident_timezone: str = Field(default="Asia/Kolkata", max_length=64)
    accident_type: AccidentTypeLiteral = "collision"
    accident_description: str | None = Field(default=None, max_length=2000)
    accident_location_address: str | None = Field(default=None, max_length=500)
    accident_city: str | None = Field(default=None, max_length=100)
    accident_state: str | None = Field(default=None, max_length=100)
    accident_postal_code: str | None = Field(default=None, max_length=20)
    accident_country: str = Field(default="IN", min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_consent_granted: bool = False
    circumstances: ClaimCircumstancesInput | None = None
    third_party_details: ClaimThirdPartyInput | None = None
    damages: list[ClaimDamageInput] = Field(default_factory=list, max_length=20)
    customer_estimated_amount_paise: int | None = Field(default=None, ge=0, le=500_000_000)
    draft_step: int = Field(default=1, ge=1, le=7)


class ClaimDraftUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle_id: UUID | None = None
    policy_id: UUID | None = None
    claim_type: (
        Literal["accident_damage", "theft", "fire", "natural_calamity", "third_party"] | None
    ) = None
    accident_at: datetime | None = None
    accident_timezone: str | None = Field(default=None, max_length=64)
    accident_type: AccidentTypeLiteral | None = None
    accident_description: str | None = Field(default=None, max_length=2000)
    accident_location_address: str | None = Field(default=None, max_length=500)
    accident_city: str | None = Field(default=None, max_length=100)
    accident_state: str | None = Field(default=None, max_length=100)
    accident_postal_code: str | None = Field(default=None, max_length=20)
    accident_country: str | None = Field(default=None, min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_consent_granted: bool | None = None
    circumstances: ClaimCircumstancesInput | None = None
    third_party_details: ClaimThirdPartyInput | None = None
    damages: list[ClaimDamageInput] | None = Field(default=None, max_length=20)
    customer_estimated_amount_paise: int | None = Field(default=None, ge=0, le=500_000_000)
    draft_step: int | None = Field(default=None, ge=1, le=7)
    expected_version: int | None = Field(default=None, ge=1)


class ClaimSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    declaration_accepted: Literal[True]
    declaration_version: str = Field(default="v1.0", max_length=32)


class MotorClaimDirectSubmitRequest(ClaimDraftCreateRequest):
    """Single-call transactional Motor Claim submission payload."""

    model_config = ConfigDict(extra="forbid")

    accident_at: datetime  # required on direct submit
    declaration_accepted: Literal[True]
    declaration_version: str = Field(default="v1.0", max_length=32)
    supplemental_reason: str | None = Field(default=None, max_length=300)


class ClaimDocumentUploadUrlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_category: EvidenceCategoryLiteral
    filename: str = Field(min_length=1, max_length=200)
    mime_type: Literal["application/pdf", "image/jpeg", "image/png", "image/webp"]
    file_size_bytes: int = Field(ge=1, le=10_485_760)


class ClaimDocumentUploadUrlResponse(BaseModel):
    document_id: UUID
    upload_url: str
    expires_at: datetime
    max_size_bytes: int
    required_headers: dict[str, str]


class ClaimDocumentCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID


class ClaimDocumentResponse(BaseModel):
    id: UUID
    claim_id: UUID
    evidence_category: str
    original_filename: str
    content_type: str
    file_size: int
    submission_version: int
    processing_status: str
    verification_status: str
    retention_locked: bool
    uploaded_at: datetime | None
    created_at: datetime


class ClaimDocumentDownloadResponse(BaseModel):
    document_id: UUID
    download_url: str
    expires_at: datetime
    original_filename: str
    content_type: str


class ClaimDamageResponse(BaseModel):
    id: UUID
    damage_category: str
    damage_location: str
    description: str
    customer_estimated_repair_paise: int | None


class ClaimEventResponse(BaseModel):
    id: UUID
    event_type: str
    previous_status: str | None
    new_status: str | None
    actor_type: str
    description: str
    source: str
    provider_event_reference: str | None
    created_at: datetime


class ClaimInfoResponseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response_text: str = Field(min_length=5, max_length=2000)
    attached_document_ids: list[UUID] = Field(default_factory=list, max_length=10)


class ClaimInfoResponseRecord(BaseModel):
    id: UUID
    response_text: str
    attached_document_ids: list[str]
    submission_version: int
    review_status: str
    submitted_at: datetime


class ClaimInfoRequestResponse(BaseModel):
    id: UUID
    claim_id: UUID
    request_reference: str
    requested_by: str
    request_description: str
    requested_items: list[str]
    due_at: datetime | None
    status: str
    created_at: datetime
    closed_at: datetime | None
    responses: list[ClaimInfoResponseRecord] = Field(default_factory=list)


class ClaimAssessmentResponse(BaseModel):
    id: UUID
    assessment_type: str
    is_preliminary_ai: bool
    assessment_source: str
    assessment_status: str
    assessed_amount_paise: int | None
    currency: str
    summary_text: str | None
    created_at: datetime
    completed_at: datetime | None


class ClaimDecisionResponse(BaseModel):
    id: UUID
    decision_type: str
    decided_by_type: str
    authorized_source: str
    customer_visible_reason: str | None
    conditions_or_deductions: str | None
    approved_amount_paise: int | None
    currency: str
    decision_reference: str | None
    decision_date: datetime


class ClaimSettlementResponse(BaseModel):
    id: UUID
    settlement_reference: str
    gross_amount_paise: int
    deductible_paise: int
    other_deductions_paise: int
    net_payable_paise: int
    currency: str
    settlement_method: str | None
    settlement_status: str
    payment_reference: str | None
    paid_at: datetime | None
    created_at: datetime


class ClaimWithdrawRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)


class ClaimCorrectionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requested_changes: dict[str, str] = Field(min_length=1, max_length=10)
    explanation: str = Field(min_length=10, max_length=1000)


class ClaimCorrectionResponse(BaseModel):
    id: UUID
    claim_id: UUID
    requested_changes_json: dict[str, Any]
    explanation: str
    status: str
    requested_at: datetime


class CustomerClaimSummaryResponse(BaseModel):
    """Strictly omits internal_status, fraud_review_flagged, and internal staff notes."""

    id: UUID
    claim_number: str
    vehicle_id: UUID
    vehicle_display: str
    policy_id: UUID
    masked_policy_number: str
    insurer_name: str
    insurer_claim_reference: str | None
    insurer_registration_status: str
    insurer_registration_notice: str
    claim_type: str
    customer_status: str
    accident_at: datetime
    accident_timezone: str
    accident_type: str
    accident_city: str | None
    accident_state: str | None
    eligibility_evaluation_status: str
    customer_estimated_amount_paise: int | None
    currency: str
    draft_step: int
    version: int
    has_pending_info_request: bool
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CustomerClaimDetailResponse(BaseModel):
    claim: CustomerClaimSummaryResponse
    accident_description: str | None
    accident_location_address: str | None
    accident_postal_code: str | None
    accident_country: str
    latitude: float | None
    longitude: float | None
    location_consent_granted: bool
    circumstances: dict[str, Any] | None
    third_party_details: dict[str, Any] | None
    eligibility_notes: str | None
    declaration_accepted: bool
    declaration_version: str | None
    declaration_accepted_at: datetime | None
    damages: list[ClaimDamageResponse]
    documents: list[ClaimDocumentResponse]
    open_info_requests_count: int


class CustomerClaimListResponse(BaseModel):
    items: list[CustomerClaimSummaryResponse]
    total_items: int
    page: int
    page_size: int
    total_pages: int


class ClaimStatusProjectionResponse(BaseModel):
    claim_id: UUID
    claim_number: str
    customer_status: str
    insurer_registration_status: str
    insurer_claim_reference: str | None
    insurer_registration_notice: str
    updated_at: datetime

"""Strict Pydantic schemas for Vehicle Registration, Updates, Documents, Policies & Verification."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

VehicleCategory = Literal["two_wheeler", "private_car", "commercial_ltv", "commercial_htv"]
FuelType = Literal["petrol", "diesel", "cng", "ev", "hybrid"]
UsageType = Literal["private", "commercial"]
OwnershipDeclaration = Literal["registered_owner", "authorized_driver", "leased_or_company"]
VehicleDocType = Literal[
    "rc_book",
    "purchase_invoice",
    "inspection_report",
    "previous_policy",
    "vehicle_photo",
    "supporting_document",
]


class VehicleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    registration_number: str = Field(min_length=5, max_length=24)
    registration_state: str | None = Field(default=None, max_length=64)
    make: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=80)
    variant: str | None = Field(default=None, max_length=80)
    manufacturing_year: int = Field(ge=1980, le=2027)
    fuel_type: FuelType = "petrol"
    vehicle_category: VehicleCategory = "private_car"
    body_type: str | None = Field(default=None, max_length=48)
    engine_cc: int | None = Field(default=None, ge=40, le=12000)
    transmission: str | None = Field(default=None, max_length=24)
    odometer_km: int | None = Field(default=None, ge=0, le=2_000_000)
    usage_type: UsageType = "private"
    purchase_date: date | None = None
    estimated_value_paise: int | None = Field(default=None, ge=0)
    vin: str | None = Field(default=None, min_length=17, max_length=20)
    chassis_number: str | None = Field(default=None, min_length=5, max_length=32)
    engine_number: str | None = Field(default=None, min_length=5, max_length=32)
    ownership_declaration: OwnershipDeclaration = "registered_owner"
    vehicle_description: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def check_category_requirements(self) -> "VehicleCreateRequest":
        if self.vehicle_category in ("commercial_ltv", "commercial_htv"):
            if not (self.vin or self.chassis_number):
                raise ValueError(
                    "Commercial vehicles require a VIN or chassis number for compliance verification."
                )
        if self.purchase_date and self.purchase_date > date.today():
            raise ValueError("Vehicle purchase date cannot be in the future.")
        return self


class VehicleUpdateRequest(BaseModel):
    """Forbids ownership/verification/lifecycle tampering."""

    model_config = ConfigDict(extra="forbid")

    registration_number: str | None = Field(default=None, min_length=5, max_length=24)
    registration_state: str | None = Field(default=None, max_length=64)
    make: str | None = Field(default=None, min_length=1, max_length=80)
    model: str | None = Field(default=None, min_length=1, max_length=80)
    variant: str | None = Field(default=None, max_length=80)
    manufacturing_year: int | None = Field(default=None, ge=1980, le=2027)
    fuel_type: FuelType | None = None
    body_type: str | None = Field(default=None, max_length=48)
    engine_cc: int | None = Field(default=None, ge=40, le=12000)
    transmission: str | None = Field(default=None, max_length=24)
    odometer_km: int | None = Field(default=None, ge=0, le=2_000_000)
    usage_type: UsageType | None = None
    purchase_date: date | None = None
    estimated_value_paise: int | None = Field(default=None, ge=0)
    vin: str | None = Field(default=None, min_length=17, max_length=20)
    chassis_number: str | None = Field(default=None, min_length=5, max_length=32)
    engine_number: str | None = Field(default=None, min_length=5, max_length=32)
    ownership_declaration: OwnershipDeclaration | None = None
    vehicle_description: str | None = Field(default=None, max_length=500)
    expected_updated_at: datetime | None = None

    @model_validator(mode="after")
    def check_update_bounds(self) -> "VehicleUpdateRequest":
        if self.purchase_date and self.purchase_date > date.today():
            raise ValueError("Vehicle purchase date cannot be in the future.")
        return self


class VehicleDocumentUploadUrlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: VehicleDocType
    filename: str = Field(min_length=1, max_length=200)
    mime_type: Literal["application/pdf", "image/jpeg", "image/png", "image/webp"]
    file_size_bytes: int = Field(ge=1, le=10_485_760)


class VehicleDocumentUploadUrlResponse(BaseModel):
    document_id: UUID
    upload_url: str
    expires_at: datetime
    max_size_bytes: int
    required_headers: dict[str, str]


class VehicleDocumentCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID


class VehicleDocumentResponse(BaseModel):
    id: UUID
    vehicle_id: UUID
    document_type: str
    original_filename: str
    content_type: str
    file_size: int
    processing_status: str
    verification_status: str
    ocr_observed_fields: dict[str, Any] | None
    ocr_confidence: float | None
    retention_locked: bool
    uploaded_at: datetime | None
    verified_at: datetime | None
    created_at: datetime


class VehicleDocumentDownloadResponse(BaseModel):
    document_id: UUID
    download_url: str
    expires_at: datetime
    original_filename: str
    content_type: str


class VehicleVerificationRecordResponse(BaseModel):
    id: UUID
    vehicle_id: UUID
    verification_source: str
    provider_reference: str | None
    verification_status: str
    failure_category: str | None
    message: str | None
    requested_at: datetime
    completed_at: datetime | None


class VehiclePolicyLinkSummary(BaseModel):
    policy_id: UUID
    masked_policy_number: str
    insurer_name: str
    policy_type: str
    status: str
    verification_status: str
    source_type: str
    effective_from: datetime
    effective_to: datetime | None


class VehicleResponse(BaseModel):
    id: UUID
    registration_number: str
    display_registration_number: str
    registration_state: str | None
    make: str
    model: str
    variant: str | None
    manufacturing_year: int
    fuel_type: str
    vehicle_category: str
    body_type: str | None
    engine_cc: int | None
    transmission: str | None
    odometer_km: int | None
    usage_type: str
    purchase_date: date | None
    estimated_value_paise: int | None
    vin_masked: str | None
    has_chassis_ref: bool
    has_engine_ref: bool
    vehicle_description: str | None
    vehicle_status: str
    verification_status: str
    verification_source: str | None
    ownership_declaration: str
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class VehicleDetailResponse(BaseModel):
    vehicle: VehicleResponse
    documents: list[VehicleDocumentResponse]
    policies: list[VehiclePolicyLinkSummary]
    verifications: list[VehicleVerificationRecordResponse]


class VehicleListResponse(BaseModel):
    items: list[VehicleResponse]
    total_items: int
    page: int
    page_size: int
    total_pages: int

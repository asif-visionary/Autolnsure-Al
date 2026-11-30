"""Pydantic v2 request and response schemas for Phase 6 payments."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GatewayCapabilitiesResponse(BaseModel):
    gateway: str
    mode: str
    available: bool
    checkout_key_id: str | None
    upi_intent_supported: bool
    dynamic_qr_supported: bool
    cards_supported: bool
    netbanking_supported: bool
    capture_mode: str


class PremiumObligationResponse(BaseModel):
    id: UUID
    policy_id: UUID | None
    renewal_request_id: UUID | None
    quote_id: UUID | None
    obligation_type: str
    policy_number_masked: str | None
    insurer_name: str | None
    vehicle_registration_masked: str | None
    vehicle_make_model: str | None
    policy_type: str | None
    base_premium_paise: int
    tax_paise: int
    discount_paise: int
    amount_paise: int
    currency: str
    status: str
    eligibility_state: str
    eligibility_reason: str | None
    source_reference: str | None
    due_at: datetime | None
    paid_at: datetime | None
    created_at: datetime


class CreatePaymentOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: UUID | None = None
    premium_obligation_id: UUID | None = None
    renewal_request_id: UUID | None = None


class PaymentOrderResponse(BaseModel):
    id: UUID
    premium_obligation_id: UUID
    gateway: str
    gateway_order_id: str
    receipt_ref: str
    amount_paise: int
    currency: str
    order_status: str
    checkout_key_id: str | None
    merchant_name: str
    upi_intent_supported: bool
    dynamic_qr_supported: bool
    cards_supported: bool
    netbanking_supported: bool
    expires_at: datetime
    created_at: datetime


class VerifyPaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payment_order_id: UUID
    razorpay_order_id: str = Field(min_length=4, max_length=128)
    razorpay_payment_id: str = Field(min_length=4, max_length=128)
    razorpay_signature: str = Field(min_length=16, max_length=256)
    payment_method_category: str | None = Field(default=None, max_length=32)


class PaymentAttemptItemResponse(BaseModel):
    id: UUID
    attempt_number: int
    gateway_payment_id_masked: str | None
    payment_method_category: str
    attempt_status: str
    failure_category: str | None
    created_at: datetime


class PaymentAuditEventResponse(BaseModel):
    id: UUID
    event_type: str
    actor_type: str
    details_json: dict[str, Any]
    created_at: datetime


class PaymentSummaryResponse(BaseModel):
    id: UUID
    premium_obligation_id: UUID
    payment_order_id: UUID
    gateway_payment_id: str
    policy_id: UUID | None
    policy_number_masked: str | None
    purpose: str
    amount_paise: int
    refunded_amount_paise: int
    currency: str
    payment_status: str
    payment_method_category: str
    merchant_settlement_status: str
    receipt_available: bool
    receipt_number: str | None
    captured_at: datetime | None
    created_at: datetime


class PaymentDetailResponse(PaymentSummaryResponse):
    attempts: list[PaymentAttemptItemResponse]
    audit_events: list[PaymentAuditEventResponse]
    refundable_balance_paise: int


class PaymentVerifyResponse(BaseModel):
    payment_order_id: UUID
    order_status: str
    obligation_status: str
    payment: PaymentSummaryResponse | None
    message: str


class PaymentListResponse(BaseModel):
    items: list[PaymentSummaryResponse]
    total: int
    page: int
    page_size: int


class CreateRefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requested_amount_paise: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=500)


class RefundResponse(BaseModel):
    id: UUID
    payment_id: UUID
    gateway_refund_id: str | None
    requested_amount_paise: int
    currency: str
    refund_status: str
    reason: str
    safe_failure_reason: str | None
    requested_at: datetime
    processed_at: datetime | None
    completed_at: datetime | None


class StaffApproveRefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorized_by: str = Field(min_length=2, max_length=128)


class ReceiptResponse(BaseModel):
    id: UUID
    payment_id: UUID
    receipt_number: str
    document_type: str
    amount_paise: int
    currency: str
    policy_number_masked: str | None
    generated_at: datetime
    download_url: str


class RenewalPaymentStatusResponse(BaseModel):
    renewal_request_id: UUID
    policy_id: UUID
    request_status: str
    obligation: PremiumObligationResponse | None
    latest_order: PaymentOrderResponse | None
    latest_payment: PaymentSummaryResponse | None
    insurer_issuance_note: str


class ReconciliationSummaryResponse(BaseModel):
    checked_count: int
    updated_count: int
    still_pending_count: int


class WebhookAckResponse(BaseModel):
    accepted: bool
    event_id: str
    processing_status: str

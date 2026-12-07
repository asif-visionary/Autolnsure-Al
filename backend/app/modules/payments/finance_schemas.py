"""Pydantic schemas for Finance Claim Settlement, Payouts, and Reconciliation."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class CurrencyTotal(BaseModel):
    currency: str
    authorised_amount_paise: int = 0
    pending_approval_paise: int = 0
    initiated_or_processing_paise: int = 0
    paid_amount_paise: int = 0
    outstanding_amount_paise: int = 0


class FinanceOverviewResponse(BaseModel):
    generated_at: datetime
    reporting_period: str = "all_time"
    eligible_queue_count: int
    pending_approval_count: int
    processing_payments_count: int
    settled_count: int
    failed_or_returned_count: int
    unreconciled_items_count: int
    discrepancy_items_count: int
    totals_by_currency: list[CurrencyTotal]


class FinanceQueueItem(BaseModel):
    claim_id: UUID
    claim_reference: str
    insurance_type: str
    customer_id: UUID
    decision_id: UUID | None
    decision_reference: str | None
    authorised_amount_paise: int
    paid_amount_paise: int
    outstanding_amount_paise: int
    currency: str
    eligibility_status: str  # ELIGIBLE | ON_HOLD | ALREADY_SETTLED | NOT_ELIGIBLE
    eligibility_reason: str
    settlement_id: UUID | None = None
    settlement_reference: str | None = None
    settlement_status: str | None = None
    beneficiary_verification_status: str | None = None
    submitted_at: datetime | None = None


class BeneficiaryCreateRequest(BaseModel):
    claim_id: UUID
    insurance_type: str = Field(pattern="^(motor|health|life)$")
    destination_type: str = Field(
        pattern="^(policyholder|repairer|hospital|nominee|legal_heir)$"
    )
    account_holder_name: str = Field(min_length=2, max_length=160)
    account_number: str = Field(min_length=4, max_length=34)
    bank_code_or_ifsc: str = Field(min_length=4, max_length=24)
    supporting_doc_reference: str | None = Field(default=None, max_length=128)


class BeneficiaryVerifyRequest(BaseModel):
    verification_status: str = Field(pattern="^(VERIFIED|REJECTED)$")
    notes: str = Field(min_length=2, max_length=500)


class BeneficiaryItem(BaseModel):
    id: UUID
    beneficiary_reference: str
    claim_id: UUID
    insurance_type: str
    destination_type: str
    account_holder_name: str
    masked_account_number: str
    bank_code_or_ifsc: str
    provider_beneficiary_token: str | None
    supporting_doc_reference: str | None
    verification_status: str
    verification_notes: str | None
    verified_by_id: UUID | None
    verified_at: datetime | None
    created_at: datetime


class BreakdownLineItem(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    amount_paise: int
    basis_reference: str = Field(min_length=1, max_length=120)


class SettlementCreateRequest(BaseModel):
    claim_id: UUID
    insurance_type: str = Field(pattern="^(motor|health|life)$")
    beneficiary_id: UUID
    settlement_type: str = Field(
        pattern="^(reimbursement|repairer_direct|cashless_hospital|nominee_payout|partial_instalment)$"
    )
    gross_amount_paise: int = Field(gt=0)
    deductible_paise: int = Field(default=0, ge=0)
    adjustments_paise: int = Field(default=0)
    currency: str = Field(default="INR", pattern="^[A-Z]{3}$")
    payment_provider: str = Field(
        default="razorpayx_sandbox", pattern="^(razorpayx_sandbox|bank_neft_rtgs)$"
    )
    breakdown: list[BreakdownLineItem] = Field(default_factory=list)
    allow_partial: bool = False


class SettlementUpdateRequest(BaseModel):
    beneficiary_id: UUID | None = None
    gross_amount_paise: int | None = Field(default=None, gt=0)
    deductible_paise: int | None = Field(default=None, ge=0)
    adjustments_paise: int | None = None
    breakdown: list[BreakdownLineItem] | None = None
    reason: str = Field(default="Updated settlement instruction", max_length=500)


class SettlementDecisionRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class PaymentInitiateRequest(BaseModel):
    idempotency_key: str = Field(min_length=6, max_length=128)
    simulate_outcome: str | None = Field(
        default=None, pattern="^(initiated|timeout|failed)$"
    )


class PaymentStatusSyncRequest(BaseModel):
    simulate_outcome: str | None = Field(
        default=None, pattern="^(processing|success|failed|returned|reversed)$"
    )


class FinancePaymentAttemptItem(BaseModel):
    id: UUID
    payment_reference: str
    settlement_id: UUID
    idempotency_key: str
    provider: str
    provider_reference: str | None
    utr_reference: str | None
    requested_amount_paise: int
    currency: str
    attempt_status: str
    failure_code: str | None
    safe_failure_reason: str | None
    correlation_id: str
    initiated_by_id: UUID | None
    initiated_at: datetime
    confirmed_at: datetime | None


class FinanceAuditEventItem(BaseModel):
    id: UUID
    entity_type: str
    entity_id: UUID
    claim_id: UUID | None
    actor_user_id: UUID | None
    actor_role: str
    action: str
    previous_state: str | None
    new_state: str | None
    reason: str
    correlation_id: str
    details: dict[str, Any]
    occurred_at: datetime


class FinanceSettlementItem(BaseModel):
    id: UUID
    settlement_reference: str
    claim_id: UUID
    claim_reference: str
    customer_id: UUID
    insurance_type: str
    decision_id: UUID | None
    decision_reference: str | None
    beneficiary_id: UUID
    settlement_type: str
    authorised_amount_paise: int
    gross_amount_paise: int
    deductible_paise: int
    adjustments_paise: int
    net_payable_paise: int
    paid_amount_paise: int
    outstanding_amount_paise: int
    currency: str
    breakdown: list[dict[str, Any]]
    payment_provider: str
    settlement_status: str
    hold_reason: str | None
    prepared_by_id: UUID
    approved_by_id: UUID | None
    rejected_by_id: UUID | None
    rejection_reason: str | None
    submitted_at: datetime | None
    approved_at: datetime | None
    rejected_at: datetime | None
    settled_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class FinanceSettlementDetailResponse(BaseModel):
    settlement: FinanceSettlementItem
    beneficiary: BeneficiaryItem
    payment_attempts: list[FinancePaymentAttemptItem]
    audit_events: list[FinanceAuditEventItem]


class StatementRecordInput(BaseModel):
    external_reference: str = Field(min_length=2, max_length=128)
    utr_reference: str | None = Field(default=None, max_length=128)
    amount_paise: int = Field(gt=0)
    currency: str = Field(default="INR", pattern="^[A-Z]{3}$")
    status: str = Field(min_length=2, max_length=32)
    transaction_date: str | None = Field(default=None, max_length=32)


class ReconciliationBatchCreateRequest(BaseModel):
    provider: str = Field(default="razorpayx_sandbox", max_length=32)
    source_type: str = Field(pattern="^(provider_report|bank_statement)$")
    source_period: str = Field(min_length=2, max_length=64)
    records: list[StatementRecordInput] = Field(min_length=1)


class ReconciliationItemResponse(BaseModel):
    id: UUID
    batch_id: UUID
    payment_attempt_id: UUID | None
    settlement_id: UUID | None
    external_reference: str
    utr_reference: str | None
    external_amount_paise: int
    external_currency: str
    external_status: str
    external_date: str | None
    match_status: str
    discrepancy_reason: str | None
    resolved_by_id: UUID | None
    resolution_note: str | None
    resolved_at: datetime | None


class ReconciliationBatchItem(BaseModel):
    id: UUID
    batch_reference: str
    provider: str
    source_type: str
    source_period: str
    statement_checksum: str
    total_source_records: int
    total_matched: int
    total_unmatched: int
    total_discrepancies: int
    total_duplicates: int
    reconciliation_status: str
    imported_by_id: UUID
    imported_at: datetime
    completed_at: datetime | None


class ReconciliationBatchDetailResponse(BaseModel):
    batch: ReconciliationBatchItem
    items: list[ReconciliationItemResponse]


class ReconciliationResolveRequest(BaseModel):
    payment_attempt_id: UUID | None = None
    resolution_note: str = Field(min_length=3, max_length=500)
    mark_status: str = Field(default="RECONCILED", pattern="^(RECONCILED|MANUAL_REVIEW_REQUIRED)$")

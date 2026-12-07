"""SQLAlchemy models for Finance Claim Settlement, Payout Attempts, and Reconciliation."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class BeneficiaryPaymentDestination(Base):
    """Verified payee and masked payment destination for outgoing claim settlements."""

    __tablename__ = "beneficiary_payment_destinations"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life')",
            name="ck_beneficiary_dest_ins_type",
        ),
        CheckConstraint(
            "destination_type IN ('policyholder', 'repairer', 'hospital', 'nominee', 'legal_heir')",
            name="ck_beneficiary_dest_type",
        ),
        CheckConstraint(
            "verification_status IN ('PENDING', 'VERIFIED', 'REJECTED', 'REVALIDATION_REQUIRED')",
            name="ck_beneficiary_dest_verif_status",
        ),
        Index("ix_beneficiary_dest_claim", "claim_id", "verification_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    beneficiary_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    claim_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False)
    customer_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    destination_type: Mapped[str] = mapped_column(String(24), nullable=False)
    account_holder_name: Mapped[str] = mapped_column(String(160), nullable=False)
    masked_account_number: Mapped[str] = mapped_column(String(32), nullable=False)
    bank_code_or_ifsc: Mapped[str] = mapped_column(String(24), nullable=False)
    provider_beneficiary_token: Mapped[str | None] = mapped_column(String(128), nullable=True)
    supporting_doc_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(28), nullable=False, default="PENDING")
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FinanceSettlementInstruction(Base):
    """Authorised financial settlement instruction with maker-checker approval and breakdown."""

    __tablename__ = "finance_settlement_instructions"
    __table_args__ = (
        CheckConstraint(
            "insurance_type IN ('motor', 'health', 'life')",
            name="ck_fin_settlement_ins_type",
        ),
        CheckConstraint(
            "settlement_type IN ('reimbursement', 'repairer_direct', 'cashless_hospital', 'nominee_payout', 'partial_instalment')",
            name="ck_fin_settlement_type",
        ),
        CheckConstraint(
            "settlement_status IN ('DRAFT', 'ELIGIBILITY_HOLD', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'PAYMENT_INITIATED', 'PROCESSING', 'PARTIALLY_SETTLED', 'SETTLED', 'FAILED', 'RETURNED', 'REVERSED')",
            name="ck_fin_settlement_status",
        ),
        CheckConstraint("authorised_amount_paise >= 0", name="ck_fin_settlement_auth_nonneg"),
        CheckConstraint("net_payable_paise > 0", name="ck_fin_settlement_net_pos"),
        Index("ix_fin_settlement_claim", "claim_id", "settlement_status"),
        Index("ix_fin_settlement_status_created", "settlement_status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    settlement_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    claim_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    claim_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    insurance_type: Mapped[str] = mapped_column(String(16), nullable=False)
    decision_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    decision_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    beneficiary_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("beneficiary_payment_destinations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    settlement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    authorised_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    gross_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    deductible_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    adjustments_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    net_payable_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paid_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    breakdown_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    payment_provider: Mapped[str] = mapped_column(
        String(32), nullable=False, default="razorpayx_sandbox"
    )
    settlement_status: Mapped[str] = mapped_column(String(28), nullable=False, default="DRAFT")
    hold_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    prepared_by_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    approved_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    rejected_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FinancePaymentAttempt(Base):
    """Idempotent outgoing payment/payout attempt linked to a settlement instruction."""

    __tablename__ = "finance_payment_attempts"
    __table_args__ = (
        CheckConstraint(
            "attempt_status IN ('NOT_INITIATED', 'INITIATED', 'PROCESSING', 'SUCCESS', 'FAILED', 'CANCELLED', 'RETURNED', 'REVERSED', 'REQUIRES_REVIEW')",
            name="ck_fin_pay_attempt_status",
        ),
        CheckConstraint("requested_amount_paise > 0", name="ck_fin_pay_attempt_amt_pos"),
        Index("ix_fin_pay_attempt_settlement", "settlement_id", "initiated_at"),
        Index("ix_fin_pay_attempt_provider_ref", "provider_reference"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    payment_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    settlement_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("finance_settlement_instructions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    utr_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    requested_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    attempt_status: Mapped[str] = mapped_column(String(24), nullable=False, default="INITIATED")
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    safe_failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    initiated_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FinanceWebhookEvent(Base):
    """Idempotent persistence of verified payout provider webhooks."""

    __tablename__ = "finance_webhook_events"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    signature_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="processed")
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReconciliationBatch(Base):
    """Provider or bank statement reconciliation batch."""

    __tablename__ = "finance_reconciliation_batches"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('provider_report', 'bank_statement')",
            name="ck_fin_recon_batch_source",
        ),
        CheckConstraint(
            "reconciliation_status IN ('CREATED', 'RUNNING', 'COMPLETED', 'COMPLETED_WITH_DISCREPANCIES')",
            name="ck_fin_recon_batch_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    batch_reference: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_period: Mapped[str] = mapped_column(String(64), nullable=False)
    statement_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    total_source_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_matched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_unmatched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_discrepancies: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_duplicates: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reconciliation_status: Mapped[str] = mapped_column(String(36), nullable=False, default="CREATED")
    imported_by_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReconciliationItem(Base):
    """Individual external provider/bank record compared against internal payment attempts."""

    __tablename__ = "finance_reconciliation_items"
    __table_args__ = (
        CheckConstraint(
            "match_status IN ('UNMATCHED', 'MATCHED', 'MATCHED_WITH_WARNING', 'AMOUNT_MISMATCH', 'REFERENCE_MISMATCH', 'DUPLICATE_TRANSACTION', 'STATUS_MISMATCH', 'PENDING_EXTERNAL_CONFIRMATION', 'MANUAL_REVIEW_REQUIRED', 'RECONCILED')",
            name="ck_fin_recon_item_status",
        ),
        Index("ix_fin_recon_item_batch_status", "batch_id", "match_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("finance_reconciliation_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    payment_attempt_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("finance_payment_attempts.id", ondelete="SET NULL"),
        nullable=True,
    )
    settlement_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("finance_settlement_instructions.id", ondelete="SET NULL"),
        nullable=True,
    )
    external_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    utr_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    external_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    external_status: Mapped[str] = mapped_column(String(32), nullable=False)
    external_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    match_status: Mapped[str] = mapped_column(String(36), nullable=False, default="UNMATCHED")
    discrepancy_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FinanceAuditEvent(Base):
    """Append-only financial audit trail (never stores raw bank account numbers or secrets)."""

    __tablename__ = "finance_audit_events"
    __table_args__ = (Index("ix_fin_audit_entity", "entity_type", "entity_id", "occurred_at"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    claim_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_state: Mapped[str | None] = mapped_column(String(48), nullable=True)
    new_state: Mapped[str | None] = mapped_column(String(48), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

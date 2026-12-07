"""FastAPI routes for Finance Claim Settlement, Payouts, Webhooks, and Reconciliation."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.modules.payments.finance_schemas import (
    BeneficiaryCreateRequest,
    BeneficiaryItem,
    BeneficiaryVerifyRequest,
    FinanceAuditEventItem,
    FinanceOverviewResponse,
    FinancePaymentAttemptItem,
    FinanceQueueItem,
    FinanceSettlementDetailResponse,
    FinanceSettlementItem,
    PaymentInitiateRequest,
    PaymentStatusSyncRequest,
    ReconciliationBatchCreateRequest,
    ReconciliationBatchDetailResponse,
    ReconciliationBatchItem,
    ReconciliationItemResponse,
    ReconciliationResolveRequest,
    SettlementCreateRequest,
    SettlementDecisionRequest,
    SettlementUpdateRequest,
)
from app.modules.payments.finance_service import FinanceSettlementService
from app.modules.staff.rbac import StaffPrincipal, require_staff_permissions

router = APIRouter(tags=["Finance Settlement & Reconciliation"])


@router.get("/finance/overview", response_model=FinanceOverviewResponse)
async def get_finance_overview(
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.read")),
    db: AsyncSession = Depends(get_db),
) -> FinanceOverviewResponse:
    return await FinanceSettlementService(db).get_overview()


@router.get("/finance/queue", response_model=list[FinanceQueueItem])
async def get_finance_settlement_queue(
    insurance_type: str = Query(default="all", pattern="^(all|motor|health|life)$"),
    eligibility_status: str = Query(default="all"),
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.read")),
    db: AsyncSession = Depends(get_db),
) -> list[FinanceQueueItem]:
    return await FinanceSettlementService(db).get_settlement_queue(
        insurance_type=insurance_type, eligibility_status=eligibility_status
    )


@router.get("/finance/beneficiaries", response_model=list[BeneficiaryItem])
async def list_beneficiaries(
    claim_id: UUID | None = Query(default=None),
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.read")),
    db: AsyncSession = Depends(get_db),
) -> list[BeneficiaryItem]:
    return await FinanceSettlementService(db).list_beneficiaries(claim_id=claim_id)


@router.post(
    "/finance/beneficiaries",
    response_model=BeneficiaryItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_beneficiary(
    payload: BeneficiaryCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.prepare")),
    db: AsyncSession = Depends(get_db),
) -> BeneficiaryItem:
    return await FinanceSettlementService(db).create_beneficiary(staff, payload)


@router.post(
    "/finance/beneficiaries/{beneficiary_id}/verify",
    response_model=BeneficiaryItem,
)
async def verify_beneficiary(
    beneficiary_id: UUID,
    payload: BeneficiaryVerifyRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.prepare")),
    db: AsyncSession = Depends(get_db),
) -> BeneficiaryItem:
    return await FinanceSettlementService(db).verify_beneficiary(staff, beneficiary_id, payload)


@router.get("/finance/settlements", response_model=list[FinanceSettlementItem])
async def list_settlements(
    settlement_status: str | None = Query(default=None),
    insurance_type: str = Query(default="all", pattern="^(all|motor|health|life)$"),
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.read")),
    db: AsyncSession = Depends(get_db),
) -> list[FinanceSettlementItem]:
    return await FinanceSettlementService(db).list_settlements(
        status=settlement_status, insurance_type=insurance_type
    )


@router.post(
    "/finance/settlements",
    response_model=FinanceSettlementItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_settlement(
    payload: SettlementCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.prepare")),
    db: AsyncSession = Depends(get_db),
) -> FinanceSettlementItem:
    return await FinanceSettlementService(db).prepare_settlement(staff, payload)


@router.get("/finance/settlements/{settlement_id}", response_model=FinanceSettlementDetailResponse)
async def get_settlement_detail(
    settlement_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.read")),
    db: AsyncSession = Depends(get_db),
) -> FinanceSettlementDetailResponse:
    return await FinanceSettlementService(db).get_settlement_detail(settlement_id)


@router.patch("/finance/settlements/{settlement_id}", response_model=FinanceSettlementItem)
async def update_settlement(
    settlement_id: UUID,
    payload: SettlementUpdateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.prepare")),
    db: AsyncSession = Depends(get_db),
) -> FinanceSettlementItem:
    return await FinanceSettlementService(db).update_settlement(staff, settlement_id, payload)


@router.post("/finance/settlements/{settlement_id}/submit", response_model=FinanceSettlementItem)
async def submit_settlement(
    settlement_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.prepare")),
    db: AsyncSession = Depends(get_db),
) -> FinanceSettlementItem:
    return await FinanceSettlementService(db).submit_settlement(staff, settlement_id)


@router.post("/finance/settlements/{settlement_id}/approve", response_model=FinanceSettlementItem)
async def approve_settlement(
    settlement_id: UUID,
    payload: SettlementDecisionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.approve")),
    db: AsyncSession = Depends(get_db),
) -> FinanceSettlementItem:
    return await FinanceSettlementService(db).approve_settlement(staff, settlement_id, payload)


@router.post("/finance/settlements/{settlement_id}/reject", response_model=FinanceSettlementItem)
async def reject_settlement(
    settlement_id: UUID,
    payload: SettlementDecisionRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.settlement.approve")),
    db: AsyncSession = Depends(get_db),
) -> FinanceSettlementItem:
    return await FinanceSettlementService(db).reject_settlement(staff, settlement_id, payload)


@router.post(
    "/finance/settlements/{settlement_id}/initiate-payment",
    response_model=FinancePaymentAttemptItem,
)
async def initiate_settlement_payment(
    settlement_id: UUID,
    payload: PaymentInitiateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.payment.initiate")),
    db: AsyncSession = Depends(get_db),
) -> FinancePaymentAttemptItem:
    return await FinanceSettlementService(db).initiate_payment(staff, settlement_id, payload)


@router.get("/finance/payments", response_model=list[FinancePaymentAttemptItem])
async def list_finance_payments(
    attempt_status: str | None = Query(default=None),
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.payment.read")),
    db: AsyncSession = Depends(get_db),
) -> list[FinancePaymentAttemptItem]:
    return await FinanceSettlementService(db).list_payments(status=attempt_status)


@router.get("/finance/payments/{payment_id}", response_model=FinancePaymentAttemptItem)
async def get_finance_payment_detail(
    payment_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.payment.read")),
    db: AsyncSession = Depends(get_db),
) -> FinancePaymentAttemptItem:
    return await FinanceSettlementService(db).get_payment_detail(payment_id)


@router.get("/finance/payments/{payment_id}/history", response_model=list[FinanceAuditEventItem])
async def get_finance_payment_history(
    payment_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.payment.read")),
    db: AsyncSession = Depends(get_db),
) -> list[FinanceAuditEventItem]:
    return await FinanceSettlementService(db).get_payment_history(payment_id)


@router.post(
    "/finance/payments/{payment_id}/sync-status",
    response_model=FinancePaymentAttemptItem,
)
async def sync_finance_payment_status(
    payment_id: UUID,
    payload: PaymentStatusSyncRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.payment.initiate")),
    db: AsyncSession = Depends(get_db),
) -> FinancePaymentAttemptItem:
    return await FinanceSettlementService(db).sync_payment_status(staff, payment_id, payload)


@router.post("/webhooks/payouts")
async def handle_payout_webhook(
    request: Request,
    x_payout_signature: str = Header(default=""),
    provider: str = Query(default="razorpayx_sandbox"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    from app.core.rate_limit import rate_limiter

    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"webhook-payout:{client_ip}", limit=300, window_seconds=60)
    raw_body = await request.body()
    return await FinanceSettlementService(db).process_payout_webhook(
        raw_body=raw_body,
        signature=x_payout_signature,
        provider=provider,
    )


@router.post(
    "/finance/reconciliation/batches",
    response_model=ReconciliationBatchDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_reconciliation_batch(
    payload: ReconciliationBatchCreateRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.reconciliation.import")),
    db: AsyncSession = Depends(get_db),
) -> ReconciliationBatchDetailResponse:
    return await FinanceSettlementService(db).create_reconciliation_batch(staff, payload)


@router.get("/finance/reconciliation/batches", response_model=list[ReconciliationBatchItem])
async def list_reconciliation_batches(
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.reconciliation.read")),
    db: AsyncSession = Depends(get_db),
) -> list[ReconciliationBatchItem]:
    return await FinanceSettlementService(db).list_reconciliation_batches()


@router.get(
    "/finance/reconciliation/batches/{batch_id}",
    response_model=ReconciliationBatchDetailResponse,
)
async def get_reconciliation_batch_detail(
    batch_id: UUID,
    _staff: StaffPrincipal = Depends(require_staff_permissions("finance.reconciliation.read")),
    db: AsyncSession = Depends(get_db),
) -> ReconciliationBatchDetailResponse:
    return await FinanceSettlementService(db).get_reconciliation_batch_detail(batch_id)


@router.post(
    "/finance/reconciliation/batches/{batch_id}/run",
    response_model=ReconciliationBatchDetailResponse,
)
async def run_reconciliation_batch(
    batch_id: UUID,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.reconciliation.execute")),
    db: AsyncSession = Depends(get_db),
) -> ReconciliationBatchDetailResponse:
    return await FinanceSettlementService(db).run_reconciliation_batch(staff, batch_id)


@router.post(
    "/finance/reconciliation/items/{item_id}/resolve",
    response_model=ReconciliationItemResponse,
)
async def resolve_reconciliation_item(
    item_id: UUID,
    payload: ReconciliationResolveRequest,
    staff: StaffPrincipal = Depends(require_staff_permissions("finance.reconciliation.resolve")),
    db: AsyncSession = Depends(get_db),
) -> ReconciliationItemResponse:
    return await FinanceSettlementService(db).resolve_reconciliation_item(staff, item_id, payload)

"""FastAPI routers for Phase 6 Customer Payments, Renewals, Refunds, Receipts, Webhooks & Internal Ops."""

import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
from app.modules.payments.schemas import (
    CreatePaymentOrderRequest,
    CreateRefundRequest,
    GatewayCapabilitiesResponse,
    PaymentAuditEventResponse,
    PaymentDetailResponse,
    PaymentListResponse,
    PaymentOrderResponse,
    PaymentSummaryResponse,
    PaymentVerifyResponse,
    PremiumObligationResponse,
    ReceiptResponse,
    ReconciliationSummaryResponse,
    RefundResponse,
    RenewalPaymentStatusResponse,
    StaffApproveRefundRequest,
    VerifyPaymentRequest,
    WebhookAckResponse,
)
from app.modules.payments.service import PaymentsService

router = APIRouter(tags=["Payments"])


def _verify_internal_token(x_internal_service_token: str | None) -> None:
    expected = get_settings().internal_service_token
    if not x_internal_service_token or not hmac.compare_digest(x_internal_service_token, expected):
        raise AppError(
            code="FORBIDDEN_INTERNAL_ENDPOINT",
            message="Invalid or missing internal service token.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


@router.get("/customer/payments/capabilities", response_model=GatewayCapabilitiesResponse)
async def get_payment_capabilities(
    _principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> GatewayCapabilitiesResponse:
    return PaymentsService(db).get_capabilities()


@router.get("/customer/payments/obligations", response_model=list[PremiumObligationResponse])
async def list_premium_obligations(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[PremiumObligationResponse]:
    return await PaymentsService(db).list_obligations(principal)


@router.post(
    "/customer/payments/create-order",
    response_model=PaymentOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
@router.post(
    "/payments/razorpay/orders",
    response_model=PaymentOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_payment_order(
    payload: CreatePaymentOrderRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PaymentOrderResponse:
    rate_limiter.check_and_consume(f"pay-order:{principal.user_id}", limit=20, window_seconds=600)
    return await PaymentsService(db).create_payment_order(
        principal, payload, idempotency_key=idempotency_key
    )


@router.get("/customer/payments/orders/{order_id}", response_model=PaymentOrderResponse)
async def get_payment_order(
    order_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PaymentOrderResponse:
    return await PaymentsService(db).get_order(principal, order_id)


@router.post("/customer/payments/verify", response_model=PaymentVerifyResponse)
@router.post("/payments/razorpay/verify", response_model=PaymentVerifyResponse)
async def verify_payment(
    payload: VerifyPaymentRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PaymentVerifyResponse:
    rate_limiter.check_and_consume(f"pay-verify:{principal.user_id}", limit=30, window_seconds=600)
    return await PaymentsService(db).verify_payment(principal, payload)


@router.get("/customer/payments", response_model=PaymentListResponse)
async def list_payments(
    status_filter: str | None = Query(default=None, alias="status"),
    policy_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PaymentListResponse:
    return await PaymentsService(db).list_payments(
        principal,
        status_filter=status_filter,
        policy_id=policy_id,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/customer/payments/{payment_id}", response_model=PaymentDetailResponse)
async def get_payment_detail(
    payment_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PaymentDetailResponse:
    return await PaymentsService(db).get_payment_detail(principal, payment_id)


@router.get("/customer/payments/{payment_id}/status", response_model=PaymentSummaryResponse)
async def get_payment_status(
    payment_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PaymentSummaryResponse:
    return await PaymentsService(db).get_payment_status(principal, payment_id)


@router.get("/customer/payments/{payment_id}/events", response_model=list[PaymentAuditEventResponse])
async def list_payment_events(
    payment_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[PaymentAuditEventResponse]:
    return await PaymentsService(db).list_payment_events(principal, payment_id)


@router.get("/customer/payments/{payment_id}/refunds", response_model=list[RefundResponse])
async def list_payment_refunds(
    payment_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[RefundResponse]:
    return await PaymentsService(db).list_refunds_for_payment(principal, payment_id)


@router.post(
    "/customer/payments/{payment_id}/refund-requests",
    response_model=RefundResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_refund_request(
    payment_id: UUID,
    payload: CreateRefundRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RefundResponse:
    rate_limiter.check_and_consume(f"pay-refund:{principal.user_id}", limit=10, window_seconds=600)
    return await PaymentsService(db).create_refund_request(
        principal, payment_id, payload, idempotency_key=idempotency_key
    )


@router.get("/customer/refund-requests/{refund_request_id}", response_model=RefundResponse)
async def get_refund_request(
    refund_request_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RefundResponse:
    return await PaymentsService(db).get_refund_request(principal, refund_request_id)


@router.get("/customer/payments/{payment_id}/receipt", response_model=ReceiptResponse)
async def get_payment_receipt(
    payment_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ReceiptResponse:
    return await PaymentsService(db).get_receipt(principal, payment_id)


@router.get("/customer/payments/{payment_id}/receipt/download")
async def download_payment_receipt(
    payment_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    filename, pdf_bytes = await PaymentsService(db).download_receipt_pdf(principal, payment_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store, private",
        },
    )


@router.post(
    "/customer/renewal-requests/{renewal_id}/payment-orders",
    response_model=PaymentOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_renewal_payment_order(
    renewal_id: UUID,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> PaymentOrderResponse:
    rate_limiter.check_and_consume(f"pay-order:{principal.user_id}", limit=20, window_seconds=600)
    return await PaymentsService(db).create_payment_order(
        principal,
        CreatePaymentOrderRequest(renewal_request_id=renewal_id),
        idempotency_key=idempotency_key,
    )


@router.get(
    "/customer/renewal-requests/{renewal_id}/payment-status",
    response_model=RenewalPaymentStatusResponse,
)
async def get_renewal_payment_status(
    renewal_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> RenewalPaymentStatusResponse:
    return await PaymentsService(db).get_renewal_payment_status(principal, renewal_id)


@router.post("/webhooks/razorpay", response_model=WebhookAckResponse)
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default="", alias="X-Razorpay-Signature"),
    x_razorpay_event_id: str | None = Header(default=None, alias="X-Razorpay-Event-Id"),
    db: AsyncSession = Depends(get_db),
) -> WebhookAckResponse:
    # P6-AUD-13: IP-level rate limit to prevent HMAC-exhaustion DoS from unauthenticated callers.
    client_ip = (request.client.host if request.client else "unknown")
    rate_limiter.check_and_consume(f"webhook-rz:{client_ip}", limit=300, window_seconds=60)
    raw_body = await request.body()
    return await PaymentsService(db).process_razorpay_webhook(
        raw_body=raw_body,
        signature=x_razorpay_signature,
        event_id_header=x_razorpay_event_id,
    )


@router.post("/internal/payments/reconcile", response_model=ReconciliationSummaryResponse)
async def reconcile_unresolved_payments(
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> ReconciliationSummaryResponse:
    _verify_internal_token(x_internal_service_token)
    return await PaymentsService(db).reconcile_unresolved_orders()


@router.post("/internal/refunds/{refund_id}/approve", response_model=RefundResponse)
async def approve_and_execute_refund(
    refund_id: UUID,
    payload: StaffApproveRefundRequest,
    x_internal_service_token: str | None = Header(default=None, alias="X-Internal-Service-Token"),
    db: AsyncSession = Depends(get_db),
) -> RefundResponse:
    _verify_internal_token(x_internal_service_token)
    return await PaymentsService(db).approve_and_execute_refund(
        refund_id, authorized_by=payload.authorized_by
    )

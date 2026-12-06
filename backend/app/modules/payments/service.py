"""Business logic for Phase 6 payments, verification, webhooks, reconciliation, refunds, receipts & renewals."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import Policy, Vehicle
from app.modules.insurance.state_machines import (
    RENEWAL_TRANSITIONS,
    assert_valid_transition,
    mask_identifier,
)
from app.modules.payments.models import (
    Payment,
    PaymentAttempt,
    PaymentOrder,
    PaymentReceipt,
    PaymentWebhookEvent,
    PremiumObligation,
    Refund,
)
from app.modules.payments.provider import (
    GatewayPaymentResult,
    PaymentGatewayProvider,
    build_payment_provider,
)
from app.modules.payments.receipts import build_payment_receipt_pdf
from app.modules.payments.repository import PaymentsRepository
from app.modules.payments.schemas import (
    CreatePaymentOrderRequest,
    CreateRefundRequest,
    GatewayCapabilitiesResponse,
    PaymentAttemptItemResponse,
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
    VerifyPaymentRequest,
    WebhookAckResponse,
)
from app.modules.payments.state_machine import (
    ACTIVE_ORDER_STATES,
    OBLIGATION_TRANSITIONS,
    ORDER_TRANSITIONS,
    PAYMENT_TRANSITIONS,
    REFUND_TRANSITIONS,
    assert_transition,
    can_transition,
    paise_to_inr_str,
)
from app.modules.vehicles.document_storage import (
    DocumentStorageBackend,
    LocalDevDocumentStorage,
    get_document_storage,
)

logger = get_logger(__name__)

_ELIGIBLE_POLICY_VERIFICATION = frozenset({"verified", "partner_verified", "manually_reviewed", "ocr_matched"})


def _as_utc(dt: datetime) -> datetime:
    """Normalize naive timestamps (e.g. SQLite) to UTC-aware datetimes."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class PaymentsService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings | None = None,
        provider: PaymentGatewayProvider | None = None,
        storage: DocumentStorageBackend | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = PaymentsRepository(db)
        self.provider = provider or build_payment_provider(self.settings)
        self.storage = storage or get_document_storage(self.settings)

    def get_capabilities(self) -> GatewayCapabilitiesResponse:
        cap = self.provider.get_capabilities()
        return GatewayCapabilitiesResponse(
            gateway=cap.gateway,
            mode=cap.mode,
            available=cap.available,
            checkout_key_id=cap.checkout_key_id,
            upi_intent_supported=cap.upi_intent_supported,
            dynamic_qr_supported=cap.dynamic_qr_supported,
            cards_supported=cap.cards_supported,
            netbanking_supported=cap.netbanking_supported,
            capture_mode=cap.capture_mode,
        )

    @staticmethod
    def _derive_policy_amount_paise(policy: Policy) -> tuple[int, int, int]:
        base = int(policy.premium_amount_paise or 0)
        tax = int(policy.tax_paise or 0)
        total = int(policy.total_premium_paise or 0)
        if total > 0:
            return base, tax, total
        if base > 0:
            return base, tax, base + tax
        return 0, 0, 0

    def _evaluate_policy_eligibility(
        self, policy: Policy, existing_obligation: PremiumObligation | None
    ) -> tuple[str, str | None]:
        cap = self.provider.get_capabilities()
        if existing_obligation and existing_obligation.status == "paid":
            return "payment_already_completed", "This premium obligation has already been paid."
        if existing_obligation and existing_obligation.status == "payment_pending":
            return "payment_pending", "A payment for this obligation is awaiting confirmation."
        if policy.status in ("cancelled", "cancellation_pending", "suspended"):
            return "policy_not_eligible", f"Policy is {policy.status.replace('_', ' ')} and not eligible for payment."
        if policy.status in ("expired", "lapsed"):
            return "policy_expired", "Policy has expired. Request a renewal quote before paying."
        if policy.effective_to and _as_utc(policy.effective_to) < datetime.now(UTC):
            return "policy_expired", "Policy term has ended. Request a renewal quote before paying."
        if policy.source_type == "demonstration_sandbox":
            if cap.mode != "razorpay_test":
                return "policy_not_eligible", "Demonstration sandbox policies cannot be paid with live orders."
        elif policy.verification_status not in _ELIGIBLE_POLICY_VERIFICATION:
            return "policy_not_eligible", "Policy must be verified before premium payment is enabled."
        _, _, total = self._derive_policy_amount_paise(policy)
        if total <= 0:
            return "amount_unavailable", "Verified premium amount is not yet available from the insurer."
        if not cap.available:
            return "gateway_unavailable", "Payment gateway is currently unavailable."
        return "payment_available", None

    async def list_obligations(self, principal: CurrentPrincipal) -> list[PremiumObligationResponse]:
        policies_vehicles = await self.repo.list_customer_policies_with_vehicles(principal.user_id)
        existing_obs = await self.repo.list_obligations_for_customer(principal.user_id)
        obs_by_policy: dict[UUID, PremiumObligation] = {}
        results: list[PremiumObligationResponse] = []
        seen_obs_ids: set[UUID] = set()

        for ob in existing_obs:
            if ob.policy_id and ob.policy_id not in obs_by_policy:
                obs_by_policy[ob.policy_id] = ob

        policy_map: dict[UUID, tuple[Policy, Vehicle]] = {p.id: (p, v) for p, v in policies_vehicles}

        for ob in existing_obs:
            seen_obs_ids.add(ob.id)
            pv = policy_map.get(ob.policy_id) if ob.policy_id else None
            p = pv[0] if pv else None
            v = pv[1] if pv else None
            if ob.status == "paid":
                elig_state, elig_reason = "payment_already_completed", "Payment completed."
            elif ob.status == "payment_pending":
                elig_state, elig_reason = "payment_pending", "Payment confirmation in progress."
            elif ob.quote_id:
                q = await self.repo.get_quote_for_customer(principal.user_id, ob.quote_id)
                if q and _as_utc(q.expires_at) < datetime.now(UTC):
                    elig_state, elig_reason = "quote_expired", "Renewal quote has expired. Refresh quote before paying."
                elif not self.provider.get_capabilities().available:
                    elig_state, elig_reason = "gateway_unavailable", "Payment gateway is currently unavailable."
                else:
                    elig_state, elig_reason = "payment_available", None
            elif p is not None:
                elig_state, elig_reason = self._evaluate_policy_eligibility(p, ob)
            else:
                elig_state, elig_reason = (
                    ("payment_available", None)
                    if self.provider.get_capabilities().available
                    else ("gateway_unavailable", "Payment gateway is currently unavailable.")
                )
            results.append(self._to_obligation_response(ob, p, v, elig_state, elig_reason))

        # Ensure verified policies with outstanding premium appear even if no obligation row yet
        for policy, vehicle in policies_vehicles:
            if policy.id in obs_by_policy:
                continue
            base, tax, total = self._derive_policy_amount_paise(policy)
            elig_state, elig_reason = self._evaluate_policy_eligibility(policy, None)
            if total <= 0:
                continue
            ob = PremiumObligation(
                customer_id=principal.user_id,
                policy_id=policy.id,
                obligation_type="policy_premium",
                base_premium_paise=base,
                tax_paise=tax,
                discount_paise=0,
                amount_paise=total,
                currency=policy.currency or "INR",
                status="unpaid",
                source_reference=policy.provider_reference or policy.policy_number_masked,
                due_at=policy.effective_to,
            )
            self.db.add(ob)
            await self.db.flush()
            results.append(self._to_obligation_response(ob, policy, vehicle, elig_state, elig_reason))

        await self.db.commit()
        return results

    async def _resolve_or_create_obligation(
        self,
        principal: CurrentPrincipal,
        payload: CreatePaymentOrderRequest,
    ) -> tuple[PremiumObligation, Policy | None]:
        if payload.premium_obligation_id is not None:
            ob = await self.repo.get_obligation_for_customer(principal.user_id, payload.premium_obligation_id)
            if ob is None:
                raise AppError("OBLIGATION_NOT_FOUND", "Premium obligation not found.", status.HTTP_404_NOT_FOUND)
            policy = None
            if ob.policy_id:
                pv = await self.repo.get_policy_for_customer(principal.user_id, ob.policy_id)
                policy = pv[0] if pv else None
            return ob, policy

        if payload.renewal_request_id is not None:
            return await self._resolve_renewal_obligation(principal, payload.renewal_request_id)

        if payload.policy_id is not None:
            pv = await self.repo.get_policy_for_customer(principal.user_id, payload.policy_id)
            if pv is None:
                raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
            policy, _ = pv
            existing = await self.repo.get_active_obligation_for_policy(
                principal.user_id, policy.id, "policy_premium"
            )
            if existing is not None:
                return existing, policy
            elig_state, elig_reason = self._evaluate_policy_eligibility(policy, None)
            if elig_state == "gateway_unavailable":
                raise AppError(
                    "PAYMENT_GATEWAY_UNAVAILABLE",
                    elig_reason or "Payment gateway is currently unavailable.",
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            if elig_state != "payment_available":
                raise AppError(
                    "POLICY_PAYMENT_NOT_ELIGIBLE",
                    elig_reason or "Policy is not eligible for payment.",
                    status.HTTP_409_CONFLICT if elig_state != "amount_unavailable" else status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            base, tax, total = self._derive_policy_amount_paise(policy)
            ob = PremiumObligation(
                customer_id=principal.user_id,
                policy_id=policy.id,
                obligation_type="policy_premium",
                base_premium_paise=base,
                tax_paise=tax,
                discount_paise=0,
                amount_paise=total,
                currency=policy.currency or "INR",
                status="unpaid",
                source_reference=policy.provider_reference or policy.policy_number_masked,
                due_at=policy.effective_to,
            )
            self.db.add(ob)
            await self.db.flush()
            return ob, policy

        raise AppError(
            "PAYMENT_TARGET_REQUIRED",
            "Specify premium_obligation_id, policy_id, or renewal_request_id.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    async def _resolve_renewal_obligation(
        self, principal: CurrentPrincipal, renewal_id: UUID
    ) -> tuple[PremiumObligation, Policy]:
        renewal = await self.repo.get_renewal_for_customer(principal.user_id, renewal_id)
        if renewal is None:
            raise AppError("RENEWAL_NOT_FOUND", "Renewal request not found.", status.HTTP_404_NOT_FOUND)
        pv = await self.repo.get_policy_for_customer(principal.user_id, renewal.policy_id)
        if pv is None:
            raise AppError("POLICY_NOT_FOUND", "Policy not found.", status.HTTP_404_NOT_FOUND)
        policy, _ = pv

        existing = await self.repo.get_obligation_for_renewal(principal.user_id, renewal.id)
        if existing is not None:
            if existing.quote_id:
                quote = await self.repo.get_quote_for_customer(principal.user_id, existing.quote_id)
                if quote and _as_utc(quote.expires_at) < datetime.now(UTC):
                    raise AppError("QUOTE_EXPIRED", "Renewal quote has expired.", status.HTTP_409_CONFLICT)
            return existing, policy

        if renewal.request_status not in ("quote_available", "customer_review", "payment_pending", "eligible"):
            raise AppError(
                "RENEWAL_NOT_READY_FOR_PAYMENT",
                f"Renewal is currently '{renewal.request_status}' and cannot initiate payment.",
                status.HTTP_409_CONFLICT,
            )

        quote = await self.repo.get_latest_quote_for_vehicle(
            principal.user_id, policy.vehicle_id, renewal.quote_reference
        )
        if quote is not None:
            if _as_utc(quote.expires_at) < datetime.now(UTC):
                raise AppError("QUOTE_EXPIRED", "Renewal quote has expired.", status.HTTP_409_CONFLICT)
            if quote.total_premium_paise <= 0:
                raise AppError("PREMIUM_AMOUNT_UNAVAILABLE", "Quote amount is unavailable.", status.HTTP_422_UNPROCESSABLE_ENTITY)
            base, tax, total = quote.base_premium_paise, quote.tax_paise, quote.total_premium_paise
            quote_id = quote.id
            src_ref = quote.provider_quote_reference or renewal.quote_reference
        else:
            if policy.verification_status not in _ELIGIBLE_POLICY_VERIFICATION:
                raise AppError(
                    "PREMIUM_AMOUNT_UNAVAILABLE",
                    "Authorized renewal quote is required before payment.",
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            base, tax, total = self._derive_policy_amount_paise(policy)
            if total <= 0:
                raise AppError("PREMIUM_AMOUNT_UNAVAILABLE", "Verified premium amount is unavailable.", status.HTTP_422_UNPROCESSABLE_ENTITY)
            quote_id = None
            src_ref = renewal.provider_reference or policy.policy_number_masked

        ob = PremiumObligation(
            customer_id=principal.user_id,
            policy_id=policy.id,
            renewal_request_id=renewal.id,
            quote_id=quote_id,
            obligation_type="renewal_premium",
            base_premium_paise=base,
            tax_paise=tax,
            discount_paise=0,
            amount_paise=total,
            currency=policy.currency or "INR",
            status="unpaid",
            source_reference=src_ref,
        )
        self.db.add(ob)
        await self.db.flush()
        return ob, policy

    async def create_payment_order(
        self,
        principal: CurrentPrincipal,
        payload: CreatePaymentOrderRequest,
        *,
        idempotency_key: str,
    ) -> PaymentOrderResponse:
        if not idempotency_key.strip():
            raise AppError("IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key header is required.", status.HTTP_400_BAD_REQUEST)

        existing_idem = await self.repo.get_order_by_idempotency(principal.user_id, idempotency_key.strip())
        if existing_idem is not None:
            return self._to_order_response(existing_idem)

        ob, policy = await self._resolve_or_create_obligation(principal, payload)

        if ob.status == "paid":
            raise AppError("OBLIGATION_ALREADY_PAID", "This premium obligation has already been paid.", status.HTTP_409_CONFLICT)
        if ob.status in ("cancelled", "waived"):
            raise AppError("OBLIGATION_NOT_PAYABLE", "This premium obligation is no longer payable.", status.HTTP_409_CONFLICT)

        if ob.quote_id:
            quote = await self.repo.get_quote_for_customer(principal.user_id, ob.quote_id)
            if quote and _as_utc(quote.expires_at) < datetime.now(UTC):
                raise AppError("QUOTE_EXPIRED", "Quote has expired. Please refresh your quote.", status.HTTP_409_CONFLICT)
        elif policy is not None and ob.obligation_type == "policy_premium":
            elig_state, elig_reason = self._evaluate_policy_eligibility(policy, ob)
            if elig_state == "gateway_unavailable":
                raise AppError(
                    "PAYMENT_GATEWAY_UNAVAILABLE",
                    elig_reason or "Payment gateway is currently unavailable.",
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            if elig_state not in ("payment_available", "payment_pending"):
                raise AppError(
                    "POLICY_PAYMENT_NOT_ELIGIBLE",
                    elig_reason or "Policy is not eligible for payment.",
                    status.HTTP_409_CONFLICT,
                )

        # Reuse active non-expired order for the same obligation to prevent duplicate charges
        now = datetime.now(UTC)
        latest_order = await self.repo.get_latest_order_for_obligation(principal.user_id, ob.id)
        if latest_order is not None:
            exp = latest_order.expires_at.replace(tzinfo=UTC) if latest_order.expires_at.tzinfo is None else latest_order.expires_at
            if latest_order.order_status in ACTIVE_ORDER_STATES and exp > now:
                return self._to_order_response(latest_order)

        receipt_ref = f"rcpt_{uuid4().hex[:16]}"
        gw_order = await self.provider.create_order(
            amount_paise=ob.amount_paise,
            currency=ob.currency,
            receipt=receipt_ref,
            notes={
                "obligation_id": str(ob.id),
                "obligation_type": ob.obligation_type,
            },
        )
        if gw_order.amount_paise != ob.amount_paise or gw_order.currency != ob.currency:
            raise AppError(
                "GATEWAY_ORDER_MISMATCH",
                "Gateway order amount/currency did not match server obligation.",
                status.HTTP_502_BAD_GATEWAY,
            )

        order = PaymentOrder(
            customer_id=principal.user_id,
            premium_obligation_id=ob.id,
            gateway="razorpay",
            gateway_order_id=gw_order.gateway_order_id,
            receipt_ref=receipt_ref,
            amount_paise=ob.amount_paise,
            currency=ob.currency,
            order_status="order_created",
            idempotency_reference=idempotency_key.strip(),
            expires_at=now + timedelta(seconds=self.settings.razorpay_order_ttl_seconds),
        )
        self.db.add(order)
        if ob.status in ("unpaid", "failed", "overdue"):
            assert_transition(OBLIGATION_TRANSITIONS, ob.status, "payment_pending", "obligation")
            ob.status = "payment_pending"

        if ob.renewal_request_id:
            renewal = await self.repo.get_renewal_for_customer(principal.user_id, ob.renewal_request_id)
            if renewal and renewal.request_status in ("eligible", "quote_available", "customer_review"):
                assert_valid_transition(
                    renewal.request_status,
                    "payment_pending",
                    RENEWAL_TRANSITIONS,
                )
                renewal.request_status = "payment_pending"

        await self.db.flush()
        self.repo.add_audit_event(
            customer_id=principal.user_id,
            event_type="payment_order_created",
            actor_type="customer",
            actor_id=str(principal.user_id),
            payment_order_id=order.id,
            details={"gateway_order_id": order.gateway_order_id, "amount_paise": order.amount_paise},
        )
        await self.repo.add_notification_safe(
            customer_id=principal.user_id,
            notification_type="payment_order_created",
            title="Payment order created",
            body=f"Payment order for {order.currency} {paise_to_inr_str(order.amount_paise)} is ready for checkout.",
            dedup_key=f"pay_order_{order.id}",
            related_resource_id=order.id,
        )
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            existing_after = await self.repo.get_order_by_idempotency(principal.user_id, idempotency_key.strip())
            if existing_after is not None:
                return self._to_order_response(existing_after)
            raise AppError("PAYMENT_ORDER_CONFLICT", "Concurrent payment order conflict.", status.HTTP_409_CONFLICT) from exc

        return self._to_order_response(order)

    async def get_order(self, principal: CurrentPrincipal, order_id: UUID) -> PaymentOrderResponse:
        order = await self.repo.get_order_for_customer(principal.user_id, order_id)
        if order is None:
            raise AppError("PAYMENT_ORDER_NOT_FOUND", "Payment order not found.", status.HTTP_404_NOT_FOUND)
        return self._to_order_response(order)

    async def verify_payment(
        self,
        principal: CurrentPrincipal,
        payload: VerifyPaymentRequest,
    ) -> PaymentVerifyResponse:
        order = await self.repo.get_order_for_customer(principal.user_id, payload.payment_order_id)
        if order is None:
            raise AppError("PAYMENT_ORDER_NOT_FOUND", "Payment order not found.", status.HTTP_404_NOT_FOUND)
        if order.gateway_order_id != payload.razorpay_order_id:
            raise AppError(
                "PAYMENT_ORDER_MISMATCH",
                "Submitted gateway order ID does not match our record.",
                status.HTTP_400_BAD_REQUEST,
            )

        # P6-AUD-03: Reject verification of expired orders (order TTL enforcement)
        now_utc = datetime.now(UTC)
        if order.expires_at is not None and order.order_status not in (
            "payment_captured",
            "payment_authorized",
        ):
            exp = order.expires_at if order.expires_at.tzinfo is not None else order.expires_at.replace(tzinfo=UTC)
            if exp < now_utc:
                raise AppError(
                    "PAYMENT_ORDER_EXPIRED",
                    "This payment order has expired and can no longer be used.",
                    status.HTTP_409_CONFLICT,
                )

        ob = await self.repo.get_obligation_by_id_internal(order.premium_obligation_id)
        if ob is None:
            raise AppError("OBLIGATION_NOT_FOUND", "Premium obligation not found.", status.HTTP_404_NOT_FOUND)

        attempts = await self.repo.list_attempts_for_order(order.id)
        attempt = PaymentAttempt(
            payment_order_id=order.id,
            customer_id=principal.user_id,
            attempt_number=len(attempts) + 1,
            gateway_payment_id=payload.razorpay_payment_id,
            payment_method_category=payload.payment_method_category or "unknown",
            attempt_status="verification_pending",
        )
        self.db.add(attempt)
        await self.db.flush()

        # Verify checkout signature server-side
        sig_ok = self.provider.verify_checkout_signature(
            order_id=order.gateway_order_id,
            payment_id=payload.razorpay_payment_id,
            signature=payload.razorpay_signature,
        )
        if not sig_ok:
            attempt.attempt_status = "verification_failed"
            attempt.failure_category = "invalid_signature"
            if can_transition(ORDER_TRANSITIONS, order.order_status, "verification_failed"):
                order.order_status = "verification_failed"
            self.repo.add_audit_event(
                customer_id=principal.user_id,
                event_type="checkout_signature_failed",
                actor_type="customer",
                actor_id=str(principal.user_id),
                payment_order_id=order.id,
                details={"gateway_payment_id": mask_identifier(payload.razorpay_payment_id)},
            )
            await self.db.commit()
            raise AppError(
                "PAYMENT_VERIFICATION_FAILED",
                "Payment signature verification failed.",
                status.HTTP_400_BAD_REQUEST,
            )

        self.repo.add_audit_event(
            customer_id=principal.user_id,
            event_type="checkout_signature_verified",
            actor_type="customer",
            actor_id=str(principal.user_id),
            payment_order_id=order.id,
            details={"gateway_payment_id": mask_identifier(payload.razorpay_payment_id)},
        )

        # Fetch authoritative payment state from gateway
        gw_payment = await self.provider.fetch_payment(payload.razorpay_payment_id)
        if gw_payment.gateway_order_id and gw_payment.gateway_order_id != order.gateway_order_id:
            raise AppError("PAYMENT_ORDER_MISMATCH", "Gateway payment belongs to another order.", status.HTTP_400_BAD_REQUEST)
        if gw_payment.amount_paise != order.amount_paise or gw_payment.currency != order.currency:
            raise AppError(
                "PAYMENT_AMOUNT_MISMATCH",
                "Gateway payment amount or currency does not match obligation.",
                status.HTTP_400_BAD_REQUEST,
            )

        if (
            gw_payment.status == "authorized"
            and not gw_payment.captured
            and self.settings.razorpay_capture_mode == "manual"
        ):
            gw_payment = await self.provider.capture_payment(
                gw_payment.gateway_payment_id, order.amount_paise, order.currency
            )

        payment = await self._apply_gateway_payment_state(
            order=order,
            obligation=ob,
            gw_payment=gw_payment,
            attempt=attempt,
            actor_type="customer",
            actor_id=str(principal.user_id),
        )
        await self.db.commit()

        if order.order_status == "payment_captured":
            try:
                from app.modules.phase9.notifications_service import NotificationsService

                await NotificationsService(self.db).dispatch_customer_notification(
                    customer_id=principal.user_id,
                    event_type="payment_succeeded",
                    category="payments",
                    dedup_key=f"payment_succeeded:{order.id}",
                    title="Payment Successful",
                    body=f"Your verified payment of Rs {order.amount_paise // 100} has been recorded.",
                    why_received_reason=f"Triggered by verified payment order {order.id}.",
                    source_reference_type="payment_order",
                    source_reference_id=order.id,
                    action_url="/payments",
                    channels=("in_app", "email", "sms", "whatsapp"),
                    recipient_email=principal.email,
                    recipient_phone=principal.phone_e164,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("payment_notification_dispatch_failed", order_id=str(order.id), error_type=type(exc).__name__)

        summary = await self._to_payment_summary(payment, ob) if payment else None
        msg = (
            "Payment verified and captured."
            if order.order_status == "payment_captured"
            else "Payment is pending gateway capture confirmation."
        )
        return PaymentVerifyResponse(
            payment_order_id=order.id,
            order_status=order.order_status,
            obligation_status=ob.status,
            payment=summary,
            message=msg,
        )

    async def _apply_gateway_payment_state(
        self,
        *,
        order: PaymentOrder,
        obligation: PremiumObligation,
        gw_payment: GatewayPaymentResult,
        attempt: PaymentAttempt | None = None,
        actor_type: str,
        actor_id: str | None = None,
    ) -> Payment | None:
        now = datetime.now(UTC)
        payment = await self.repo.get_payment_by_gateway_id_internal(gw_payment.gateway_payment_id)

        if gw_payment.captured or gw_payment.status == "captured":
            if payment is None:
                payment = Payment(
                    customer_id=order.customer_id,
                    premium_obligation_id=obligation.id,
                    payment_order_id=order.id,
                    gateway_payment_id=gw_payment.gateway_payment_id,
                    amount_paise=order.amount_paise,
                    refunded_amount_paise=0,
                    currency=order.currency,
                    payment_status="payment_captured",
                    payment_method_category=gw_payment.method or "unknown",
                    merchant_settlement_status="pending",
                    captured_at=now,
                    last_reconciled_at=now,
                )
                self.db.add(payment)
                try:
                    await self.db.flush()
                except IntegrityError:
                    await self.db.rollback()
                    payment = await self.repo.get_payment_by_gateway_id_internal(gw_payment.gateway_payment_id)
                    if payment is None:
                        raise
            else:
                if can_transition(PAYMENT_TRANSITIONS, payment.payment_status, "payment_captured"):
                    payment.payment_status = "payment_captured"
                payment.captured_at = payment.captured_at or now
                payment.last_reconciled_at = now
                if gw_payment.method:
                    payment.payment_method_category = gw_payment.method

            if can_transition(ORDER_TRANSITIONS, order.order_status, "payment_captured"):
                order.order_status = "payment_captured"
            if obligation.status != "paid" and can_transition(OBLIGATION_TRANSITIONS, obligation.status, "paid"):
                obligation.status = "paid"
                obligation.paid_at = now
            if attempt is not None:
                attempt.attempt_status = "payment_captured"
                attempt.payment_method_category = gw_payment.method or attempt.payment_method_category

            # Renewal integration: payment captured moves renewal to issuance_pending (NOT renewed!)
            if obligation.renewal_request_id:
                renewal = await self.repo.get_renewal_for_customer(
                    order.customer_id, obligation.renewal_request_id
                )
                if renewal and renewal.request_status in ("quote_available", "customer_review", "payment_pending"):
                    if "issuance_pending" in RENEWAL_TRANSITIONS.get(renewal.request_status, frozenset()):
                        renewal.request_status = "issuance_pending"

            await self._ensure_receipt_generated(payment, obligation)
            self.repo.add_audit_event(
                customer_id=order.customer_id,
                event_type="payment_captured",
                actor_type=actor_type,
                actor_id=actor_id,
                payment_order_id=order.id,
                payment_id=payment.id,
                details={"amount_paise": payment.amount_paise, "method": payment.payment_method_category},
            )
            await self.repo.add_notification_safe(
                customer_id=order.customer_id,
                notification_type="payment_succeeded",
                title="Payment confirmed",
                body=f"Your payment of {payment.currency} {paise_to_inr_str(payment.amount_paise)} was captured and receipt generated.",
                dedup_key=f"pay_captured_{payment.id}",
                related_resource_id=payment.id,
            )
            return payment

        if gw_payment.status == "authorized":
            if payment is None:
                payment = Payment(
                    customer_id=order.customer_id,
                    premium_obligation_id=obligation.id,
                    payment_order_id=order.id,
                    gateway_payment_id=gw_payment.gateway_payment_id,
                    amount_paise=order.amount_paise,
                    refunded_amount_paise=0,
                    currency=order.currency,
                    payment_status="payment_authorized",
                    payment_method_category=gw_payment.method or "unknown",
                    merchant_settlement_status="pending",
                    last_reconciled_at=now,
                )
                self.db.add(payment)
                try:
                    await self.db.flush()
                except IntegrityError:
                    await self.db.rollback()
                    payment = await self.repo.get_payment_by_gateway_id_internal(gw_payment.gateway_payment_id)
                    if payment is None:
                        raise
            # Guarded: delayed authorized event never downgrades captured payment
            if order.order_status not in ("payment_captured", "refund_pending", "partially_refunded", "refunded"):
                if can_transition(ORDER_TRANSITIONS, order.order_status, "payment_authorized"):
                    order.order_status = "payment_authorized"
            if attempt is not None:
                attempt.attempt_status = "payment_authorized"
            await self.repo.add_notification_safe(
                customer_id=order.customer_id,
                notification_type="payment_pending",
                title="Payment pending capture confirmation",
                body="Your payment is authorized and awaiting final gateway capture.",
                dedup_key=f"pay_auth_{payment.id}",
                related_resource_id=payment.id,
            )
            return payment

        if gw_payment.status == "failed":
            # Guarded: late failed event never undoes captured payment
            if payment is not None and payment.payment_status in ("payment_captured", "partially_refunded", "refunded"):
                return payment
            if order.order_status not in ("payment_captured", "refund_pending", "partially_refunded", "refunded"):
                if can_transition(ORDER_TRANSITIONS, order.order_status, "payment_failed"):
                    order.order_status = "payment_failed"
                if obligation.status != "paid" and can_transition(OBLIGATION_TRANSITIONS, obligation.status, "failed"):
                    obligation.status = "failed"
            if attempt is not None:
                attempt.attempt_status = "payment_failed"
                attempt.failure_category = gw_payment.error_code or "gateway_failed"
            self.repo.add_audit_event(
                customer_id=order.customer_id,
                event_type="payment_failed",
                actor_type=actor_type,
                actor_id=actor_id,
                payment_order_id=order.id,
                details={"error_code": gw_payment.error_code},
            )
            await self.repo.add_notification_safe(
                customer_id=order.customer_id,
                notification_type="payment_failed",
                title="Payment failed",
                body="Your payment could not be completed. You can retry safely.",
                dedup_key=f"pay_failed_{order.id}_{gw_payment.gateway_payment_id}",
                related_resource_id=order.id,
            )
            return payment

        return payment

    async def _ensure_receipt_generated(
        self, payment: Payment, obligation: PremiumObligation
    ) -> PaymentReceipt:
        existing = await self.repo.get_receipt_by_payment(payment.id)
        if existing is not None:
            return existing

        policy_ref = obligation.source_reference or "N/A"
        if obligation.policy_id:
            pv = await self.repo.get_policy_for_customer(payment.customer_id, obligation.policy_id)
            if pv is not None:
                policy_ref = pv[0].policy_number_masked or mask_identifier(pv[0].policy_number)

        receipt_number = f"RCPT-{datetime.now(UTC):%Y%m%d}-{str(payment.id)[:8].upper()}"
        object_key = f"verified/{payment.customer_id}/receipts/{receipt_number}.pdf"
        pdf_bytes = build_payment_receipt_pdf(
            merchant_name=self.settings.razorpay_merchant_name,
            receipt_number=receipt_number,
            payment_id=payment.id,
            gateway_payment_id=payment.gateway_payment_id,
            customer_id=payment.customer_id,
            policy_reference=policy_ref,
            purpose=obligation.obligation_type.replace("_", " ").title(),
            amount_paise=payment.amount_paise,
            currency=payment.currency,
            payment_status=payment.payment_status,
            captured_at=payment.captured_at or datetime.now(UTC),
        )
        if isinstance(self.storage, LocalDevDocumentStorage):
            await self.storage.promote_to_verified(
                object_key=object_key, data=pdf_bytes, mime_type="application/pdf"
            )
        receipt = PaymentReceipt(
            payment_id=payment.id,
            customer_id=payment.customer_id,
            receipt_number=receipt_number,
            storage_object_key=object_key,
            document_type="payment_receipt",
        )
        self.db.add(receipt)
        await self.db.flush()
        return receipt

    async def process_razorpay_webhook(
        self,
        *,
        raw_body: bytes,
        signature: str,
        event_id_header: str | None,
    ) -> WebhookAckResponse:
        if not raw_body:
            raise AppError("EMPTY_WEBHOOK_BODY", "Empty webhook body.", status.HTTP_400_BAD_REQUEST)

        sig_ok = self.provider.verify_webhook_signature(raw_body=raw_body, signature=signature)
        if not sig_ok:
            logger.warning("razorpay_webhook_invalid_signature")
            raise AppError("INVALID_WEBHOOK_SIGNATURE", "Invalid webhook signature.", status.HTTP_400_BAD_REQUEST)

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AppError("MALFORMED_WEBHOOK_PAYLOAD", "Malformed JSON webhook payload.", status.HTTP_400_BAD_REQUEST) from exc
        if not isinstance(payload, dict):
            raise AppError("MALFORMED_WEBHOOK_PAYLOAD", "Invalid webhook payload object.", status.HTTP_400_BAD_REQUEST)

        payload_sha = hashlib.sha256(raw_body).hexdigest()
        event_id = (event_id_header or str(payload.get("id") or "")).strip() or f"sha256_{payload_sha[:24]}"
        event_type = str(payload.get("event") or "unknown")

        existing = await self.repo.get_webhook_event("razorpay", event_id)
        if existing is not None:
            # P6-AUD-02: Allow reprocessing of previously failed events (transient DB error recovery).
            # Events that completed processing (processed / ignored_duplicate) are skipped.
            if existing.processing_status != "failed":
                return WebhookAckResponse(
                    accepted=True,
                    event_id=event_id,
                    processing_status="ignored_duplicate",
                )
            # Failed event: reset and retry dispatch below
            existing.processing_status = "retrying"
            existing.attempt_count = (existing.attempt_count or 1) + 1
            await self.db.flush()
            try:
                await self._dispatch_webhook_event(event_type, payload)
                existing.processing_status = "processed"
                existing.processed_at = datetime.now(UTC)
                await self.db.commit()
            except Exception as exc:
                existing.processing_status = "failed"
                existing.safe_failure_category = type(exc).__name__
                await self.db.commit()
                raise
            return WebhookAckResponse(accepted=True, event_id=event_id, processing_status="processed")

        inbox = PaymentWebhookEvent(
            gateway="razorpay",
            gateway_event_id=event_id,
            event_type=event_type,
            signature_verification_status="verified",
            processing_status="received",
            payload_sha256=payload_sha,
            safe_summary_json={"event": event_type},
            attempt_count=1,
        )
        self.db.add(inbox)
        try:
            await self.db.flush()
        except IntegrityError:
            await self.db.rollback()
            return WebhookAckResponse(
                accepted=True,
                event_id=event_id,
                processing_status="ignored_duplicate",
            )

        try:
            await self._dispatch_webhook_event(event_type, payload)
            inbox.processing_status = "processed"
            inbox.processed_at = datetime.now(UTC)
            await self.db.commit()
        except Exception as exc:
            inbox.processing_status = "failed"
            inbox.safe_failure_category = type(exc).__name__
            await self.db.commit()
            raise

        return WebhookAckResponse(accepted=True, event_id=event_id, processing_status="processed")

    async def _dispatch_webhook_event(self, event_type: str, payload: dict[str, Any]) -> None:
        inner = payload.get("payload", {})
        if not isinstance(inner, dict):
            return

        if event_type in ("payment.authorized", "payment.captured", "payment.failed"):
            pay_entity = (inner.get("payment") or {}).get("entity") or {}
            if not isinstance(pay_entity, dict) or not pay_entity.get("id"):
                return
            gw_order_id = str(pay_entity.get("order_id") or "")
            if not gw_order_id:
                return
            order = await self.repo.get_order_by_gateway_id_internal(gw_order_id)
            if order is None:
                return
            ob = await self.repo.get_obligation_by_id_internal(order.premium_obligation_id)
            if ob is None:
                return
            gw_pay = GatewayPaymentResult(
                gateway_payment_id=str(pay_entity["id"]),
                gateway_order_id=gw_order_id,
                amount_paise=int(pay_entity.get("amount", order.amount_paise)),
                currency=str(pay_entity.get("currency", order.currency)),
                status=event_type.split(".")[1],
                method=str(pay_entity.get("method", "unknown")),
                captured=event_type == "payment.captured" or bool(pay_entity.get("captured", False)),
                error_code=str(pay_entity["error_code"]) if pay_entity.get("error_code") else None,
            )
            if gw_pay.amount_paise != order.amount_paise or gw_pay.currency != order.currency:
                # P6-AUD-05: Record audit trail for amount/currency mismatch — do not silently swallow
                self.repo.add_audit_event(
                    customer_id=order.customer_id,
                    event_type="webhook_amount_mismatch",
                    actor_type="webhook",
                    actor_id=event_type,
                    payment_order_id=order.id,
                    details={
                        "expected_amount_paise": order.amount_paise,
                        "received_amount_paise": gw_pay.amount_paise,
                        "expected_currency": order.currency,
                        "received_currency": gw_pay.currency,
                        "gateway_payment_id": mask_identifier(gw_pay.gateway_payment_id),
                    },
                )
                logger.warning(
                    "webhook_amount_mismatch",
                    extra={
                        "gateway_order_id": gw_order_id,
                        "expected_paise": order.amount_paise,
                        "received_paise": gw_pay.amount_paise,
                    },
                )
                return
            await self._apply_gateway_payment_state(
                order=order,
                obligation=ob,
                gw_payment=gw_pay,
                actor_type="webhook",
                actor_id=event_type,
            )
            return

        if event_type in ("refund.created", "refund.processed", "refund.failed"):
            ref_entity = (inner.get("refund") or {}).get("entity") or {}
            if not isinstance(ref_entity, dict) or not ref_entity.get("id"):
                return
            gw_refund_id = str(ref_entity["id"])
            refund = await self.repo.get_refund_by_gateway_id_internal(gw_refund_id)
            if refund is None:
                return
            payment = await self.repo.get_payment_by_id_internal(refund.payment_id)
            if payment is None:
                return
            if event_type == "refund.processed" and refund.refund_status != "completed":
                refund.refund_status = "completed"
                refund.completed_at = datetime.now(UTC)
                payment.refunded_amount_paise = min(
                    payment.amount_paise,
                    payment.refunded_amount_paise + refund.requested_amount_paise,
                )
                payment.payment_status = (
                    "refunded" if payment.refunded_amount_paise >= payment.amount_paise else "partially_refunded"
                )
                await self.repo.add_notification_safe(
                    customer_id=refund.customer_id,
                    notification_type="refund_completed",
                    title="Refund completed",
                    body=f"Refund of {refund.currency} {paise_to_inr_str(refund.requested_amount_paise)} has been processed.",
                    dedup_key=f"refund_done_{refund.id}",
                    related_resource_id=refund.id,
                )
            elif event_type == "refund.failed" and refund.refund_status != "completed":
                refund.refund_status = "failed"
                refund.safe_failure_reason = str(ref_entity.get("error_reason") or "gateway_refund_failed")

    async def get_payment_status(self, principal: CurrentPrincipal, payment_id: UUID) -> PaymentSummaryResponse:
        payment = await self.repo.get_payment_for_customer(principal.user_id, payment_id)
        if payment is None:
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)
        ob = await self.repo.get_obligation_by_id_internal(payment.premium_obligation_id)
        return await self._to_payment_summary(payment, ob)

    async def list_payments(
        self,
        principal: CurrentPrincipal,
        *,
        status_filter: str | None = None,
        policy_id: UUID | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaymentListResponse:
        rows, total = await self.repo.list_payments_for_customer(
            customer_id=principal.user_id,
            status_filter=status_filter,
            policy_id=policy_id,
            search=search,
            page=page,
            page_size=page_size,
        )
        items: list[PaymentSummaryResponse] = []
        for p in rows:
            ob = await self.repo.get_obligation_by_id_internal(p.premium_obligation_id)
            items.append(await self._to_payment_summary(p, ob))
        return PaymentListResponse(items=items, total=total, page=page, page_size=page_size)

    async def get_payment_detail(self, principal: CurrentPrincipal, payment_id: UUID) -> PaymentDetailResponse:
        payment = await self.repo.get_payment_for_customer(principal.user_id, payment_id)
        if payment is None:
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)
        ob = await self.repo.get_obligation_by_id_internal(payment.premium_obligation_id)
        summary = await self._to_payment_summary(payment, ob)
        attempts = await self.repo.list_attempts_for_order(payment.payment_order_id)
        events = await self.repo.list_audit_events_for_payment(
            principal.user_id, payment.id, payment.payment_order_id
        )
        committed_refunds = await self.repo.sum_committed_refunds_for_payment(payment.id)
        refundable_balance = max(0, payment.amount_paise - committed_refunds)
        return PaymentDetailResponse(
            **summary.model_dump(),
            attempts=[
                PaymentAttemptItemResponse(
                    id=a.id,
                    attempt_number=a.attempt_number,
                    gateway_payment_id_masked=mask_identifier(a.gateway_payment_id) if a.gateway_payment_id else None,
                    payment_method_category=a.payment_method_category,
                    attempt_status=a.attempt_status,
                    failure_category=a.failure_category,
                    created_at=a.created_at,
                )
                for a in attempts
            ],
            audit_events=[
                PaymentAuditEventResponse(
                    id=e.id,
                    event_type=e.event_type,
                    actor_type=e.actor_type,
                    details_json=e.details_json,
                    created_at=e.created_at,
                )
                for e in events
            ],
            refundable_balance_paise=refundable_balance,
        )

    async def list_payment_events(
        self, principal: CurrentPrincipal, payment_id: UUID
    ) -> list[PaymentAuditEventResponse]:
        payment = await self.repo.get_payment_for_customer(principal.user_id, payment_id)
        if payment is None:
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)
        events = await self.repo.list_audit_events_for_payment(
            principal.user_id, payment.id, payment.payment_order_id
        )
        return [
            PaymentAuditEventResponse(
                id=e.id,
                event_type=e.event_type,
                actor_type=e.actor_type,
                details_json=e.details_json,
                created_at=e.created_at,
            )
            for e in events
        ]

    async def list_refunds_for_payment(
        self, principal: CurrentPrincipal, payment_id: UUID
    ) -> list[RefundResponse]:
        payment = await self.repo.get_payment_for_customer(principal.user_id, payment_id)
        if payment is None:
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)
        refunds = await self.repo.list_refunds_for_payment(principal.user_id, payment.id)
        return [self._to_refund_response(r) for r in refunds]

    async def create_refund_request(
        self,
        principal: CurrentPrincipal,
        payment_id: UUID,
        payload: CreateRefundRequest,
        *,
        idempotency_key: str,
    ) -> RefundResponse:
        if not idempotency_key.strip():
            raise AppError("IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key header is required.", status.HTTP_400_BAD_REQUEST)

        existing = await self.repo.get_refund_by_idempotency(principal.user_id, idempotency_key.strip())
        if existing is not None:
            return self._to_refund_response(existing)

        payment = await self.repo.get_payment_for_customer(principal.user_id, payment_id)
        if payment is None:
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)
        if payment.payment_status not in ("payment_captured", "partially_refunded"):
            raise AppError(
                "PAYMENT_NOT_REFUNDABLE",
                "Only captured payments are eligible for refunds.",
                status.HTTP_409_CONFLICT,
            )

        # P6-AUD-01: Acquire row-level lock on Payment before computing refund headroom.
        # This serialises concurrent refund requests and prevents over-refunding.
        payment = await self.repo.get_payment_by_id_locked(payment.id)
        if payment is None:  # pragma: no cover – guard only
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)

        committed = await self.repo.sum_committed_refunds_for_payment(payment.id)
        if committed + payload.requested_amount_paise > payment.amount_paise:
            raise AppError(
                "REFUND_EXCEEDS_CAPTURED",
                "Requested refund exceeds remaining captured balance.",
                status.HTTP_409_CONFLICT,
            )

        refund = Refund(
            customer_id=principal.user_id,
            payment_id=payment.id,
            requested_amount_paise=payload.requested_amount_paise,
            currency=payment.currency,
            refund_status="requested",
            reason=payload.reason.strip(),
            idempotency_reference=idempotency_key.strip(),
        )
        self.db.add(refund)
        await self.db.flush()
        self.repo.add_audit_event(
            customer_id=principal.user_id,
            event_type="refund_requested",
            actor_type="customer",
            actor_id=str(principal.user_id),
            payment_id=payment.id,
            refund_id=refund.id,
            details={"requested_amount_paise": refund.requested_amount_paise},
        )
        await self.repo.add_notification_safe(
            customer_id=principal.user_id,
            notification_type="refund_initiated",
            title="Refund request submitted",
            body=f"Your refund request for {refund.currency} {paise_to_inr_str(refund.requested_amount_paise)} is under review.",
            dedup_key=f"refund_req_{refund.id}",
            related_resource_id=refund.id,
        )
        await self.db.commit()
        return self._to_refund_response(refund)

    async def get_refund_request(self, principal: CurrentPrincipal, refund_id: UUID) -> RefundResponse:
        refund = await self.repo.get_refund_for_customer(principal.user_id, refund_id)
        if refund is None:
            raise AppError("REFUND_NOT_FOUND", "Refund request not found.", status.HTTP_404_NOT_FOUND)
        return self._to_refund_response(refund)

    async def approve_and_execute_refund(
        self, refund_id: UUID, *, authorized_by: str
    ) -> RefundResponse:
        # P6-AUD-06: Acquire row-level lock on Refund to serialise concurrent approval calls.
        refund = await self.repo.get_refund_by_id_locked(refund_id)
        if refund is None:
            raise AppError("REFUND_NOT_FOUND", "Refund not found.", status.HTTP_404_NOT_FOUND)
        if refund.refund_status == "completed":
            return self._to_refund_response(refund)
        # Only "requested" status may be approved; re-check after acquiring lock.
        if refund.refund_status == "processing":
            raise AppError(
                "REFUND_ALREADY_PROCESSING",
                "This refund is already being processed.",
                status.HTTP_409_CONFLICT,
            )

        assert_transition(REFUND_TRANSITIONS, refund.refund_status, "approved", "refund")
        # P6-AUD-01: Also lock Payment row to prevent concurrent refund over-claims.
        payment = await self.repo.get_payment_by_id_locked(refund.payment_id)
        if payment is None:
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)

        committed_refunds = await self.repo.sum_committed_refunds_for_payment(payment.id)
        if payment.refunded_amount_paise + refund.requested_amount_paise > payment.amount_paise or committed_refunds > payment.amount_paise:
            raise AppError("REFUND_EXCEEDS_CAPTURED", "Cumulative refunds exceed captured amount.", status.HTTP_409_CONFLICT)

        refund.authorized_by = authorized_by
        refund.refund_status = "processing"
        refund.processed_at = datetime.now(UTC)

        gw_refund = await self.provider.create_refund(
            gateway_payment_id=payment.gateway_payment_id,
            amount_paise=refund.requested_amount_paise,
            notes={"refund_id": str(refund.id), "authorized_by": authorized_by},
        )
        refund.gateway_refund_id = gw_refund.gateway_refund_id
        if gw_refund.status == "processed":
            refund.refund_status = "completed"
            refund.completed_at = datetime.now(UTC)
            payment.refunded_amount_paise += refund.requested_amount_paise
            payment.payment_status = (
                "refunded" if payment.refunded_amount_paise >= payment.amount_paise else "partially_refunded"
            )
            await self.repo.add_notification_safe(
                customer_id=refund.customer_id,
                notification_type="refund_completed",
                title="Refund completed",
                body=f"Refund of {refund.currency} {paise_to_inr_str(refund.requested_amount_paise)} completed.",
                dedup_key=f"refund_done_{refund.id}",
                related_resource_id=refund.id,
            )

        self.repo.add_audit_event(
            customer_id=refund.customer_id,
            event_type="refund_executed",
            actor_type="staff",
            actor_id=authorized_by,
            payment_id=payment.id,
            refund_id=refund.id,
            details={"gateway_refund_id": refund.gateway_refund_id, "status": refund.refund_status},
        )
        await self.db.commit()
        return self._to_refund_response(refund)

    async def get_receipt(self, principal: CurrentPrincipal, payment_id: UUID) -> ReceiptResponse:
        payment = await self.repo.get_payment_for_customer(principal.user_id, payment_id)
        if payment is None:
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)
        if payment.payment_status not in ("payment_captured", "partially_refunded", "refunded"):
            raise AppError("RECEIPT_NOT_AVAILABLE", "Receipt is only generated for captured payments.", status.HTTP_409_CONFLICT)

        ob = await self.repo.get_obligation_by_id_internal(payment.premium_obligation_id)
        if ob is None:
            raise AppError("OBLIGATION_NOT_FOUND", "Obligation not found.", status.HTTP_404_NOT_FOUND)
        receipt = await self._ensure_receipt_generated(payment, ob)
        await self.db.commit()

        policy_masked = ob.source_reference
        if ob.policy_id:
            pv = await self.repo.get_policy_for_customer(principal.user_id, ob.policy_id)
            if pv is not None:
                policy_masked = pv[0].policy_number_masked or mask_identifier(pv[0].policy_number)

        return ReceiptResponse(
            id=receipt.id,
            payment_id=receipt.payment_id,
            receipt_number=receipt.receipt_number,
            document_type=receipt.document_type,
            amount_paise=payment.amount_paise,
            currency=payment.currency,
            policy_number_masked=policy_masked,
            generated_at=receipt.generated_at,
            download_url=f"/api/v1/customer/payments/{payment.id}/receipt/download",
        )

    async def download_receipt_pdf(
        self, principal: CurrentPrincipal, payment_id: UUID
    ) -> tuple[str, bytes]:
        payment = await self.repo.get_payment_for_customer(principal.user_id, payment_id)
        if payment is None:
            raise AppError("PAYMENT_NOT_FOUND", "Payment not found.", status.HTTP_404_NOT_FOUND)
        ob = await self.repo.get_obligation_by_id_internal(payment.premium_obligation_id)
        if ob is None:
            raise AppError("OBLIGATION_NOT_FOUND", "Obligation not found.", status.HTTP_404_NOT_FOUND)
        receipt = await self._ensure_receipt_generated(payment, ob)
        await self.db.commit()

        policy_ref = ob.source_reference or "N/A"
        if ob.policy_id:
            pv = await self.repo.get_policy_for_customer(principal.user_id, ob.policy_id)
            if pv is not None:
                policy_ref = pv[0].policy_number_masked or mask_identifier(pv[0].policy_number)

        pdf_bytes = build_payment_receipt_pdf(
            merchant_name=self.settings.razorpay_merchant_name,
            receipt_number=receipt.receipt_number,
            payment_id=payment.id,
            gateway_payment_id=payment.gateway_payment_id,
            customer_id=payment.customer_id,
            policy_reference=policy_ref,
            purpose=ob.obligation_type.replace("_", " ").title(),
            amount_paise=payment.amount_paise,
            currency=payment.currency,
            payment_status=payment.payment_status,
            captured_at=payment.captured_at or datetime.now(UTC),
        )
        return f"{receipt.receipt_number}.pdf", pdf_bytes

    async def get_renewal_payment_status(
        self, principal: CurrentPrincipal, renewal_id: UUID
    ) -> RenewalPaymentStatusResponse:
        renewal = await self.repo.get_renewal_for_customer(principal.user_id, renewal_id)
        if renewal is None:
            raise AppError("RENEWAL_NOT_FOUND", "Renewal request not found.", status.HTTP_404_NOT_FOUND)
        pv = await self.repo.get_policy_for_customer(principal.user_id, renewal.policy_id)
        policy = pv[0] if pv else None
        vehicle = pv[1] if pv else None
        ob = await self.repo.get_obligation_for_renewal(principal.user_id, renewal.id)
        latest_order = (
            await self.repo.get_latest_order_for_obligation(principal.user_id, ob.id) if ob else None
        )
        latest_payment = (
            await self.repo.get_latest_payment_for_obligation(principal.user_id, ob.id) if ob else None
        )
        ob_resp = None
        if ob is not None:
            elig_state = "payment_already_completed" if ob.status == "paid" else "payment_available"
            ob_resp = self._to_obligation_response(ob, policy, vehicle, elig_state, None)
        note = (
            "Premium payment captured. Awaiting insurer policy issuance confirmation."
            if renewal.request_status == "issuance_pending"
            else "Policy renewal issuance confirmed."
            if renewal.request_status == "renewed"
            else "Complete renewal payment to submit issuance to the insurer."
        )
        return RenewalPaymentStatusResponse(
            renewal_request_id=renewal.id,
            policy_id=renewal.policy_id,
            request_status=renewal.request_status,
            obligation=ob_resp,
            latest_order=self._to_order_response(latest_order) if latest_order else None,
            latest_payment=await self._to_payment_summary(latest_payment, ob) if latest_payment else None,
            insurer_issuance_note=note,
        )

    async def reconcile_unresolved_orders(self) -> ReconciliationSummaryResponse:
        orders = await self.repo.list_unresolved_orders()
        updated = 0
        still_pending = 0
        for order in orders:
            ob = await self.repo.get_obligation_by_id_internal(order.premium_obligation_id)
            if ob is None:
                continue
            try:
                gw_payments = await self.provider.fetch_order_payments(order.gateway_order_id)
            except AppError:
                still_pending += 1
                continue
            captured = next((gp for gp in gw_payments if gp.captured or gp.status == "captured"), None)
            target = captured or (gw_payments[0] if gw_payments else None)
            if target is None:
                still_pending += 1
                continue
            await self._apply_gateway_payment_state(
                order=order,
                obligation=ob,
                gw_payment=target,
                actor_type="reconciliation",
                actor_id="reconciler",
            )
            updated += 1
        await self.db.commit()
        return ReconciliationSummaryResponse(
            checked_count=len(orders),
            updated_count=updated,
            still_pending_count=still_pending,
        )

    def _to_obligation_response(
        self,
        ob: PremiumObligation,
        policy: Policy | None,
        vehicle: Vehicle | None,
        elig_state: str,
        elig_reason: str | None,
    ) -> PremiumObligationResponse:
        return PremiumObligationResponse(
            id=ob.id,
            policy_id=ob.policy_id,
            renewal_request_id=ob.renewal_request_id,
            quote_id=ob.quote_id,
            obligation_type=ob.obligation_type,
            policy_number_masked=(policy.policy_number_masked or mask_identifier(policy.policy_number)) if policy else None,
            insurer_name=policy.insurer_name if policy else None,
            vehicle_registration_masked=mask_identifier(vehicle.registration_number) if vehicle else None,
            vehicle_make_model=f"{vehicle.make} {vehicle.model}".strip() if vehicle else None,
            policy_type=policy.policy_type if policy else None,
            base_premium_paise=ob.base_premium_paise,
            tax_paise=ob.tax_paise,
            discount_paise=ob.discount_paise,
            amount_paise=ob.amount_paise,
            currency=ob.currency,
            status=ob.status,
            eligibility_state=elig_state,
            eligibility_reason=elig_reason,
            source_reference=ob.source_reference,
            due_at=ob.due_at,
            paid_at=ob.paid_at,
            created_at=ob.created_at,
        )

    def _to_order_response(self, order: PaymentOrder) -> PaymentOrderResponse:
        cap = self.provider.get_capabilities()
        return PaymentOrderResponse(
            id=order.id,
            premium_obligation_id=order.premium_obligation_id,
            gateway=order.gateway,
            gateway_order_id=order.gateway_order_id,
            receipt_ref=order.receipt_ref,
            amount_paise=order.amount_paise,
            currency=order.currency,
            order_status=order.order_status,
            checkout_key_id=cap.checkout_key_id,
            merchant_name=self.settings.razorpay_merchant_name,
            upi_intent_supported=cap.upi_intent_supported,
            dynamic_qr_supported=cap.dynamic_qr_supported,
            cards_supported=cap.cards_supported,
            netbanking_supported=cap.netbanking_supported,
            expires_at=order.expires_at,
            created_at=order.created_at,
        )

    async def _to_payment_summary(
        self, payment: Payment, ob: PremiumObligation | None
    ) -> PaymentSummaryResponse:
        receipt = await self.repo.get_receipt_by_payment(payment.id)
        policy_masked = ob.source_reference if ob else None
        if ob and ob.policy_id:
            pv = await self.repo.get_policy_for_customer(payment.customer_id, ob.policy_id)
            if pv is not None:
                policy_masked = pv[0].policy_number_masked or mask_identifier(pv[0].policy_number)
        return PaymentSummaryResponse(
            id=payment.id,
            premium_obligation_id=payment.premium_obligation_id,
            payment_order_id=payment.payment_order_id,
            gateway_payment_id=payment.gateway_payment_id,
            policy_id=ob.policy_id if ob else None,
            policy_number_masked=policy_masked,
            purpose=(ob.obligation_type.replace("_", " ").title() if ob else "Premium Payment"),
            amount_paise=payment.amount_paise,
            refunded_amount_paise=payment.refunded_amount_paise,
            currency=payment.currency,
            payment_status=payment.payment_status,
            payment_method_category=payment.payment_method_category,
            merchant_settlement_status=payment.merchant_settlement_status,
            receipt_available=receipt is not None,
            receipt_number=receipt.receipt_number if receipt else None,
            captured_at=payment.captured_at,
            created_at=payment.created_at,
        )

    @staticmethod
    def _to_refund_response(r: Refund) -> RefundResponse:
        return RefundResponse(
            id=r.id,
            payment_id=r.payment_id,
            gateway_refund_id=r.gateway_refund_id,
            requested_amount_paise=r.requested_amount_paise,
            currency=r.currency,
            refund_status=r.refund_status,
            reason=r.reason,
            safe_failure_reason=r.safe_failure_reason,
            requested_at=r.requested_at,
            processed_at=r.processed_at,
            completed_at=r.completed_at,
        )

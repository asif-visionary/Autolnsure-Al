"""Centralized Phase 6 payment state machines & exact Decimal INR->paise helpers."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from fastapi import status

from app.core.exceptions import AppError

ORDER_TRANSITIONS: dict[str, frozenset[str]] = {
    "created": frozenset({"order_pending", "order_created", "expired", "cancelled", "payment_failed"}),
    "order_pending": frozenset({"order_created", "expired", "cancelled", "payment_failed"}),
    "order_created": frozenset(
        {
            "checkout_initiated",
            "payment_pending",
            "verification_pending",
            "payment_authorized",
            "payment_captured",
            "payment_failed",
            "verification_failed",
            "expired",
            "cancelled",
        }
    ),
    "checkout_initiated": frozenset(
        {
            "payment_pending",
            "verification_pending",
            "payment_authorized",
            "payment_captured",
            "payment_failed",
            "verification_failed",
            "expired",
            "cancelled",
        }
    ),
    "payment_pending": frozenset(
        {
            "verification_pending",
            "payment_authorized",
            "payment_captured",
            "payment_failed",
            "verification_failed",
            "expired",
        }
    ),
    "verification_pending": frozenset(
        {"payment_authorized", "payment_captured", "payment_failed", "verification_failed"}
    ),
    "payment_authorized": frozenset({"payment_captured", "payment_failed", "refund_pending", "refunded"}),
    "payment_captured": frozenset({"refund_pending", "partially_refunded", "refunded", "disputed"}),
    "payment_failed": frozenset({"checkout_initiated", "payment_pending", "payment_captured"}),
    "verification_failed": frozenset({"verification_pending", "payment_captured", "payment_failed"}),
    "expired": frozenset(),
    "cancelled": frozenset(),
    "refund_pending": frozenset({"partially_refunded", "refunded", "payment_captured"}),
    "partially_refunded": frozenset({"refund_pending", "partially_refunded", "refunded", "disputed"}),
    "refunded": frozenset({"disputed"}),
    "disputed": frozenset({"payment_captured", "refunded"}),
}

PAYMENT_TRANSITIONS: dict[str, frozenset[str]] = {
    "payment_authorized": frozenset({"payment_captured", "payment_failed", "refunded"}),
    "payment_captured": frozenset({"refund_pending", "partially_refunded", "refunded", "disputed"}),
    "payment_failed": frozenset({"payment_captured"}),
    "refund_pending": frozenset({"partially_refunded", "refunded", "payment_captured"}),
    "partially_refunded": frozenset({"refund_pending", "partially_refunded", "refunded", "disputed"}),
    "refunded": frozenset({"disputed"}),
    "disputed": frozenset({"payment_captured", "refunded"}),
}

OBLIGATION_TRANSITIONS: dict[str, frozenset[str]] = {
    "unpaid": frozenset({"payment_pending", "paid", "failed", "overdue", "waived", "cancelled"}),
    "payment_pending": frozenset({"paid", "failed", "unpaid", "cancelled"}),
    "failed": frozenset({"payment_pending", "paid", "unpaid", "cancelled"}),
    "overdue": frozenset({"payment_pending", "paid", "waived", "cancelled"}),
    "paid": frozenset(),
    "waived": frozenset(),
    "cancelled": frozenset(),
}

REFUND_TRANSITIONS: dict[str, frozenset[str]] = {
    "requested": frozenset({"approved", "refund_pending", "processing", "rejected", "failed"}),
    "approved": frozenset({"refund_pending", "processing", "completed", "failed"}),
    "refund_pending": frozenset({"processing", "completed", "failed"}),
    "processing": frozenset({"completed", "failed"}),
    "completed": frozenset(),
    "failed": frozenset({"approved", "refund_pending", "processing"}),
    "rejected": frozenset(),
}

ACTIVE_ORDER_STATES: frozenset[str] = frozenset(
    {
        "created",
        "order_pending",
        "order_created",
        "checkout_initiated",
        "payment_pending",
        "verification_pending",
        "payment_authorized",
    }
)


def can_transition(table: dict[str, frozenset[str]], current: str, target: str) -> bool:
    if current == target:
        return True
    return target in table.get(current, frozenset())


def assert_transition(
    table: dict[str, frozenset[str]],
    current: str,
    target: str,
    entity_name: str,
) -> None:
    if not can_transition(table, current, target):
        raise AppError(
            code="INVALID_PAYMENT_STATE_TRANSITION",
            message=f"Invalid {entity_name} transition from '{current}' to '{target}'.",
            status_code=status.HTTP_409_CONFLICT,
        )


def inr_to_paise_exact(amount_inr: Decimal | str | int) -> int:
    """Convert INR Decimal/string/int to integer paise without floating-point arithmetic."""
    if isinstance(amount_inr, float):
        raise AppError(
            code="INVALID_MONETARY_TYPE",
            message="Floating-point currency values are prohibited.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    try:
        dec = Decimal(str(amount_inr))
    except (InvalidOperation, ValueError) as exc:
        raise AppError(
            code="INVALID_MONETARY_AMOUNT",
            message="Invalid INR monetary amount.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from exc
    if not dec.is_finite() or dec <= 0:
        raise AppError(
            code="INVALID_MONETARY_AMOUNT",
            message="Monetary amount must be positive.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    paise = int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return paise


def paise_to_inr_str(amount_paise: int) -> str:
    """Format integer paise as exact 2-decimal INR string (e.g., 1800000 -> '18000.00')."""
    dec = (Decimal(amount_paise) / Decimal("100")).quantize(Decimal("0.01"))
    return f"{dec:.2f}"

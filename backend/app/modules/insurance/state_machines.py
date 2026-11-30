"""Centralized Phase 3 state machines, registration normalization, VIN checks & masking helpers."""

import re

from fastapi import status

from app.core.exceptions import AppError

# Supported Indian registration formats:
# 1. Standard RTO: TN09AB1234, DL1CAA0001, KA01A1
# 2. Bharat Series (BH): 22BH1234AB
# 3. Temporary Registration (TR): TRTN091234 or TN09TR1234
# 4. Diplomatic/UN: 12CD345
_STD_RTO_RE = re.compile(r"^[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{1,4}$")
_BH_RE = re.compile(r"^\d{2}BH\d{4}[A-Z]{1,2}$")
_TEMP_RE = re.compile(r"^(TR[A-Z0-9]{4,14}|[A-Z]{2}\d{1,2}TR[A-Z0-9]{2,10})$")
_DIPLOMATIC_RE = re.compile(r"^\d{2,3}(CD|CC|UN)\d{1,4}$")
_VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")


def normalize_vehicle_registration(raw_registration: str) -> tuple[str, str]:
    """Return (display_registration, normalized_search_registration).

    Format validity NEVER proves legal vehicle ownership.
    """
    trimmed = re.sub(r"\s+", " ", raw_registration.strip().upper())
    normalized = re.sub(r"[^A-Z0-9]", "", trimmed)
    if len(normalized) < 5 or len(normalized) > 18:
        raise AppError(
            code="INVALID_REGISTRATION_NUMBER",
            message="Enter a valid Indian vehicle registration number (e.g., TN 09 AB 1234 or 22 BH 1234 AA).",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    valid = any(
        pattern.match(normalized)
        for pattern in (_STD_RTO_RE, _BH_RE, _TEMP_RE, _DIPLOMATIC_RE)
    )
    if not valid:
        raise AppError(
            code="INVALID_REGISTRATION_NUMBER",
            message="Registration number did not match supported Indian RTO, BH-series, or temporary registration formats.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return trimmed, normalized


def normalize_and_validate_vin(raw_vin: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", raw_vin.strip().upper())
    if not _VIN_RE.match(cleaned):
        raise AppError(
            code="INVALID_VIN",
            message="VIN must be 17 valid characters (letters excluding I, O, Q and digits).",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return cleaned


def mask_identifier(value: str, visible_tail: int = 4) -> str:
    clean = value.strip()
    if len(clean) <= visible_tail:
        return "*" * len(clean)
    return f"{'*' * (len(clean) - visible_tail)}{clean[-visible_tail:]}"


VEHICLE_CATEGORIES: frozenset[str] = frozenset(
    {"two_wheeler", "private_car", "commercial_ltv", "commercial_htv"}
)
FUEL_TYPES: frozenset[str] = frozenset({"petrol", "diesel", "cng", "ev", "hybrid"})

VEHICLE_VERIFICATION_STATES: frozenset[str] = frozenset(
    {
        "unverified",
        "not_submitted",
        "pending_verification",
        "verified",
        "verification_failed",
        "additional_info_required",
        "manually_reviewed",
        "verification_unavailable",
        "ocr_matched",
        "partner_verified",
        "mismatch_flagged",
        "archived",
    }
)

VERIFIED_VEHICLE_STATES: frozenset[str] = frozenset({"verified", "partner_verified", "manually_reviewed"})

RENEWAL_TRANSITIONS: dict[str, frozenset[str]] = {
    "not_eligible": frozenset(),
    "eligibility_pending": frozenset({"eligible", "not_eligible", "failed", "expired"}),
    "eligible": frozenset({"quote_requested", "quote_available", "failed", "expired"}),
    "quote_requested": frozenset({"quote_available", "failed", "expired"}),
    "quote_available": frozenset({"customer_review", "payment_pending", "expired", "failed"}),
    "customer_review": frozenset({"payment_pending", "expired", "failed"}),
    "payment_pending": frozenset({"issuance_pending", "failed", "expired"}),
    "issuance_pending": frozenset({"renewed", "failed"}),
    "renewed": frozenset(),
    "failed": frozenset({"eligible", "quote_requested"}),
    "expired": frozenset({"eligible", "quote_requested"}),
}

CHANGE_REQUEST_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"submitted", "cancelled"}),
    "submitted": frozenset({"pending_review", "additional_information_required", "approved", "rejected", "cancelled"}),
    "pending_review": frozenset({"additional_information_required", "approved", "rejected", "completed"}),
    "additional_information_required": frozenset({"submitted", "cancelled"}),
    "approved": frozenset({"completed"}),
    "rejected": frozenset(),
    "completed": frozenset(),
    "cancelled": frozenset(),
}

CANCELLATION_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"submitted", "cancelled"}),
    "submitted": frozenset({"pending_review", "additional_information_required", "approved", "rejected", "cancelled"}),
    "pending_review": frozenset({"additional_information_required", "approved", "rejected", "processing"}),
    "additional_information_required": frozenset({"submitted", "cancelled"}),
    "approved": frozenset({"processing", "refund_pending", "completed"}),
    "processing": frozenset({"cancelled", "refund_pending", "completed"}),
    "cancelled": frozenset({"refund_pending", "completed"}),
    "refund_pending": frozenset({"completed"}),
    "rejected": frozenset(),
    "completed": frozenset(),
}

PURCHASE_TRANSITIONS: dict[str, frozenset[str]] = {
    "quote_selected": frozenset({"proposal_pending", "cancelled"}),
    "proposal_pending": frozenset({"proposal_submitted", "failed", "cancelled"}),
    "proposal_submitted": frozenset({"payment_pending", "failed", "cancelled"}),
    "payment_pending": frozenset({"payment_confirmed", "failed", "cancelled"}),
    "payment_confirmed": frozenset({"issuance_pending", "issued", "failed"}),
    "issuance_pending": frozenset({"issued", "failed"}),
    "issued": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}

PERMITTED_POLICY_CHANGE_TYPES: frozenset[str] = frozenset(
    {"address_correction", "contact_correction", "vehicle_detail_correction", "nominee_update"}
)


def assert_valid_transition(
    current: str,
    target: str,
    transitions: dict[str, frozenset[str]],
    code: str = "INVALID_STATUS_TRANSITION",
) -> None:
    allowed = transitions.get(current, frozenset())
    if target not in allowed:
        raise AppError(
            code=code,
            message=f"Transition from '{current}' to '{target}' is not permitted.",
            status_code=status.HTTP_409_CONFLICT,
        )

"""Centralized Phase 4 Claim State Machine, Projection Wall, Reference Generator & Categories."""

import secrets
from datetime import UTC, datetime

from fastapi import status

from app.core.exceptions import AppError
from app.modules.dashboard.status_mappings import INTERNAL_TO_CUSTOMER_CLAIM_STATUS

ACCIDENT_TYPES: frozenset[str] = frozenset(
    {
        "collision",
        "single_vehicle",
        "multi_vehicle",
        "theft",
        "fire",
        "flood_natural_event",
        "other_covered",
    }
)

DAMAGE_CATEGORIES: frozenset[str] = frozenset(
    {
        "front_bumper",
        "rear_bumper",
        "bonnet",
        "doors",
        "windshield",
        "windows",
        "headlights",
        "rear_lights",
        "mirrors",
        "wheels_tyres",
        "roof",
        "engine_compartment",
        "undercarriage",
        "other_damage",
    }
)

EVIDENCE_CATEGORIES: frozenset[str] = frozenset(
    {
        "accident_photo",
        "damage_photo",
        "accident_video",
        "fir_police_report",
        "repair_estimate",
        "inspection_document",
        "supporting_evidence",
    }
)

WITHDRAWABLE_INTERNAL_STATES: frozenset[str] = frozenset(
    {
        "draft",
        "submitted",
        "intake_validation",
        "awaiting_insurer_registration",
        "insurer_registered",
        "documents_pending",
        "under_review",
        "under_verification",
        "surveyor_assignment_pending",
        "surveyor_assigned",
        "additional_info_requested",
        "additional_information_required",
        "additional_information_submitted",
    }
)

CLAIM_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"submitted", "awaiting_insurer_registration", "insurer_registered", "withdrawn"}),
    "submitted": frozenset(
        {
            "intake_validation",
            "awaiting_insurer_registration",
            "under_review",
            "documents_pending",
            "additional_info_requested",
            "withdrawn",
        }
    ),
    "intake_validation": frozenset(
        {"awaiting_insurer_registration", "under_review", "documents_pending", "withdrawn"}
    ),
    "awaiting_insurer_registration": frozenset(
        {"insurer_registered", "under_review", "additional_info_requested", "withdrawn"}
    ),
    "insurer_registered": frozenset(
        {
            "under_review",
            "surveyor_assignment_pending",
            "surveyor_assigned",
            "additional_info_requested",
            "investigation_review",
            "withdrawn",
        }
    ),
    "documents_pending": frozenset(
        {"under_review", "additional_information_submitted", "withdrawn"}
    ),
    "under_review": frozenset(
        {
            "surveyor_assignment_pending",
            "surveyor_assigned",
            "assessment_in_progress",
            "additional_info_requested",
            "investigation_review",
            "fraud_review_pending",
            "decision_pending",
            "approved",
            "partially_approved",
            "rejected",
            "withdrawn",
        }
    ),
    "surveyor_assignment_pending": frozenset({"surveyor_assigned", "under_review", "withdrawn"}),
    "surveyor_assigned": frozenset(
        {"inspection_scheduled", "inspection_completed", "assessment_in_progress", "withdrawn"}
    ),
    "inspection_scheduled": frozenset({"inspection_completed", "assessment_in_progress"}),
    "inspection_completed": frozenset({"assessment_in_progress", "decision_pending"}),
    "assessment_in_progress": frozenset(
        {"additional_info_requested", "decision_pending", "approved", "partially_approved", "rejected"}
    ),
    "additional_info_requested": frozenset(
        {"additional_information_submitted", "under_review", "withdrawn", "closed"}
    ),
    "additional_information_submitted": frozenset(
        {"under_review", "assessment_in_progress", "decision_pending", "withdrawn"}
    ),
    "fraud_review_pending": frozenset({"under_review", "decision_pending", "rejected"}),
    "investigation_review": frozenset({"under_review", "decision_pending", "rejected"}),
    "decision_pending": frozenset({"approved", "partially_approved", "rejected"}),
    "approved": frozenset({"settlement_pending", "settlement_initiated", "settled", "closed"}),
    "partially_approved": frozenset(
        {"settlement_pending", "settlement_initiated", "partially_settled", "settled", "closed"}
    ),
    "settlement_pending": frozenset({"settlement_initiated", "partially_settled", "settled"}),
    "settlement_initiated": frozenset({"partially_settled", "settled"}),
    "partially_settled": frozenset({"settled", "closed"}),
    "settled": frozenset({"closed"}),
    "rejected": frozenset({"closed"}),
    "withdrawn": frozenset({"closed"}),
    "closed": frozenset(),
}


def project_customer_claim_status(internal_status: str) -> str:
    return INTERNAL_TO_CUSTOMER_CLAIM_STATUS.get(internal_status, "under_review")


def assert_valid_claim_transition(current_internal: str, target_internal: str) -> None:
    allowed = CLAIM_TRANSITIONS.get(current_internal, frozenset())
    if target_internal not in allowed:
        raise AppError(
            code="INVALID_CLAIM_TRANSITION",
            message=f"Claim transition from '{current_internal}' to '{target_internal}' is not permitted.",
            status_code=status.HTTP_409_CONFLICT,
        )


def generate_platform_claim_number(now: datetime | None = None, prefix: str = "CLM") -> str:
    year = (now or datetime.now(UTC)).year
    token = secrets.token_hex(4).upper()
    return f"{prefix}-{year}-{token}"

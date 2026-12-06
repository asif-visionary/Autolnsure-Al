"""Documented status mappings, mandatory profile rules, and renewal classification helpers.

Single authoritative source of truth so backend aggregation and customer DTO projections
never diverge across routes or UI widgets.
"""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

# Only authorized/verified policies within effective period count as active coverage.
ACTIVE_POLICY_STATUSES: frozenset[str] = frozenset({"active", "expiring_soon"})
AUTHORIZED_POLICY_SOURCES: frozenset[str] = frozenset({"verified_existing", "partner_live"})
INACTIVE_POLICY_STATUSES: frozenset[str] = frozenset(
    {"expired", "cancelled", "suspended", "lapsed", "pending_verification"}
)

# Vehicles in deleted_at IS NULL and non-archived status count as valid registered vehicles.
EXCLUDED_VEHICLE_VERIFICATION_STATUSES: frozenset[str] = frozenset({"archived"})

# Authoritative mapping from internal workflow statuses -> customer-visible projection.
# fraud_review_pending & investigation_review MUST always project to under_review.
INTERNAL_TO_CUSTOMER_CLAIM_STATUS: dict[str, str] = {
    "draft": "draft",
    "submitted": "submitted",
    "intake_validation": "submitted",
    "awaiting_insurer_registration": "registration_pending",
    "insurer_registered": "under_review",
    "documents_pending": "documents_required",
    "under_review": "under_review",
    "under_verification": "under_review",
    "ai_assessed": "under_review",
    "assigned_to_officer": "under_review",
    "fraud_review_pending": "under_review",
    "investigation_review": "under_review",
    "decision_pending": "under_review",
    "surveyor_assignment_pending": "under_review",
    "surveyor_assigned": "surveyor_assigned",
    "inspection_scheduled": "inspection_in_progress",
    "inspection_completed": "inspection_in_progress",
    "assessment_in_progress": "inspection_in_progress",
    "additional_info_requested": "additional_info_requested",
    "additional_information_required": "additional_info_requested",
    "additional_information_submitted": "under_review",
    "approved": "approved",
    "partially_approved": "partially_approved",
    "settlement_pending": "settlement_in_progress",
    "settlement_initiated": "settlement_in_progress",
    "partially_settled": "partially_settled",
    "settled": "settled",
    "rejected": "rejected",
    "withdrawn": "withdrawn",
    "closed": "closed",
}

# Customer-visible claim statuses considered open / pending resolution.
PENDING_CUSTOMER_CLAIM_STATUSES: frozenset[str] = frozenset(
    {
        "submitted",
        "registration_pending",
        "documents_required",
        "under_review",
        "surveyor_assigned",
        "inspection_in_progress",
        "additional_info_requested",
        "approved",
        "partially_approved",
        "settlement_in_progress",
        "partially_settled",
    }
)
TERMINAL_CUSTOMER_CLAIM_STATUSES: frozenset[str] = frozenset(
    {"settled", "rejected", "withdrawn", "closed", "draft"}
)

CUSTOMER_STATUS_DISPLAY: dict[str, dict[str, str]] = {
    "draft": {
        "label": "Draft",
        "description": "Your claim draft is saved and has not yet been submitted.",
    },
    "submitted": {
        "label": "Claim Submitted",
        "description": "Your claim submission has been successfully recorded.",
    },
    "registration_pending": {
        "label": "Registration Pending",
        "description": "Your claim is awaiting formal insurer registration.",
    },
    "documents_required": {
        "label": "Documents Required",
        "description": "Additional supporting documents or information are required.",
    },
    "additional_info_requested": {
        "label": "Additional Review Required",
        "description": "Clarification or additional information has been requested.",
    },
    "under_review": {
        "label": "Claim Under Review",
        "description": "Your claim and supporting documents are being reviewed.",
    },
    "surveyor_assigned": {
        "label": "Claim Under Review",
        "description": "An authorised surveyor has been assigned to inspect your claim.",
    },
    "inspection_in_progress": {
        "label": "Claim Under Review",
        "description": "Vehicle inspection and technical assessment are in progress.",
    },
    "approved": {
        "label": "Claim Approved",
        "description": "A valid, authorised claim approval has been recorded.",
    },
    "partially_approved": {
        "label": "Claim Approved",
        "description": "A valid, authorised partial claim approval has been recorded.",
    },
    "rejected": {
        "label": "Claim Rejected",
        "description": "A valid, authorised claim decision has been recorded.",
    },
    "settlement_in_progress": {
        "label": "Settlement Processing",
        "description": "Your approved claim is progressing through settlement.",
    },
    "partially_settled": {
        "label": "Settlement Processing",
        "description": "A partial settlement has been processed; remaining settlement is in progress.",
    },
    "settled": {
        "label": "Claim Settled",
        "description": "Settlement completion has been verified.",
    },
    "withdrawn": {
        "label": "Claim Closed",
        "description": "This claim has been withdrawn at your request.",
    },
    "closed": {
        "label": "Claim Closed",
        "description": "This claim has been formally closed.",
    },
}


def get_customer_status_display(customer_status: str) -> dict[str, str]:
    return CUSTOMER_STATUS_DISPLAY.get(
        customer_status,
        {
            "label": "Claim Under Review",
            "description": "Your claim is progressing through our standard review workflow.",
        },
    )

CUSTOMER_VISIBLE_ACTIVITY_TYPES: frozenset[str] = frozenset(
    {
        "profile_updated",
        "avatar_updated",
        "avatar_removed",
        "phone_verified",
        "onboarding_completed",
        "vehicle_registered",
        "policy_linked",
        "claim_submitted",
        "document_uploaded",
        "claim_status_changed",
        "premium_payment_recorded",
        "renewal_reminder_generated",
        "support_ticket_created",
        "complaint_status_updated",
    }
)

ACTIVITY_ROUTE_BY_RESOURCE: dict[str, str] = {
    "profile": "/profile",
    "policy_link": "/policy-links",
    "policy": "/policies",
    "vehicle": "/vehicles",
    "claim": "/claims",
    "notification": "/dashboard",
}

# Documented mandatory fields for profile completeness (optional fields like date_of_birth,
# address_line_2, display_name, and avatar are intentionally excluded).
MANDATORY_PROFILE_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("first_name", "First name", "Required on policy schedules and claim forms."),
    ("last_name", "Last name", "Required on policy schedules and claim forms."),
    ("email_verified", "Verified email", "Required for security alerts and policy receipts."),
    ("phone_verified", "Verified mobile number", "Required for policy linking and claim OTP checks."),
    ("address_line_1", "Street address", "Required for surveyor dispatch and policy endorsements."),
    ("city", "City", "Required for garage locator and regional compliance."),
    ("state", "State", "Required for GST tax invoice jurisdiction."),
    ("postal_code", "PIN / postal code", "Required for regional assistance and verification."),
)


def mask_policy_number(policy_number: str) -> str:
    clean = policy_number.strip()
    if len(clean) <= 4:
        return "*" * len(clean)
    return f"{'*' * max(4, len(clean) - 4)}{clean[-4:]}"


@dataclass(frozen=True)
class RenewalClassification:
    include: bool
    days_remaining: int | None
    reminder_category: str
    reminder_status: str
    action_available: bool
    unavailable_reason: str | None


def classify_policy_renewal(
    *,
    status: str,
    source_type: str,
    effective_to: datetime | None,
    cancelled_at: datetime | None,
    replaced_by_policy_id: object | None,
    renewal_status: str | None,
    now_utc: datetime,
    window_days: int = 30,
    urgent_days: int = 7,
) -> RenewalClassification:
    """Determine if a policy warrants a renewal reminder without timezone off-by-one drift."""
    if cancelled_at is not None or status == "cancelled":
        return RenewalClassification(False, None, "cancelled", "Cancelled", False, "Policy was cancelled.")
    if replaced_by_policy_id is not None or renewal_status == "renewed":
        return RenewalClassification(
            False, None, "already_renewed", "Already Renewed", False, "Replacement policy already issued."
        )
    if source_type not in AUTHORIZED_POLICY_SOURCES:
        return RenewalClassification(
            False,
            None,
            "unverified",
            "Verification Pending",
            False,
            "Verify policy ownership before scheduling renewal reminders.",
        )

    if effective_to is None:
        return RenewalClassification(
            True,
            None,
            "expiry_unavailable",
            "Expiry Date Unavailable",
            False,
            "Insurer expiry date is unavailable; update or re-verify policy details.",
        )

    # Convert both timestamps to IST calendar date to avoid UTC midnight boundary drift for India motor policies.
    expiry_date_ist = (
        effective_to.astimezone(IST).date()
        if effective_to.tzinfo is not None
        else effective_to.date()
    )
    today_ist = now_utc.astimezone(IST).date()
    days_remaining = (expiry_date_ist - today_ist).days

    if days_remaining < 0 or status in ("expired", "lapsed"):
        return RenewalClassification(
            True,
            days_remaining,
            "expired",
            f"Expired {abs(days_remaining)} day(s) ago" if days_remaining < 0 else "Expired",
            False,
            "Automated online renewal checkout is scheduled for Phases 3 & 6.",
        )
    if days_remaining == 0:
        return RenewalClassification(
            True,
            0,
            "due_today",
            "Expires Today",
            False,
            "Automated online renewal checkout is scheduled for Phases 3 & 6.",
        )
    if days_remaining <= urgent_days:
        return RenewalClassification(
            True,
            days_remaining,
            "urgent",
            f"Urgent: {days_remaining} day(s) left",
            False,
            "Automated online renewal checkout is scheduled for Phases 3 & 6.",
        )
    if days_remaining <= window_days or status == "expiring_soon":
        return RenewalClassification(
            True,
            days_remaining,
            "upcoming",
            f"Due in {days_remaining} days",
            False,
            "Automated online renewal checkout is scheduled for Phases 3 & 6.",
        )

    return RenewalClassification(False, days_remaining, "not_due", "Active", False, None)

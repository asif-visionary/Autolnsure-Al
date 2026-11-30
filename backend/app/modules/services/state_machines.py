"""Centralized state machines and domain helpers for Phase 7 Services & Support."""

from __future__ import annotations

import math

from fastapi import status

from app.core.exceptions import AppError

# ---------------------------------------------------------------------------
# 1. Repair Job State Machine (separate from Claim, Assessment, Approval, Delivery)
# ---------------------------------------------------------------------------
REPAIR_JOB_TRANSITIONS: dict[str, frozenset[str]] = {
    "awaiting_garage_assignment": frozenset({"garage_assigned", "repair_cancelled", "repair_closed"}),
    "garage_assigned": frozenset(
        {"appointment_pending", "inspection_scheduled", "vehicle_received", "repair_cancelled"}
    ),
    "appointment_pending": frozenset({"inspection_scheduled", "vehicle_received", "repair_cancelled"}),
    "inspection_scheduled": frozenset({"vehicle_received", "inspection_in_progress", "repair_cancelled"}),
    "vehicle_received": frozenset({"inspection_in_progress", "inspection_completed", "repair_cancelled"}),
    "inspection_in_progress": frozenset({"inspection_completed", "estimate_submitted", "repair_cancelled"}),
    "inspection_completed": frozenset({"estimate_submitted", "approval_pending", "repair_cancelled"}),
    "estimate_submitted": frozenset({"approval_pending", "repair_approved", "repair_partially_approved", "repair_rejected"}),
    "approval_pending": frozenset({"repair_approved", "repair_partially_approved", "repair_rejected", "repair_cancelled"}),
    "repair_approved": frozenset({"parts_pending", "repair_in_progress", "repair_cancelled"}),
    "repair_partially_approved": frozenset({"parts_pending", "repair_in_progress", "estimate_submitted", "repair_cancelled"}),
    "repair_rejected": frozenset({"estimate_submitted", "repair_cancelled", "repair_closed"}),
    "parts_pending": frozenset({"repair_in_progress", "repair_cancelled"}),
    "repair_in_progress": frozenset({"parts_pending", "quality_inspection", "repair_completed", "repair_cancelled"}),
    "quality_inspection": frozenset({"repair_in_progress", "repair_completed", "ready_for_delivery"}),
    "repair_completed": frozenset({"quality_inspection", "ready_for_delivery", "vehicle_delivered"}),
    "ready_for_delivery": frozenset({"vehicle_delivered", "quality_inspection"}),
    "vehicle_delivered": frozenset({"repair_closed"}),
    "repair_cancelled": frozenset({"repair_closed"}),
    "repair_closed": frozenset(),
}

# ---------------------------------------------------------------------------
# 2. Surveyor Appointment State Machine
# ---------------------------------------------------------------------------
SURVEYOR_APPOINTMENT_TRANSITIONS: dict[str, frozenset[str]] = {
    "requested": frozenset({"pending_confirmation", "confirmed", "cancelled", "unable_to_schedule", "expired"}),
    "pending_confirmation": frozenset({"confirmed", "reschedule_requested", "cancelled", "unable_to_schedule", "expired"}),
    "confirmed": frozenset({"reschedule_requested", "rescheduled", "completed", "cancelled", "expired"}),
    "reschedule_requested": frozenset({"rescheduled", "confirmed", "cancelled", "unable_to_schedule", "expired"}),
    "rescheduled": frozenset({"reschedule_requested", "completed", "cancelled", "expired"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
    "unable_to_schedule": frozenset({"requested", "cancelled"}),
    "expired": frozenset({"requested"}),
}

# ---------------------------------------------------------------------------
# 3. Repair Estimate & Approval State Machines
# ---------------------------------------------------------------------------
ESTIMATE_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"approved", "partially_approved", "rejected", "additional_information_required", "superseded"}),
    "additional_information_required": frozenset({"pending", "approved", "partially_approved", "rejected", "superseded"}),
    "approved": frozenset({"superseded"}),
    "partially_approved": frozenset({"superseded", "approved"}),
    "rejected": frozenset({"superseded"}),
    "superseded": frozenset(),
}

APPROVAL_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"approved", "partially_approved", "rejected", "additional_information_required", "superseded"}),
    "additional_information_required": frozenset({"pending", "approved", "partially_approved", "rejected", "superseded"}),
    "approved": frozenset({"superseded"}),
    "partially_approved": frozenset({"approved", "superseded"}),
    "rejected": frozenset({"superseded"}),
    "superseded": frozenset(),
}

# ---------------------------------------------------------------------------
# 4. Vehicle Delivery State Machine
# ---------------------------------------------------------------------------
DELIVERY_TRANSITIONS: dict[str, frozenset[str]] = {
    "repair_not_completed": frozenset({"quality_check_pending", "quality_check_completed"}),
    "quality_check_pending": frozenset({"quality_check_completed", "repair_not_completed"}),
    "quality_check_completed": frozenset({"ready_for_pickup", "delivery_scheduled", "quality_check_pending"}),
    "ready_for_pickup": frozenset({"delivery_scheduled", "handover_pending", "delivered", "delivery_disputed"}),
    "delivery_scheduled": frozenset({"handover_pending", "delivered", "ready_for_pickup", "delivery_disputed"}),
    "handover_pending": frozenset({"delivered", "delivery_disputed", "delivery_scheduled"}),
    "delivered": frozenset({"delivery_disputed"}),
    "delivery_disputed": frozenset({"handover_pending", "delivered"}),
}

# ---------------------------------------------------------------------------
# 5. Roadside Assistance Request State Machine
# ---------------------------------------------------------------------------
ROADSIDE_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"submitted", "customer_cancelled"}),
    "submitted": frozenset(
        {"eligibility_check", "pending_dispatch", "provider_assigned", "unavailable", "customer_cancelled", "failed"}
    ),
    "eligibility_check": frozenset(
        {"pending_dispatch", "provider_assigned", "rejected", "unavailable", "customer_cancelled", "failed"}
    ),
    "pending_dispatch": frozenset(
        {"provider_assigned", "accepted", "unavailable", "customer_cancelled", "provider_cancelled", "failed"}
    ),
    "provider_assigned": frozenset(
        {"accepted", "en_route", "customer_cancelled", "provider_cancelled", "rejected", "failed"}
    ),
    "accepted": frozenset({"en_route", "arrived", "customer_cancelled", "provider_cancelled", "failed"}),
    "en_route": frozenset({"arrived", "service_in_progress", "customer_cancelled", "provider_cancelled", "failed"}),
    "arrived": frozenset({"service_in_progress", "completed", "provider_cancelled", "failed"}),
    "service_in_progress": frozenset({"completed", "failed"}),
    "completed": frozenset(),
    "customer_cancelled": frozenset(),
    "provider_cancelled": frozenset(),
    "rejected": frozenset(),
    "unavailable": frozenset(),
    "failed": frozenset(),
}

CUSTOMER_CANCELLABLE_ROADSIDE_STATUSES = frozenset(
    {"draft", "submitted", "eligibility_check", "pending_dispatch", "provider_assigned", "accepted"}
)

ACTIVE_ROADSIDE_STATUSES = frozenset(
    {
        "submitted",
        "eligibility_check",
        "pending_dispatch",
        "provider_assigned",
        "accepted",
        "en_route",
        "arrived",
        "service_in_progress",
    }
)

# ---------------------------------------------------------------------------
# 6. Support Ticket State Machine
# ---------------------------------------------------------------------------
SUPPORT_TICKET_TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"submitted", "assigned", "in_progress", "escalated", "resolved", "closed"}),
    "submitted": frozenset({"assigned", "in_progress", "awaiting_internal_team", "escalated", "resolved", "closed"}),
    "assigned": frozenset({"in_progress", "awaiting_customer", "awaiting_internal_team", "escalated", "resolved", "closed"}),
    "in_progress": frozenset({"awaiting_customer", "awaiting_internal_team", "escalated", "resolved", "closed"}),
    "awaiting_customer": frozenset({"in_progress", "awaiting_internal_team", "escalated", "resolved", "closed"}),
    "awaiting_internal_team": frozenset({"in_progress", "awaiting_customer", "escalated", "resolved", "closed"}),
    "escalated": frozenset({"assigned", "in_progress", "awaiting_customer", "resolved", "closed"}),
    "resolved": frozenset({"closed", "reopened"}),
    "closed": frozenset({"reopened"}),
    "reopened": frozenset({"assigned", "in_progress", "awaiting_customer", "escalated", "resolved", "closed"}),
}


def can_transition(table: dict[str, frozenset[str]], current: str, target: str) -> bool:
    return target in table.get(current, frozenset())


def assert_transition(
    table: dict[str, frozenset[str]], current: str, target: str, entity_name: str
) -> None:
    if not can_transition(table, current, target):
        raise AppError(
            "INVALID_STATE_TRANSITION",
            f"Cannot transition {entity_name} from '{current}' to '{target}'.",
            status.HTTP_409_CONFLICT,
        )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(r * c, 2)

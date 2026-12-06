"""Centralized Phase 5 Document Type Registry, Processing State Machine, PII Scrubber & Dynamic Checklist Rules."""

import re
from dataclasses import dataclass

from fastapi import status

from app.core.exceptions import AppError


@dataclass(frozen=True)
class DocumentTypeSpec:
    code: str
    label: str
    group: str  # "policy" | "vehicle" | "claim"
    ocr_supported: bool
    description: str


DOCUMENT_TYPE_REGISTRY: dict[str, DocumentTypeSpec] = {
    "policy_pdf": DocumentTypeSpec("policy_pdf", "Insurance Policy PDF", "policy", True, "Primary motor insurance policy document."),
    "policy_schedule": DocumentTypeSpec("policy_schedule", "Policy Schedule", "policy", True, "Policy coverage and IDV schedule."),
    "policy_endorsement": DocumentTypeSpec("policy_endorsement", "Policy Endorsement", "policy", True, "Endorsement or modification document."),
    "renewal_document": DocumentTypeSpec("renewal_document", "Renewal Document", "policy", True, "Policy renewal notice or certificate."),
    "rc_book": DocumentTypeSpec("rc_book", "Registration Certificate (RC)", "vehicle", True, "Official vehicle registration certificate."),
    "driving_licence": DocumentTypeSpec("driving_licence", "Driving Licence", "claim", True, "Government-issued motor driving licence."),
    "purchase_invoice": DocumentTypeSpec("purchase_invoice", "Vehicle Purchase Invoice", "vehicle", True, "Dealer invoice for vehicle purchase."),
    "fir_police_report": DocumentTypeSpec("fir_police_report", "FIR / Police Report", "claim", True, "Police First Information Report or GD entry."),
    "accident_report": DocumentTypeSpec("accident_report", "Accident Report", "claim", True, "Written accident report or spot panchnama."),
    "repair_estimate": DocumentTypeSpec("repair_estimate", "Repair Estimate", "claim", True, "Garage preliminary repair cost estimate."),
    "garage_invoice": DocumentTypeSpec("garage_invoice", "Garage Final Invoice", "claim", True, "Final itemized repair invoice from garage."),
    "surveyor_report": DocumentTypeSpec("surveyor_report", "Surveyor Report", "claim", True, "Authorized surveyor inspection report."),
    "accident_photo": DocumentTypeSpec("accident_photo", "Accident Scene Photo", "claim", False, "Photograph of accident scene."),
    "damage_photo": DocumentTypeSpec("damage_photo", "Vehicle Damage Photo", "claim", False, "Photograph of vehicle damage."),
    "supporting_document": DocumentTypeSpec("supporting_document", "Supporting Document", "claim", True, "Other claim or vehicle supporting document."),
}

# Field-type specific confidence thresholds (never a single arbitrary threshold)
FIELD_CONFIDENCE_THRESHOLDS: dict[str, float] = {
    "policy_number": 0.80,
    "registration_number": 0.80,
    "vin_or_chassis": 0.85,
    "total_amount": 0.78,
    "premium_amount": 0.78,
    "idv_amount": 0.78,
    "invoice_number": 0.75,
    "report_reference": 0.75,
    "policy_start_date": 0.72,
    "policy_expiry_date": 0.72,
    "invoice_date": 0.72,
    "incident_date": 0.72,
    "insurer_name": 0.65,
    "garage_name": 0.65,
    "manufacturer": 0.65,
    "model": 0.65,
}
DEFAULT_FIELD_CONFIDENCE_THRESHOLD = 0.70

DOC_PROCESSING_TRANSITIONS: dict[str, frozenset[str]] = {
    "uploaded": frozenset({"validation_pending", "quarantined", "queued", "failed", "cancelled"}),
    "validation_pending": frozenset({"quarantined", "queued", "failed", "cancelled"}),
    "quarantined": frozenset({"failed", "cancelled"}),
    "queued": frozenset({"processing", "failed", "cancelled"}),
    "processing": frozenset({"extraction_completed", "failed", "cancelled"}),
    "extraction_completed": frozenset({"validation_completed", "review_required", "failed"}),
    "validation_completed": frozenset({"completed", "review_required", "failed"}),
    "review_required": frozenset({"completed", "failed", "queued"}),
    "completed": frozenset({"queued"}),  # allows explicit re-processing
    "failed": frozenset({"queued", "cancelled"}),
    "cancelled": frozenset(),
}


def assert_valid_doc_processing_transition(current: str, target: str) -> None:
    allowed = DOC_PROCESSING_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise AppError(
            "INVALID_DOCUMENT_PROCESSING_TRANSITION",
            f"Document processing transition '{current}' -> '{target}' is not permitted.",
            status.HTTP_409_CONFLICT,
        )


_AADHAAR_RE = re.compile(r"\b(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})\b")
_PAN_RE = re.compile(r"\b([A-Z]{5})(\d{4})([A-Z])\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def redact_sensitive_ocr_text(text: str) -> str:
    """Scrub Aadhaar, PAN, and email PII before storing or returning redacted OCR text."""
    scrubbed = _AADHAAR_RE.sub(lambda m: f"XXXX-XXXX-{m.group(3)}", text)
    scrubbed = _PAN_RE.sub(lambda m: f"XXXXX{m.group(2)}X", scrubbed)
    scrubbed = _EMAIL_RE.sub("[REDACTED_EMAIL]", scrubbed)
    return scrubbed


@dataclass(frozen=True)
class ChecklistRuleItem:
    requirement_type: str
    title: str
    description: str
    reason: str
    required: bool
    source_rule: str


def build_claim_checklist_rules(
    *,
    claim_type: str,
    accident_type: str,
    third_party_involved: bool,
    policy_verified: bool,
) -> list[ChecklistRuleItem]:
    """Compute dynamic, rule-traceable document requirements for a claim."""
    rules: list[ChecklistRuleItem] = []

    if accident_type == "windshield_glass":
        rules.append(
            ChecklistRuleItem(
                requirement_type="damage_photo",
                title="Vehicle Damage Photographs",
                description="Clear photographs of windshield/glass damage.",
                reason="Damage photographs are required for glass claims.",
                required=True,
                source_rule="RULE_WINDSHIELD_DAMAGE_PHOTO",
            )
        )
        rules.append(
            ChecklistRuleItem(
                requirement_type="repair_estimate",
                title="Repair Estimate / Glass Quote",
                description="Itemized glass replacement or repair estimate.",
                reason="Repair estimate is required for this claim.",
                required=True,
                source_rule="RULE_WINDSHIELD_ESTIMATE",
            )
        )
    else:
        rules.append(
            ChecklistRuleItem(
                requirement_type="damage_photo",
                title="Vehicle Damage Photographs",
                description="Clear photographs showing damaged vehicle areas and number plate.",
                reason="Damage photographs are required to substantiate motor claims.",
                required=True,
                source_rule="RULE_STANDARD_DAMAGE_PHOTO",
            )
        )
        rules.append(
            ChecklistRuleItem(
                requirement_type="repair_estimate",
                title="Repair Estimate",
                description="Garage repair estimate or itemized parts/labour quote.",
                reason="Repair estimate is required for this claim.",
                required=True,
                source_rule="RULE_STANDARD_REPAIR_ESTIMATE",
            )
        )
        rules.append(
            ChecklistRuleItem(
                requirement_type="rc_book",
                title="Vehicle Registration Certificate (RC)",
                description="Clear copy of the vehicle RC book/smart card.",
                reason="RC copy is required to confirm vehicle registration details.",
                required=True,
                source_rule="RULE_STANDARD_RC_BOOK",
            )
        )

    fir_required = accident_type in ("theft", "fire") or third_party_involved or claim_type == "theft"
    rules.append(
        ChecklistRuleItem(
            requirement_type="fir_police_report",
            title="FIR / Police Report",
            description="Copy of police First Information Report or official incident entry.",
            reason=(
                "FIR / Police Report is required for theft, fire, or third-party involvement claims."
                if fir_required
                else "Police documentation is not currently required for this claim."
            ),
            required=fir_required,
            source_rule="RULE_FIR_THEFT_FIRE_THIRD_PARTY" if fir_required else "RULE_FIR_OPTIONAL",
        )
    )

    rules.append(
        ChecklistRuleItem(
            requirement_type="policy_pdf",
            title="Insurance Policy Copy",
            description="Policy schedule PDF showing active coverage dates and IDV.",
            reason=(
                "Policy is already verified in your portfolio; policy copy is optional."
                if policy_verified
                else "Policy document is required because policy verification is pending."
            ),
            required=not policy_verified,
            source_rule="RULE_POLICY_COPY_VERIFIED" if policy_verified else "RULE_POLICY_COPY_UNVERIFIED",
        )
    )
    return rules

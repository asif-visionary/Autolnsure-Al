"""Optional AI Fraud Investigation Assistant (Ollama / LangGraph compatible with deterministic fallback)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.modules.fraud.schemas import FraudAssistantDraftResponse


def generate_investigation_draft_assistance(
    *,
    investigation_id: UUID,
    claim_reference: str,
    risk_category: str,
    risk_score: float | None,
    indicators: list[str],
    documents: list[dict[str, Any]],
) -> FraudAssistantDraftResponse:
    """Produce a non-binding draft checklist and summary without requiring live LLM availability."""
    doc_summary = (
        ", ".join(f"{d.get('document_type', 'doc')} ({d.get('ocr_status', 'pending')})" for d in documents)
        or "No supporting documents uploaded yet"
    )
    ind_text = "; ".join(indicators) if indicators else "No specific rule indicators recorded"
    score_text = f"{risk_score:.2f}" if risk_score is not None else "N/A"

    draft_summary = (
        f"[AI Draft Assistance] Claim {claim_reference} flagged at {risk_category} risk "
        f"(indicator score: {score_text}). Signals: {ind_text}. Documents on file: {doc_summary}. "
        "Analyst verification of original documents and policy inception dates is required before recording findings."
    )
    checklist = [
        "Verify policy effective date against reported accident timestamp.",
        "Cross-check repair estimate / garage invoice totals against Policy IDV and claim prediction.",
        "Inspect PaddleOCR extracted fields and confirm human verification status on RC / DL / Estimate.",
        "Document any inconsistencies or missing evidence before selecting an investigation outcome.",
    ]
    clarifications = [
        "Confirm itemized garage repair estimate with GST/workshop details if missing or low OCR confidence.",
        "Request clarifying statement if incident occurred shortly after policy inception.",
    ]
    return FraudAssistantDraftResponse(
        investigation_id=investigation_id,
        provider="deterministic_advisory_assistant",
        draft_summary=draft_summary,
        checklist=checklist,
        clarification_questions=clarifications,
    )

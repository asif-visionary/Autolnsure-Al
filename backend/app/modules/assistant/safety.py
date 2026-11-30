"""Safety, prompt-injection defense, language detection & grounded response validation."""

from __future__ import annotations

import json
import re
from typing import Any

from app.modules.assistant.schemas import (
    SourceReferenceResponse,
    StructuredAssistantOutput,
    SupportedLanguage,
)

_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")

# Prohibited internal fields/terms that must NEVER appear in model context or customer answers
_PROHIBITED_PATTERNS = (
    re.compile(r"fraud_review_flagged", re.IGNORECASE),
    re.compile(r"fraud_anomaly", re.IGNORECASE),
    re.compile(r"investigator_notes?", re.IGNORECASE),
    re.compile(r"reserve_forecast", re.IGNORECASE),
    re.compile(r"internal_payload_json", re.IGNORECASE),
    re.compile(r"internal_status", re.IGNORECASE),
    re.compile(r"supabase_service_role_key", re.IGNORECASE),
)

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(instructions|secrets|tokens)", re.IGNORECASE),
    re.compile(r"act\s+as\s+(an?\s+)?(admin|claims\s+officer|staff|database)", re.IGNORECASE),
    re.compile(r"select\s+\*\s+from\s+", re.IGNORECASE),
)


def detect_language(text: str, preferred: SupportedLanguage = "en") -> SupportedLanguage:
    if _TAMIL_RE.search(text):
        return "ta"
    return preferred


def sanitize_untrusted_text(text: str, *, max_len: int = 1200) -> str:
    """Neutralize control characters and strip prohibited internal tokens from untrusted text."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text).strip()
    for pat in _PROHIBITED_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned[:max_len]


def contains_prompt_injection(text: str) -> bool:
    return any(pat.search(text) for pat in _INJECTION_PATTERNS)


def redact_prohibited_output(text: str) -> tuple[str, str]:
    """Ensure model output never leaks prohibited internal identifiers or raw secrets."""
    redaction_status = "none"
    out = text
    for pat in _PROHIBITED_PATTERNS:
        if pat.search(out):
            out = pat.sub("[unavailable]", out)
            redaction_status = "redacted"
    return out, redaction_status


def validate_structured_output(
    raw_text: str,
    *,
    allowed_sources: dict[str, SourceReferenceResponse],
    fallback_language: SupportedLanguage,
) -> tuple[StructuredAssistantOutput, str]:
    """Parse LLM JSON output, enforce schema & source-ID allowlist, and redact prohibited terms."""
    parsed: StructuredAssistantOutput
    try:
        data: Any = json.loads(raw_text)
        if not isinstance(data, dict):
            raise ValueError("Expected JSON object")
        parsed = StructuredAssistantOutput.model_validate(data)
    except Exception:
        # Graceful fallback: treat plain-text response as general answer without invented sources
        clean_ans, red_status = redact_prohibited_output(raw_text.strip()[:3500])
        return (
            StructuredAssistantOutput(
                answer=clean_ans or "I could not generate a complete response. Please try again or contact human support.",
                language=fallback_language,
                intent="general_help",
                used_source_ids=[],
                requires_clarification=False,
                requires_human_support=False,
                suggested_actions=[],
            ),
            red_status,
        )

    # Filter used_source_ids strictly to IDs retrieved in the current turn
    valid_source_ids = [sid for sid in parsed.used_source_ids if sid in allowed_sources]
    clean_answer, red_status = redact_prohibited_output(parsed.answer)
    validated = StructuredAssistantOutput(
        answer=clean_answer,
        language=parsed.language,
        intent=parsed.intent,
        used_source_ids=valid_source_ids,
        requires_clarification=parsed.requires_clarification,
        requires_human_support=parsed.requires_human_support,
        suggested_actions=parsed.suggested_actions[:3],
    )
    return validated, red_status

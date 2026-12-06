"""InsureMate AI Staff Copilot: Permission-validated, LangGraph-style state orchestrator with Qwen3.5/Qwen3 Ollama support."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.modules.assistant.providers import OllamaProvider
from app.modules.assistant.safety import contains_prompt_injection, sanitize_untrusted_text
from app.modules.dashboard.models import Claim
from app.modules.documents.models import Document, DocumentExtractedField
from app.modules.health.models import HealthInsuranceClaim, HealthInsurancePolicy
from app.modules.intelligence.models import ClaimPrediction
from app.modules.life.models import LifeInsuranceClaim, LifeInsurancePolicy
from app.modules.staff.models import FraudCase, StaffAuditLog, StaffCopilotRun
from app.modules.staff.rbac import StaffPrincipal
from app.modules.staff.schemas import (
    StaffCopilotChatRequest,
    StaffCopilotChatResponse,
    StaffCopilotToolTrace,
)

logger = get_logger(__name__)

DOMAIN_REQUIRED_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "claims": ("claims.read",),
    "document": ("documents.read",),
    "motor": ("claims.read",),
    "health": ("claims.read",),
    "life": ("claims.read",),
    "fraud": ("fraud.read",),
}

_PII_REDACT_PATTERNS = (
    (re.compile(r"\b\d{10,16}\b"), "[REDACTED_NUMBER]"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[REDACTED_PAN]"),
)


def scrub_prompt_pii(text: str) -> str:
    cleaned = text
    for pattern, repl in _PII_REDACT_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned[:1000]


@dataclass
class CopilotGraphState:
    domain: str
    prompt: str
    tools_executed: list[StaffCopilotToolTrace]
    context_payload: dict[str, Any]
    source_references: list[str]
    requires_human_approval: bool


class StaffCopilotOrchestrator:
    """Deterministic state-graph orchestrator for Staff Copilot assistants."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.settings = get_settings()

    async def run_chat(
        self,
        *,
        staff: StaffPrincipal,
        payload: StaffCopilotChatRequest,
    ) -> StaffCopilotChatResponse:
        t0 = time.monotonic()
        safe_prompt = sanitize_untrusted_text(payload.prompt, max_len=2000)

        required_perms = DOMAIN_REQUIRED_PERMISSIONS.get(payload.assistant_domain, ("copilot.use",))
        missing = [p for p in required_perms if not staff.has_permission(p)]
        if missing:
            raise PermissionError(
                f"Missing required permission(s) for {payload.assistant_domain} copilot: {', '.join(missing)}"
            )

        if contains_prompt_injection(safe_prompt):
            run = StaffCopilotRun(
                staff_id=staff.user_id,
                assistant_domain=payload.assistant_domain,
                model_name=payload.model_name,
                comparison_model_name=payload.compare_with_model,
                user_prompt_redacted=scrub_prompt_pii(safe_prompt),
                tools_executed_json=[],
                response_summary="Blocked potential prompt-injection or unauthorized system/DB probe.",
                requires_human_approval=False,
                human_approval_status="not_required",
                related_entity_type=payload.related_entity_type,
                related_entity_id=payload.related_entity_id,
                latency_ms=int((time.monotonic() - t0) * 1000),
            )
            self.db.add(run)
            await self.db.commit()
            return StaffCopilotChatResponse(
                run_id=run.id,
                assistant_domain=payload.assistant_domain,
                model_name="policy_guard",
                model_provider="deterministic",
                response_summary=run.response_summary,
                tools_executed=[],
                source_references=[],
                requires_human_approval=False,
                human_approval_status="not_required",
                latency_ms=run.latency_ms,
                safety_notice="Advisory AI Copilot only. Prompt-injection and unauthorized data probes are blocked.",
            )

        state = CopilotGraphState(
            domain=payload.assistant_domain,
            prompt=safe_prompt,
            tools_executed=[],
            context_payload={},
            source_references=[],
            requires_human_approval=any(
                kw in safe_prompt.lower()
                for kw in ("recommend", "decision", "approve", "reject", "escalate", "checklist", "summary")
            ),
        )
        await self._execute_domain_tools(staff, payload, state)

        primary_text, provider_used = await self._infer_with_model(
            model_name=payload.model_name,
            state=state,
        )

        comparison_text: str | None = None
        if payload.compare_with_model and payload.compare_with_model != payload.model_name:
            comparison_text, _ = await self._infer_with_model(
                model_name=payload.compare_with_model,
                state=state,
            )

        approval_status = "pending" if state.requires_human_approval else "not_required"
        latency_ms = max(1, int((time.monotonic() - t0) * 1000))

        run = StaffCopilotRun(
            staff_id=staff.user_id,
            assistant_domain=payload.assistant_domain,
            model_name=payload.model_name,
            comparison_model_name=payload.compare_with_model,
            user_prompt_redacted=scrub_prompt_pii(safe_prompt),
            tools_executed_json=[t.model_dump() for t in state.tools_executed],
            response_summary=primary_text,
            comparison_summary=comparison_text,
            requires_human_approval=state.requires_human_approval,
            human_approval_status=approval_status,
            related_entity_type=payload.related_entity_type,
            related_entity_id=payload.related_entity_id,
            latency_ms=latency_ms,
        )
        self.db.add(run)
        self.db.add(
            StaffAuditLog(
                actor_id=staff.user_id,
                actor_role=staff.role,
                action="copilot.run",
                resource_type="staff_copilot_run",
                resource_id=str(run.id),
                outcome="success",
                details_json={
                    "domain": payload.assistant_domain,
                    "model": payload.model_name,
                    "tools": [t.tool_name for t in state.tools_executed],
                },
            )
        )
        await self.db.commit()

        return StaffCopilotChatResponse(
            run_id=run.id,
            assistant_domain=payload.assistant_domain,
            model_name=payload.model_name,
            model_provider=provider_used,
            response_summary=primary_text,
            comparison_model_name=payload.compare_with_model,
            comparison_summary=comparison_text,
            tools_executed=state.tools_executed,
            source_references=state.source_references,
            requires_human_approval=state.requires_human_approval,
            human_approval_status=approval_status,
            latency_ms=latency_ms,
            safety_notice=(
                "Strictly advisory AI Copilot output. Humans retain 100% authority for claim decisions, "
                "underwriting, document verification, and fraud determinations."
            ),
        )

    async def _execute_domain_tools(
        self,
        staff: StaffPrincipal,
        payload: StaffCopilotChatRequest,
        state: CopilotGraphState,
    ) -> None:
        entity_id = payload.related_entity_id

        if state.domain in {"claims", "motor"} and staff.has_permission("claims.read"):
            stmt = select(Claim).order_by(desc(Claim.created_at)).limit(5)
            if entity_id:
                stmt = select(Claim).where(Claim.id == entity_id)
            claims = (await self.db.scalars(stmt)).all()
            claim_rows: list[dict[str, Any]] = [
                {
                    "claim_number": c.claim_number,
                    "accident_type": c.accident_type,
                    "internal_status": c.internal_status,
                    "estimated_paise": c.customer_estimated_amount_paise,
                    "fraud_flagged": c.fraud_review_flagged,
                }
                for c in claims
            ]
            state.context_payload["motor_claims"] = claim_rows
            state.source_references.extend([str(c.claim_number) for c in claims])
            state.tools_executed.append(
                StaffCopilotToolTrace(
                    tool_name="fetch_motor_claims_context",
                    status="ok",
                    summary=f"Retrieved {len(claim_rows)} motor claim record(s).",
                )
            )
            if claims:
                preds = (
                    await self.db.scalars(
                        select(ClaimPrediction)
                        .where(ClaimPrediction.claim_id.in_([c.id for c in claims]))
                        .order_by(desc(ClaimPrediction.created_at))
                        .limit(5)
                    )
                ).all()
                state.context_payload["predictions"] = [
                    {
                        "claim_id": str(p.claim_id),
                        "predicted_paise": p.predicted_amount_paise,
                        "model_version_id": str(p.model_version_id),
                    }
                    for p in preds
                ]
                state.tools_executed.append(
                    StaffCopilotToolTrace(
                        tool_name="fetch_claim_predictions",
                        status="ok",
                        summary=f"Retrieved {len(preds)} ML prediction(s).",
                    )
                )

        if state.domain == "health" and staff.has_permission("claims.read"):
            h_claims = (
                await self.db.scalars(
                    select(HealthInsuranceClaim)
                    .order_by(desc(HealthInsuranceClaim.created_at))
                    .limit(5)
                )
            ).all()
            h_policies = (
                await self.db.scalars(
                    select(HealthInsurancePolicy)
                    .order_by(desc(HealthInsurancePolicy.created_at))
                    .limit(5)
                )
            ).all()
            state.context_payload["health_claims"] = [
                {
                    "claim_reference": c.claim_reference,
                    "hospital_name": c.hospital_name,
                    "status": c.claim_status,
                    "claimed_amount_paise": c.claimed_amount_paise,
                }
                for c in h_claims
            ]
            state.context_payload["health_policies_count"] = len(h_policies)
            state.source_references.extend([c.claim_reference for c in h_claims])
            state.tools_executed.append(
                StaffCopilotToolTrace(
                    tool_name="fetch_health_claims_and_policies",
                    status="ok",
                    summary=f"Retrieved {len(h_claims)} health claim(s) and {len(h_policies)} policy record(s).",
                )
            )

        if state.domain == "life" and staff.has_permission("claims.read"):
            l_claims = (
                await self.db.scalars(
                    select(LifeInsuranceClaim)
                    .order_by(desc(LifeInsuranceClaim.created_at))
                    .limit(5)
                )
            ).all()
            l_policies = (
                await self.db.scalars(
                    select(LifeInsurancePolicy)
                    .order_by(desc(LifeInsurancePolicy.created_at))
                    .limit(5)
                )
            ).all()
            state.context_payload["life_claims"] = [
                {
                    "claim_reference": c.claim_reference,
                    "claimant_relationship": c.claimant_relationship,
                    "status": c.claim_status,
                }
                for c in l_claims
            ]
            state.context_payload["life_policies_count"] = len(l_policies)
            state.source_references.extend([c.claim_reference for c in l_claims])
            state.tools_executed.append(
                StaffCopilotToolTrace(
                    tool_name="fetch_life_claims_and_policies",
                    status="ok",
                    summary=f"Retrieved {len(l_claims)} life claim(s) and {len(l_policies)} policy record(s).",
                )
            )

        if state.domain == "document" and staff.has_permission("documents.read"):
            docs = (
                await self.db.scalars(select(Document).order_by(desc(Document.created_at)).limit(5))
            ).all()
            ext_fields = (
                await self.db.scalars(
                    select(DocumentExtractedField)
                    .order_by(desc(DocumentExtractedField.created_at))
                    .limit(10)
                )
            ).all()
            state.context_payload["documents"] = [
                {
                    "id": str(d.id),
                    "document_type": d.document_type,
                    "verification_status": d.verification_status,
                    "processing_status": d.processing_status,
                }
                for d in docs
            ]
            state.context_payload["extracted_fields_count"] = len(ext_fields)
            state.source_references.extend([f"DOC-{str(d.id)[:8]}" for d in docs])
            state.tools_executed.append(
                StaffCopilotToolTrace(
                    tool_name="fetch_ocr_document_queue",
                    status="ok",
                    summary=f"Retrieved {len(docs)} document(s) and {len(ext_fields)} OCR extracted field(s).",
                )
            )

        if state.domain == "fraud" and staff.has_permission("fraud.read"):
            cases = (
                await self.db.scalars(
                    select(FraudCase).order_by(desc(FraudCase.created_at)).limit(5)
                )
            ).all()
            state.context_payload["fraud_cases"] = [
                {
                    "case_reference": fc.case_reference,
                    "claim_reference": fc.claim_reference,
                    "risk_score": fc.risk_score,
                    "status": fc.status,
                    "indicators": fc.indicators_json,
                }
                for fc in cases
            ]
            state.source_references.extend([fc.case_reference for fc in cases])
            state.tools_executed.append(
                StaffCopilotToolTrace(
                    tool_name="fetch_fraud_cases_context",
                    status="ok",
                    summary=f"Retrieved {len(cases)} fraud investigation case(s).",
                )
            )

    async def _infer_with_model(
        self,
        *,
        model_name: str,
        state: CopilotGraphState,
    ) -> tuple[str, str]:
        if self.settings.insuremate_provider == "ollama" and self.settings.app_env != "test":
            provider = OllamaProvider(
                base_url=self.settings.ollama_base_url,
                chat_model=model_name,
                timeout_seconds=15,
            )
            try:
                res = await provider.chat_completion(
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are InsureMate Staff Copilot for AutoInsure AI. "
                                "Summarize only verified context provided. Never approve or reject claims."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Domain: {state.domain}\nContext: {state.context_payload}\nQuestion: {state.prompt}",
                        },
                    ]
                )
                if res.raw_text.strip():
                    return res.raw_text.strip(), f"ollama:{model_name}"
            except Exception as exc:
                logger.warning("staff_copilot_ollama_unavailable", model=model_name, err=type(exc).__name__)

        refs = ", ".join(state.source_references[:5]) if state.source_references else "No matching records in queue"
        summary_parts = [
            f"[{state.domain.upper()} ASSISTANT — {model_name} (Deterministic Grounded Mode)]",
            f"Reviewed references: {refs}.",
        ]
        if state.domain in {"claims", "motor"}:
            claims = state.context_payload.get("motor_claims", [])
            flagged = sum(1 for c in claims if c.get("fraud_flagged"))
            summary_parts.append(
                f"Found {len(claims)} motor claim(s) ({flagged} flagged for review). "
                "Verify RC, driving licence, repair estimate, and surveyor photos before recording a human decision."
            )
        elif state.domain == "health":
            hc = state.context_payload.get("health_claims", [])
            summary_parts.append(
                f"Found {len(hc)} health claim(s). Check discharge summary, itemised hospital bill, and policy waiting-period eligibility."
            )
        elif state.domain == "life":
            lc = state.context_payload.get("life_claims", [])
            summary_parts.append(
                f"Found {len(lc)} life claim(s). Verify nominee KYC, policy schedule, death certificate, and medical/legal checklist."
            )
        elif state.domain == "document":
            docs = state.context_payload.get("documents", [])
            summary_parts.append(
                f"Found {len(docs)} document(s) in verification queue. Compare PaddleOCR extracted fields against original document without mutating raw OCR."
            )
        elif state.domain == "fraud":
            cases = state.context_payload.get("fraud_cases", [])
            summary_parts.append(
                f"Found {len(cases)} fraud alert case(s). Risk scores are investigation indicators only—verify supporting evidence before escalation."
            )

        return " ".join(summary_parts), f"deterministic_fallback:{model_name}"

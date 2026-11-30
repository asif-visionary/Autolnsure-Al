"""Service layer for Phase 8 InsureMate AI Assistant, Feedback, Preferences & Support Handover."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.assistant.models import (
    AIConversation,
    AIFeedback,
    AIHandoff,
    AIMessage,
    AIMessageSource,
    AIPreference,
)
from app.modules.assistant.orchestrator import AssistantOrchestrator
from app.modules.assistant.providers import LLMProvider, build_llm_provider
from app.modules.assistant.repository import AssistantRepository
from app.modules.assistant.schemas import (
    AssistantCapabilitiesResponse,
    AssistantPreferencesResponse,
    ConversationDetailResponse,
    ConversationSummaryResponse,
    CreateConversationRequest,
    FeedbackResponse,
    HandoffConfirmRequest,
    HandoffConfirmResponse,
    HandoffPreviewResponse,
    MessageItemResponse,
    SendMessageRequest,
    SendMessageResponse,
    SourceReferenceResponse,
    SubmitFeedbackRequest,
    SuggestedAction,
    SuggestedPromptItem,
    SupportedLanguage,
    UpdateAssistantPreferencesRequest,
    UpdateConversationRequest,
)
from app.modules.assistant.tool_registry import execute_allowed_tool
from app.modules.services.schemas import CreateSupportTicketRequest
from app.modules.services.service import ServicesService

_ASSISTANT_DISCLAIMER = (
    "InsureMate AI provides informational guidance based on your authorized records and approved documentation. "
    "It does not replace your official policy contract or authorized insurer/surveyor decisions."
)


class AssistantService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings | None = None,
        provider: LLMProvider | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.repo = AssistantRepository(db)
        self.provider = provider or build_llm_provider(self.settings)

    # -----------------------------------------------------------------------
    # Capabilities & Context-Aware Suggestions
    # -----------------------------------------------------------------------
    async def get_capabilities(self) -> AssistantCapabilitiesResponse:
        if not self.settings.insuremate_enabled:
            return AssistantCapabilitiesResponse(
                enabled=False,
                provider="unavailable",
                model_name=self.settings.ollama_chat_model,
                model_available=False,
                provider_healthy=False,
                streaming_enabled=False,
                feedback_enabled=self.settings.insuremate_enable_feedback,
                supported_languages=["en", "ta"],
                disclaimer=_ASSISTANT_DISCLAIMER,
                unavailable_reason="InsureMate AI is disabled.",
            )
        health = await self.provider.health_check()
        return AssistantCapabilitiesResponse(
            enabled=True,
            provider=health.provider,
            model_name=health.model_name,
            model_available=health.model_available,
            provider_healthy=health.healthy,
            streaming_enabled=self.settings.insuremate_streaming_enabled and health.healthy,
            feedback_enabled=self.settings.insuremate_enable_feedback,
            supported_languages=["en", "ta"],
            disclaimer=_ASSISTANT_DISCLAIMER,
            unavailable_reason=health.error_reason,
        )

    async def get_suggestions(
        self, principal: CurrentPrincipal, *, language: SupportedLanguage = "en"
    ) -> list[SuggestedPromptItem]:
        pol_res = await execute_allowed_tool(self.db, principal=principal, tool_name="get_my_policies")
        clm_res = await execute_allowed_tool(self.db, principal=principal, tool_name="get_my_claims")
        has_policies = bool(pol_res.data.get("policies"))
        has_claims = bool(clm_res.data.get("claims"))

        items: list[SuggestedPromptItem] = []
        if has_policies:
            items.append(
                SuggestedPromptItem(
                    label="Active Policy" if language == "en" else "பாலிசி விவரம்",
                    prompt="Explain my active policy." if language == "en" else "எனது பாலிசி விவரங்களை விளக்கவும்.",
                    language=language,
                )
            )
            items.append(
                SuggestedPromptItem(
                    label="Policy Expiry" if language == "en" else "பாலிசி காலாவதி",
                    prompt="When does my policy expire?" if language == "en" else "எனது பாலிசி எப்போது காலாவதியாகும்?",
                    language=language,
                )
            )
        if has_claims:
            items.append(
                SuggestedPromptItem(
                    label="Claim Status" if language == "en" else "Claim நிலை",
                    prompt="What is the status of my claim?" if language == "en" else "எனது claim நிலை என்ன?",
                    language=language,
                )
            )
            items.append(
                SuggestedPromptItem(
                    label="Missing Documents" if language == "en" else "தேவையான ஆவணங்கள்",
                    prompt="Which documents are still required?" if language == "en" else "எந்த ஆவணங்கள் இன்னும் தேவைப்படுகின்றன?",
                    language=language,
                )
            )
        items.append(
            SuggestedPromptItem(
                label="Coverage Guide" if language == "en" else "காப்பீட்டு விளக்கம்",
                prompt="What is the difference between comprehensive and third-party coverage?"
                if language == "en"
                else "Comprehensive மற்றும் Third-Party காப்பீட்டிற்கு என்ன வித்தியாசம்?",
                language=language,
            )
        )
        items.append(
            SuggestedPromptItem(
                label="Vehicle Protection" if language == "en" else "தமிழில் உதவி",
                prompt="How can I protect my vehicle better?" if language == "en" else "தமிழில் உதவி தேவை.",
                language=language,
            )
        )
        return items

    # -----------------------------------------------------------------------
    # Conversations CRUD
    # -----------------------------------------------------------------------
    async def create_conversation(
        self, principal: CurrentPrincipal, payload: CreateConversationRequest
    ) -> ConversationSummaryResponse:
        prefs = await self.repo.get_preferences(principal.user_id)
        lang = payload.language or (
            cast(SupportedLanguage, prefs.preferred_language)
            if prefs
            else self.settings.insuremate_default_language
        )
        conv = AIConversation(
            customer_id=principal.user_id,
            title=(payload.title or "InsureMate Chat").strip(),
            language=lang,
            status="active",
        )
        self.db.add(conv)
        await self.db.commit()
        await self.db.refresh(conv)
        return self._to_conv_summary(conv)

    async def list_conversations(self, principal: CurrentPrincipal) -> list[ConversationSummaryResponse]:
        convs = await self.repo.list_conversations(principal.user_id)
        return [self._to_conv_summary(c) for c in convs]

    async def get_conversation(
        self, principal: CurrentPrincipal, conversation_id: UUID
    ) -> ConversationDetailResponse:
        conv = await self.repo.get_conversation(principal.user_id, conversation_id)
        if conv is None:
            raise AppError("CONVERSATION_NOT_FOUND", "Conversation not found.", status.HTTP_404_NOT_FOUND)
        msgs = await self.repo.list_messages(principal.user_id, conv.id)
        src_map = await self.repo.list_sources_for_messages(
            principal.user_id, [m.id for m in msgs]
        )
        return ConversationDetailResponse(
            **self._to_conv_summary(conv).model_dump(),
            messages=[self._to_msg_response(m, src_map.get(m.id, [])) for m in msgs],
        )

    async def update_conversation(
        self,
        principal: CurrentPrincipal,
        conversation_id: UUID,
        payload: UpdateConversationRequest,
    ) -> ConversationSummaryResponse:
        conv = await self.repo.get_conversation(principal.user_id, conversation_id)
        if conv is None:
            raise AppError("CONVERSATION_NOT_FOUND", "Conversation not found.", status.HTTP_404_NOT_FOUND)
        if payload.title is not None:
            conv.title = payload.title.strip()
        if payload.language is not None:
            conv.language = payload.language
        if payload.status is not None:
            conv.status = payload.status
        await self.db.commit()
        await self.db.refresh(conv)
        return self._to_conv_summary(conv)

    async def delete_conversation(
        self, principal: CurrentPrincipal, conversation_id: UUID
    ) -> dict[str, str]:
        conv = await self.repo.get_conversation(principal.user_id, conversation_id)
        if conv is None:
            raise AppError("CONVERSATION_NOT_FOUND", "Conversation not found.", status.HTTP_404_NOT_FOUND)
        conv.status = "deleted"
        await self.db.commit()
        return {"status": "deleted", "conversation_id": str(conv.id)}

    async def list_messages(
        self, principal: CurrentPrincipal, conversation_id: UUID
    ) -> list[MessageItemResponse]:
        conv = await self.repo.get_conversation(principal.user_id, conversation_id)
        if conv is None:
            raise AppError("CONVERSATION_NOT_FOUND", "Conversation not found.", status.HTTP_404_NOT_FOUND)
        msgs = await self.repo.list_messages(principal.user_id, conv.id)
        src_map = await self.repo.list_sources_for_messages(
            principal.user_id, [m.id for m in msgs]
        )
        return [self._to_msg_response(m, src_map.get(m.id, [])) for m in msgs]

    # -----------------------------------------------------------------------
    # Send Message (with Idempotency + Non-Locking DB Pattern)
    # -----------------------------------------------------------------------
    async def send_message(
        self,
        principal: CurrentPrincipal,
        conversation_id: UUID,
        payload: SendMessageRequest,
        *,
        idempotency_key: str | None = None,
        request_id: str | None = None,
    ) -> SendMessageResponse:
        if not self.settings.insuremate_enabled:
            raise AppError("ASSISTANT_DISABLED", "InsureMate AI is currently disabled.", status.HTTP_503_SERVICE_UNAVAILABLE)

        conv = await self.repo.get_conversation(principal.user_id, conversation_id)
        if conv is None:
            raise AppError("CONVERSATION_NOT_FOUND", "Conversation not found.", status.HTTP_404_NOT_FOUND)
        if conv.status != "active":
            raise AppError("CONVERSATION_NOT_ACTIVE", "Cannot post to an archived or deleted conversation.", status.HTTP_409_CONFLICT)

        content = payload.content.strip()
        if not content:
            raise AppError("EMPTY_MESSAGE", "Message cannot be empty.", status.HTTP_422_UNPROCESSABLE_CONTENT)
        if len(content) > self.settings.insuremate_max_message_length:
            raise AppError(
                "MESSAGE_TOO_LONG",
                f"Message exceeds maximum length of {self.settings.insuremate_max_message_length} characters.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        idem = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
        if idem:
            existing_user = await self.repo.get_message_by_idempotency(principal.user_id, conv.id, idem)
            if existing_user is not None:
                existing_asst = await self.repo.get_next_assistant_message(
                    principal.user_id, conv.id, existing_user.created_at
                )
                if existing_asst is not None:
                    src_map = await self.repo.list_sources_for_messages(principal.user_id, [existing_asst.id])
                    return SendMessageResponse(
                        user_message=self._to_msg_response(existing_user, []),
                        assistant_message=self._to_msg_response(existing_asst, src_map.get(existing_asst.id, [])),
                        disclaimer=_ASSISTANT_DISCLAIMER,
                    )

        lang = payload.language or cast(SupportedLanguage, conv.language)
        prior_msgs = await self.repo.list_messages(principal.user_id, conv.id, limit=self.settings.insuremate_history_window)
        history_window = [
            {"role": "assistant" if m.sender == "assistant" else "user", "content": m.content}
            for m in prior_msgs
            if m.sender in ("user", "assistant")
        ]

        user_msg = AIMessage(
            conversation_id=conv.id,
            customer_id=principal.user_id,
            sender="user",
            content=content,
            message_type="chat",
            language=lang,
            request_id=request_id,
            processing_status="completed",
            idempotency_key=idem,
        )
        self.db.add(user_msg)
        conv.last_message_at = datetime.now(UTC)
        if conv.title == "InsureMate Chat" and len(prior_msgs) == 0:
            conv.title = content[:60]
        await self.db.commit()
        await self.db.refresh(user_msg)

        # Execute orchestrator outside uncommitted transaction lock
        orch = AssistantOrchestrator(self.db, settings=self.settings, provider=self.provider)
        result = await orch.run_turn(
            principal=principal,
            user_message=content,
            preferred_language=lang,
            history_messages=history_window,
        )

        asst_msg = AIMessage(
            conversation_id=conv.id,
            customer_id=principal.user_id,
            sender="assistant",
            content=result.output.answer,
            message_type="chat",
            language=result.output.language,
            intent=result.output.intent,
            requires_clarification=result.output.requires_clarification,
            requires_human_support=result.output.requires_human_support,
            model_provider=result.model_provider,
            model_name=result.model_name,
            request_id=request_id,
            processing_status="fallback" if result.provider_unavailable else "completed",
            redaction_status=result.redaction_status,
        )
        self.db.add(asst_msg)
        await self.db.flush()

        saved_sources: list[AIMessageSource] = []
        for s in result.sources:
            src_row = AIMessageSource(
                message_id=asst_msg.id,
                customer_id=principal.user_id,
                source_id=s.source_id,
                source_type=s.source_type,
                source_reference=s.source_reference,
                title=s.title,
                document_version=s.document_version,
                section=s.section,
                page_number=s.page_number,
                route_url=s.route_url,
            )
            self.db.add(src_row)
            saved_sources.append(src_row)

        conv.last_message_at = datetime.now(UTC)
        conv.language = result.output.language
        await self.db.commit()
        await self.db.refresh(asst_msg)
        for sr in saved_sources:
            await self.db.refresh(sr)

        return SendMessageResponse(
            user_message=self._to_msg_response(user_msg, []),
            assistant_message=self._to_msg_response(
                asst_msg, saved_sources, suggested_actions=result.output.suggested_actions
            ),
            disclaimer=_ASSISTANT_DISCLAIMER,
        )

    async def stream_message_sse(
        self,
        principal: CurrentPrincipal,
        conversation_id: UUID,
        payload: SendMessageRequest,
        *,
        idempotency_key: str | None = None,
        request_id: str | None = None,
    ) -> AsyncIterator[str]:
        """Execute grounded turn and emit SSE events cleanly without raw exception leakage."""
        yield f"event: start\ndata: {json.dumps({'status': 'processing'})}\n\n"
        try:
            res = await self.send_message(
                principal,
                conversation_id,
                payload,
                idempotency_key=idempotency_key,
                request_id=request_id,
            )
            text = res.assistant_message.content
            step = 48
            for i in range(0, len(text), step):
                yield f"event: chunk\ndata: {json.dumps({'delta': text[i : i + step]})}\n\n"
            yield f"event: done\ndata: {res.model_dump_json()}\n\n"
        except AppError as exc:
            yield f"event: error\ndata: {json.dumps({'code': exc.code, 'message': exc.message})}\n\n"
        except Exception:
            yield f"event: error\ndata: {json.dumps({'code': 'ASSISTANT_ERROR', 'message': 'Unable to complete assistant response.'})}\n\n"

    # -----------------------------------------------------------------------
    # Feedback & Human Support Handover
    # -----------------------------------------------------------------------
    async def submit_feedback(
        self,
        principal: CurrentPrincipal,
        message_id: UUID,
        payload: SubmitFeedbackRequest,
    ) -> FeedbackResponse:
        msg = await self.repo.get_message_by_id(principal.user_id, message_id)
        if msg is None or msg.sender != "assistant":
            raise AppError("MESSAGE_NOT_FOUND", "Assistant message not found.", status.HTTP_404_NOT_FOUND)
        existing = await self.repo.get_feedback(principal.user_id, msg.id)
        if existing is not None:
            existing.rating = payload.rating
            existing.reason = payload.reason
            existing.comment = payload.comment.strip() if payload.comment else None
            await self.db.commit()
            await self.db.refresh(existing)
            return self._to_feedback_response(existing)

        fb = AIFeedback(
            conversation_id=msg.conversation_id,
            message_id=msg.id,
            customer_id=principal.user_id,
            rating=payload.rating,
            reason=payload.reason,
            comment=payload.comment.strip() if payload.comment else None,
        )
        self.db.add(fb)
        await self.db.commit()
        await self.db.refresh(fb)
        return self._to_feedback_response(fb)

    async def preview_handoff(
        self, principal: CurrentPrincipal, conversation_id: UUID
    ) -> HandoffPreviewResponse:
        conv = await self.repo.get_conversation(principal.user_id, conversation_id)
        if conv is None:
            raise AppError("CONVERSATION_NOT_FOUND", "Conversation not found.", status.HTTP_404_NOT_FOUND)
        msgs = await self.repo.list_messages(principal.user_id, conv.id, limit=6)
        user_snippets = [m.content[:140] for m in msgs if m.sender == "user"][-3:]
        summary = (
            "InsureMate AI Handover Summary:\n" + "\n".join(f"- {s}" for s in user_snippets)
            if user_snippets
            else "Customer requested human support from InsureMate AI."
        )
        return HandoffPreviewResponse(
            conversation_id=conv.id,
            proposed_category="general_inquiry",
            proposed_subject=f"Support handover: {conv.title[:100]}",
            proposed_summary=summary,
            included_references=[f"Conversation {conv.id}"],
            notice="Only this summary and your conversation reference will be shared with support. Internal fraud/staff records are never attached.",
        )

    async def confirm_handoff(
        self,
        principal: CurrentPrincipal,
        conversation_id: UUID,
        payload: HandoffConfirmRequest,
        *,
        idempotency_key: str,
    ) -> HandoffConfirmResponse:
        if not payload.consent_confirmed:
            raise AppError(
                "HANDOFF_CONSENT_REQUIRED",
                "Customer confirmation is required before creating a support ticket.",
                status.HTTP_400_BAD_REQUEST,
            )
        idem = idempotency_key.strip()
        if not idem:
            raise AppError("IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key header is required.", status.HTTP_400_BAD_REQUEST)

        existing = await self.repo.get_handoff_by_idempotency(principal.user_id, idem)
        if existing is not None:
            tkt = await ServicesService(self.db).get_support_ticket(principal, existing.support_ticket_id)
            return HandoffConfirmResponse(
                id=existing.id,
                conversation_id=existing.conversation_id,
                support_ticket_id=existing.support_ticket_id,
                ticket_reference=tkt.ticket_reference,
                ticket_status=tkt.status,
                status=existing.status,
                created_at=existing.created_at,
            )

        preview = await self.preview_handoff(principal, conversation_id)
        full_desc = preview.proposed_summary
        if payload.additional_notes:
            full_desc += f"\n\nCustomer Notes: {payload.additional_notes.strip()}"

        ticket = await ServicesService(self.db).create_support_ticket(
            principal,
            CreateSupportTicketRequest(
                category="general_inquiry",
                subject=preview.proposed_subject,
                description=full_desc,
                preferred_contact_method="in_app",
            ),
            idempotency_key=f"ai_handoff_{idem}",
        )

        handoff = AIHandoff(
            conversation_id=conversation_id,
            customer_id=principal.user_id,
            support_ticket_id=ticket.id,
            handoff_summary=full_desc,
            customer_consent_at=datetime.now(UTC),
            status="submitted",
            idempotency_key=idem,
        )
        self.db.add(handoff)
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            replay = await self.repo.get_handoff_by_idempotency(principal.user_id, idem)
            if replay is not None:
                return HandoffConfirmResponse(
                    id=replay.id,
                    conversation_id=replay.conversation_id,
                    support_ticket_id=replay.support_ticket_id,
                    ticket_reference=ticket.ticket_reference,
                    ticket_status=ticket.status,
                    status=replay.status,
                    created_at=replay.created_at,
                )
            raise
        await self.db.refresh(handoff)
        return HandoffConfirmResponse(
            id=handoff.id,
            conversation_id=handoff.conversation_id,
            support_ticket_id=ticket.id,
            ticket_reference=ticket.ticket_reference,
            ticket_status=ticket.status,
            status=handoff.status,
            created_at=handoff.created_at,
        )

    # -----------------------------------------------------------------------
    # Preferences
    # -----------------------------------------------------------------------
    async def get_preferences(self, principal: CurrentPrincipal) -> AssistantPreferencesResponse:
        pref = await self.repo.get_preferences(principal.user_id)
        return AssistantPreferencesResponse(
            preferred_language=cast(SupportedLanguage, pref.preferred_language)
            if pref
            else self.settings.insuremate_default_language,
            history_enabled=pref.history_enabled if pref else True,
            feedback_enabled=pref.feedback_enabled if pref else self.settings.insuremate_enable_feedback,
            privacy_notice="Conversations are stored to maintain chat history and support continuity. They are not used to train external models.",
        )

    async def update_preferences(
        self, principal: CurrentPrincipal, payload: UpdateAssistantPreferencesRequest
    ) -> AssistantPreferencesResponse:
        pref = await self.repo.get_preferences(principal.user_id)
        if pref is None:
            pref = AIPreference(
                customer_id=principal.user_id,
                preferred_language=payload.preferred_language or self.settings.insuremate_default_language,
                history_enabled=payload.history_enabled if payload.history_enabled is not None else True,
                feedback_enabled=payload.feedback_enabled if payload.feedback_enabled is not None else True,
            )
            self.db.add(pref)
        else:
            if payload.preferred_language is not None:
                pref.preferred_language = payload.preferred_language
            if payload.history_enabled is not None:
                pref.history_enabled = payload.history_enabled
            if payload.feedback_enabled is not None:
                pref.feedback_enabled = payload.feedback_enabled
        await self.db.commit()
        await self.db.refresh(pref)
        return await self.get_preferences(principal)

    # -----------------------------------------------------------------------
    # Mappers
    # -----------------------------------------------------------------------
    def _to_conv_summary(self, c: AIConversation) -> ConversationSummaryResponse:
        return ConversationSummaryResponse(
            id=c.id,
            title=c.title,
            language=cast(SupportedLanguage, c.language),
            status=c.status,
            created_at=c.created_at,
            updated_at=c.updated_at,
            last_message_at=c.last_message_at,
        )

    def _to_msg_response(
        self,
        m: AIMessage,
        sources: list[AIMessageSource],
        *,
        suggested_actions: list[SuggestedAction] | None = None,
    ) -> MessageItemResponse:
        return MessageItemResponse(
            id=m.id,
            conversation_id=m.conversation_id,
            sender=cast(SupportedLanguage, m.sender),  # type: ignore[arg-type]
            content=m.content,
            message_type=m.message_type,
            language=cast(SupportedLanguage, m.language),
            intent=m.intent,
            requires_clarification=m.requires_clarification,
            requires_human_support=m.requires_human_support,
            model_provider=m.model_provider,
            model_name=m.model_name,
            processing_status=m.processing_status,
            sources=[
                SourceReferenceResponse(
                    source_id=s.source_id,
                    source_type=s.source_type,
                    source_reference=s.source_reference,
                    title=s.title,
                    document_version=s.document_version,
                    section=s.section,
                    page_number=s.page_number,
                    route_url=s.route_url,
                )
                for s in sources
            ],
            suggested_actions=suggested_actions or [],
            created_at=m.created_at,
        )

    def _to_feedback_response(self, fb: AIFeedback) -> FeedbackResponse:
        return FeedbackResponse(
            id=fb.id,
            conversation_id=fb.conversation_id,
            message_id=fb.message_id,
            rating=fb.rating,
            reason=fb.reason,
            comment=fb.comment,
            created_at=fb.created_at,
        )

"""FastAPI router for Phase 8 InsureMate AI Assistant."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import CurrentPrincipal, require_roles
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
    SubmitFeedbackRequest,
    SuggestedPromptItem,
    SupportedLanguage,
    UpdateAssistantPreferencesRequest,
    UpdateConversationRequest,
)
from app.modules.assistant.service import AssistantService

router = APIRouter(prefix="/customer/assistant", tags=["Phase 8 InsureMate AI"])


@router.get("/capabilities", response_model=AssistantCapabilitiesResponse)
async def get_assistant_capabilities(
    _principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> AssistantCapabilitiesResponse:
    return await AssistantService(db).get_capabilities()


@router.get("/suggestions", response_model=list[SuggestedPromptItem])
async def get_assistant_suggestions(
    language: SupportedLanguage = Query(default="en"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[SuggestedPromptItem]:
    return await AssistantService(db).get_suggestions(principal, language=language)


@router.post("/conversations", response_model=ConversationSummaryResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: CreateConversationRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ConversationSummaryResponse:
    rate_limiter.check_and_consume(f"ai-conv:{principal.user_id}", limit=20, window_seconds=600)
    return await AssistantService(db).create_conversation(principal, payload)


@router.get("/conversations", response_model=list[ConversationSummaryResponse])
async def list_conversations(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationSummaryResponse]:
    return await AssistantService(db).list_conversations(principal)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailResponse:
    return await AssistantService(db).get_conversation(principal, conversation_id)


@router.patch("/conversations/{conversation_id}", response_model=ConversationSummaryResponse)
async def update_conversation(
    conversation_id: UUID,
    payload: UpdateConversationRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> ConversationSummaryResponse:
    return await AssistantService(db).update_conversation(principal, conversation_id, payload)


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    return await AssistantService(db).delete_conversation(principal, conversation_id)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageItemResponse])
async def list_messages(
    conversation_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> list[MessageItemResponse]:
    return await AssistantService(db).list_messages(principal, conversation_id)


@router.post("/conversations/{conversation_id}/messages", response_model=SendMessageResponse)
async def send_message(
    conversation_id: UUID,
    payload: SendMessageRequest,
    request: Request,
    stream: bool = Query(default=False),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> SendMessageResponse | StreamingResponse:
    rate_limiter.check_and_consume(f"ai-msg:{principal.user_id}", limit=30, window_seconds=600)
    req_id = getattr(request.state, "request_id", None)
    svc = AssistantService(db)
    if stream:
        return StreamingResponse(
            svc.stream_message_sse(
                principal,
                conversation_id,
                payload,
                idempotency_key=idempotency_key,
                request_id=req_id,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )
    return await svc.send_message(
        principal,
        conversation_id,
        payload,
        idempotency_key=idempotency_key,
        request_id=req_id,
    )


@router.post("/messages/{message_id}/feedback", response_model=FeedbackResponse)
async def submit_feedback(
    message_id: UUID,
    payload: SubmitFeedbackRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> FeedbackResponse:
    return await AssistantService(db).submit_feedback(principal, message_id, payload)


@router.post("/conversations/{conversation_id}/handoff/preview", response_model=HandoffPreviewResponse)
async def preview_handoff(
    conversation_id: UUID,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> HandoffPreviewResponse:
    return await AssistantService(db).preview_handoff(principal, conversation_id)


@router.post("/conversations/{conversation_id}/handoff/confirm", response_model=HandoffConfirmResponse)
async def confirm_handoff(
    conversation_id: UUID,
    payload: HandoffConfirmRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> HandoffConfirmResponse:
    return await AssistantService(db).confirm_handoff(
        principal, conversation_id, payload, idempotency_key=idempotency_key
    )


@router.get("/preferences", response_model=AssistantPreferencesResponse)
async def get_preferences(
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> AssistantPreferencesResponse:
    return await AssistantService(db).get_preferences(principal)


@router.patch("/preferences", response_model=AssistantPreferencesResponse)
async def update_preferences(
    payload: UpdateAssistantPreferencesRequest,
    principal: CurrentPrincipal = Depends(require_roles("customer")),
    db: AsyncSession = Depends(get_db),
) -> AssistantPreferencesResponse:
    return await AssistantService(db).update_preferences(principal, payload)

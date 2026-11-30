"""Pydantic schemas for Phase 8 InsureMate AI Assistant."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

SupportedLanguage = Literal["en", "ta"]
AllowedIntent = Literal[
    "policy_qa",
    "claim_status",
    "document_guidance",
    "protection_suggestion",
    "renewal_guidance",
    "general_help",
    "human_handoff",
    "out_of_scope",
]
AllowedRoute = Literal[
    "/dashboard",
    "/vehicles",
    "/policies",
    "/policies/quotes",
    "/claims",
    "/claims/new",
    "/documents",
    "/payments",
    "/repairs",
    "/garages",
    "/roadside",
    "/support",
]


class SuggestedAction(BaseModel):
    label: str = Field(max_length=80)
    route: AllowedRoute


class SourceReferenceResponse(BaseModel):
    source_id: str
    source_type: str
    source_reference: str
    title: str
    document_version: str | None = None
    section: str | None = None
    page_number: int | None = None
    route_url: str | None = None


class StructuredAssistantOutput(BaseModel):
    """Internal validated JSON contract expected from the LLM or deterministic fallback."""

    answer: str = Field(min_length=1, max_length=4000)
    language: SupportedLanguage = "en"
    intent: AllowedIntent = "general_help"
    used_source_ids: list[str] = Field(default_factory=list)
    requires_clarification: bool = False
    requires_human_support: bool = False
    suggested_actions: list[SuggestedAction] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Conversations & Messages
# ---------------------------------------------------------------------------
class CreateConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=160)
    language: SupportedLanguage | None = None


class UpdateConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=160)
    language: SupportedLanguage | None = None
    status: Literal["active", "archived"] | None = None


class ConversationSummaryResponse(BaseModel):
    id: UUID
    title: str
    language: SupportedLanguage
    status: str
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime


class MessageItemResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender: Literal["user", "assistant", "system"]
    content: str
    message_type: str
    language: SupportedLanguage
    intent: str | None = None
    requires_clarification: bool = False
    requires_human_support: bool = False
    model_provider: str | None = None
    model_name: str | None = None
    processing_status: str
    sources: list[SourceReferenceResponse] = Field(default_factory=list)
    suggested_actions: list[SuggestedAction] = Field(default_factory=list)
    created_at: datetime


class ConversationDetailResponse(ConversationSummaryResponse):
    messages: list[MessageItemResponse] = Field(default_factory=list)


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=4000)
    language: SupportedLanguage | None = None


class SendMessageResponse(BaseModel):
    user_message: MessageItemResponse
    assistant_message: MessageItemResponse
    disclaimer: str


# ---------------------------------------------------------------------------
# Feedback & Human Support Handover
# ---------------------------------------------------------------------------
FeedbackReason = Literal[
    "correct_and_useful",
    "incorrect_information",
    "did_not_answer",
    "difficult_to_understand",
    "wrong_language",
    "missing_source",
    "need_human_representative",
    "other",
]


class SubmitFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Literal["helpful", "not_helpful"]
    reason: FeedbackReason | None = None
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    message_id: UUID
    rating: str
    reason: str | None
    comment: str | None
    created_at: datetime


class HandoffPreviewResponse(BaseModel):
    conversation_id: UUID
    proposed_category: str
    proposed_subject: str
    proposed_summary: str
    included_references: list[str]
    notice: str


class HandoffConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent_confirmed: bool
    additional_notes: str | None = Field(default=None, max_length=1000)


class HandoffConfirmResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    support_ticket_id: UUID
    ticket_reference: str
    ticket_status: str
    status: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Preferences, Capabilities & Suggestions
# ---------------------------------------------------------------------------
class AssistantPreferencesResponse(BaseModel):
    preferred_language: SupportedLanguage
    history_enabled: bool
    feedback_enabled: bool
    privacy_notice: str


class UpdateAssistantPreferencesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_language: SupportedLanguage | None = None
    history_enabled: bool | None = None
    feedback_enabled: bool | None = None


class AssistantCapabilitiesResponse(BaseModel):
    enabled: bool
    provider: str
    model_name: str
    model_available: bool
    provider_healthy: bool
    streaming_enabled: bool
    feedback_enabled: bool
    supported_languages: list[str]
    disclaimer: str
    unavailable_reason: str | None = None


class SuggestedPromptItem(BaseModel):
    label: str
    prompt: str
    language: SupportedLanguage

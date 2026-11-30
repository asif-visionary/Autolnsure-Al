"""Async repository for Phase 8 InsureMate AI Assistant with strict customer ownership."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.models import (
    AIConversation,
    AIFeedback,
    AIHandoff,
    AIMessage,
    AIMessageSource,
    AIPreference,
)


class AssistantRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_conversations(self, customer_id: UUID) -> list[AIConversation]:
        stmt = (
            select(AIConversation)
            .where(AIConversation.customer_id == customer_id, AIConversation.status != "deleted")
            .order_by(desc(AIConversation.last_message_at))
            .limit(50)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_conversation(self, customer_id: UUID, conversation_id: UUID) -> AIConversation | None:
        stmt = select(AIConversation).where(
            AIConversation.id == conversation_id,
            AIConversation.customer_id == customer_id,
            AIConversation.status != "deleted",
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_messages(
        self, customer_id: UUID, conversation_id: UUID, *, limit: int = 50
    ) -> list[AIMessage]:
        stmt = (
            select(AIMessage)
            .where(
                AIMessage.conversation_id == conversation_id,
                AIMessage.customer_id == customer_id,
            )
            .order_by(AIMessage.created_at.asc())
            .limit(limit)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_message_by_id(self, customer_id: UUID, message_id: UUID) -> AIMessage | None:
        stmt = select(AIMessage).where(
            AIMessage.id == message_id,
            AIMessage.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_message_by_idempotency(
        self, customer_id: UUID, conversation_id: UUID, idempotency_key: str
    ) -> AIMessage | None:
        stmt = select(AIMessage).where(
            AIMessage.conversation_id == conversation_id,
            AIMessage.customer_id == customer_id,
            AIMessage.idempotency_key == idempotency_key,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_next_assistant_message(
        self, customer_id: UUID, conversation_id: UUID, after_created_at: object  # noqa: ARG002
    ) -> AIMessage | None:
        stmt = (
            select(AIMessage)
            .where(
                AIMessage.conversation_id == conversation_id,
                AIMessage.customer_id == customer_id,
                AIMessage.sender == "assistant",
            )
            .order_by(desc(AIMessage.created_at))
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_sources_for_messages(
        self, customer_id: UUID, message_ids: list[UUID]
    ) -> dict[UUID, list[AIMessageSource]]:
        if not message_ids:
            return {}
        stmt = select(AIMessageSource).where(
            AIMessageSource.customer_id == customer_id,
            AIMessageSource.message_id.in_(message_ids),
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        grouped: dict[UUID, list[AIMessageSource]] = {}
        for row in rows:
            grouped.setdefault(row.message_id, []).append(row)
        return grouped

    async def get_feedback(self, customer_id: UUID, message_id: UUID) -> AIFeedback | None:
        stmt = select(AIFeedback).where(
            AIFeedback.customer_id == customer_id,
            AIFeedback.message_id == message_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_handoff_by_idempotency(
        self, customer_id: UUID, idempotency_key: str
    ) -> AIHandoff | None:
        stmt = select(AIHandoff).where(
            AIHandoff.customer_id == customer_id,
            AIHandoff.idempotency_key == idempotency_key,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_preferences(self, customer_id: UUID) -> AIPreference | None:
        stmt = select(AIPreference).where(AIPreference.customer_id == customer_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

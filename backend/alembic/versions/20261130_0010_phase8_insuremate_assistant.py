"""Phase 8: InsureMate AI Assistant Conversations, Messages, Sources, Feedback, Handoffs, Preferences & Knowledge Base + RLS.

Revision ID: 20261130_0010
Revises: 20261130_0009
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0010"
down_revision: str | None = "20261130_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False, server_default="New conversation"),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("language IN ('en', 'ta')", name="ck_ai_conversations_language"),
        sa.CheckConstraint("status IN ('active', 'archived', 'deleted')", name="ck_ai_conversations_status"),
    )
    op.create_index("ix_ai_conversations_customer_status", "ai_conversations", ["customer_id", "status", "last_message_at"])

    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("message_type", sa.String(32), nullable=False, server_default="chat"),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("intent", sa.String(64), nullable=True),
        sa.Column("requires_clarification", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("requires_human_support", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("model_provider", sa.String(32), nullable=True),
        sa.Column("model_name", sa.String(64), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("processing_status", sa.String(24), nullable=False, server_default="completed"),
        sa.Column("redaction_status", sa.String(24), nullable=False, server_default="none"),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("sender IN ('user', 'assistant', 'system')", name="ck_ai_messages_sender"),
        sa.CheckConstraint("language IN ('en', 'ta')", name="ck_ai_messages_language"),
        sa.UniqueConstraint("conversation_id", "idempotency_key", name="uq_ai_messages_conv_idem"),
    )
    op.create_index("ix_ai_messages_conv_created", "ai_messages", ["conversation_id", "created_at"])

    op.create_table(
        "ai_message_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("message_id", sa.Uuid(as_uuid=True), sa.ForeignKey("ai_messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(64), nullable=False),
        sa.Column("source_type", sa.String(48), nullable=False),
        sa.Column("source_reference", sa.String(160), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("document_version", sa.String(32), nullable=True),
        sa.Column("section", sa.String(160), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("route_url", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_ai_message_sources_msg", "ai_message_sources", ["message_id"])

    op.create_table(
        "ai_feedback",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.Uuid(as_uuid=True), sa.ForeignKey("ai_messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.String(24), nullable=False),
        sa.Column("reason", sa.String(64), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("rating IN ('helpful', 'not_helpful')", name="ck_ai_feedback_rating"),
        sa.UniqueConstraint("message_id", "customer_id", name="uq_ai_feedback_msg_customer"),
    )

    op.create_table(
        "ai_handoffs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("support_ticket_id", sa.Uuid(as_uuid=True), sa.ForeignKey("support_tickets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("handoff_summary", sa.Text(), nullable=False),
        sa.Column("customer_consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "idempotency_key", name="uq_ai_handoffs_customer_idem"),
    )
    op.create_index("ix_ai_handoffs_conv", "ai_handoffs", ["conversation_id"])

    op.create_table(
        "ai_preferences",
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), primary_key=True, nullable=False),
        sa.Column("preferred_language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("history_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("feedback_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "knowledge_articles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("version", sa.String(32), nullable=False, server_default="1.0"),
        sa.Column("effective_date", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("source_authority", sa.String(128), nullable=False, server_default="AutoInsure Approved KB"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("slug", "version", name="uq_knowledge_articles_slug_ver"),
    )

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("article_id", sa.Uuid(as_uuid=True), sa.ForeignKey("knowledge_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section", sa.String(160), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("keywords_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_knowledge_chunks_article", "knowledge_chunks", ["article_id", "is_active"])

    if _is_postgres():
        for tbl in (
            "ai_conversations",
            "ai_messages",
            "ai_message_sources",
            "ai_feedback",
            "ai_handoffs",
            "ai_preferences",
        ):
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY "{tbl}_customer_select" ON {tbl}
                FOR SELECT TO authenticated
                USING (customer_id = auth.uid());
                """
            )
        for kb_tbl in ("knowledge_articles", "knowledge_chunks"):
            op.execute(f"REVOKE INSERT, UPDATE, DELETE ON {kb_tbl} FROM PUBLIC, anon, authenticated;")
            op.execute(f"GRANT SELECT ON {kb_tbl} TO authenticated;")


def downgrade() -> None:
    for tbl in (
        "knowledge_chunks",
        "knowledge_articles",
        "ai_preferences",
        "ai_handoffs",
        "ai_feedback",
        "ai_message_sources",
        "ai_messages",
        "ai_conversations",
    ):
        op.drop_table(tbl)

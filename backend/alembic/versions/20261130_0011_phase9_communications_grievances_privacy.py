"""Phase 9: Communications, Grievances, Preferences, Privacy & Account Deletion tables + PostgreSQL RLS.

Revision ID: 20261130_0011
Revises: 20261130_0010
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0011"
down_revision: str | None = "20261130_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sms_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("whatsapp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("claims_updates", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("payment_reminders", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("renewal_reminders", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("document_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("repair_roadside_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("grievance_updates", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("security_alerts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("marketing_updates", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("quiet_hours_start", sa.String(5), nullable=True),
        sa.Column("quiet_hours_end", sa.String(5), nullable=True),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", name="uq_notification_preferences_customer"),
    )

    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "notification_id",
            sa.Uuid(),
            sa.ForeignKey("notifications.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("channel", sa.String(24), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("is_critical", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("dedup_key", sa.String(128), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("why_received_reason", sa.Text(), nullable=False),
        sa.Column("source_reference_type", sa.String(48), nullable=True),
        sa.Column("source_reference_id", sa.Uuid(), nullable=True),
        sa.Column("action_url", sa.String(255), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="queued"),
        sa.Column("provider_name", sa.String(64), nullable=True),
        sa.Column("provider_message_id", sa.String(128), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "channel", "dedup_key", name="uq_notification_outbox_dedup"),
        sa.CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'whatsapp')",
            name="ck_notification_outbox_channel",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'sent', 'delivered', 'failed', 'suppressed', 'unavailable')",
            name="ck_notification_outbox_status",
        ),
    )
    op.create_index("ix_notification_outbox_customer_created", "notification_outbox", ["customer_id", "created_at"])

    op.create_table(
        "notification_delivery_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "outbox_id",
            sa.Uuid(),
            sa.ForeignKey("notification_outbox.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("channel", sa.String(24), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("provider_response_code", sa.String(64), nullable=True),
        sa.Column("provider_message_id", sa.String(128), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('attempted', 'sent', 'delivered', 'failed', 'unavailable')",
            name="ck_notification_delivery_attempts_status",
        ),
    )
    op.create_index("ix_notification_delivery_attempts_outbox", "notification_delivery_attempts", ["outbox_id", "attempt_number"])

    op.create_table(
        "notification_webhook_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("provider_event_id", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("signature_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("processed_status", sa.String(24), nullable=False, server_default="received"),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("provider_name", "provider_event_id", name="uq_notif_webhook_provider_event"),
        sa.CheckConstraint(
            "processed_status IN ('received', 'processed', 'ignored', 'failed')",
            name="ck_notif_webhook_processed_status",
        ),
    )

    op.create_table(
        "grievances",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("grievance_reference", sa.String(40), nullable=False),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("related_claim_id", sa.Uuid(), sa.ForeignKey("claims.id", ondelete="SET NULL"), nullable=True),
        sa.Column("related_policy_id", sa.Uuid(), sa.ForeignKey("policies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("related_payment_id", sa.Uuid(), sa.ForeignKey("payments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("related_ticket_id", sa.Uuid(), sa.ForeignKey("support_tickets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("priority", sa.String(24), nullable=False, server_default="normal"),
        sa.Column("escalation_level", sa.String(40), nullable=False, server_default="level_1_support"),
        sa.Column("grievance_officer_team", sa.String(80), nullable=True),
        sa.Column("external_insurer_status", sa.String(32), nullable=False, server_default="not_configured"),
        sa.Column("external_insurer_reference", sa.String(128), nullable=True),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_summary", sa.Text(), nullable=True),
        sa.Column("feedback_rating", sa.Integer(), nullable=True),
        sa.Column("feedback_comment", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("grievance_reference", name="uq_grievances_reference"),
        sa.UniqueConstraint("customer_id", "idempotency_key", name="uq_grievances_customer_idem"),
        sa.CheckConstraint(
            "status IN ('submitted', 'acknowledged', 'under_review', 'escalated', 'awaiting_customer', 'resolved', 'closed', 'reopened')",
            name="ck_grievances_status",
        ),
        sa.CheckConstraint(
            "escalation_level IN ('level_1_support', 'level_2_grievance_officer', 'level_3_principal_officer')",
            name="ck_grievances_escalation_level",
        ),
        sa.CheckConstraint(
            "external_insurer_status IN ('not_applicable', 'not_configured', 'pending_submission', 'submitted')",
            name="ck_grievances_external_status",
        ),
    )
    op.create_index("ix_grievances_customer_status", "grievances", ["customer_id", "status", "updated_at"])

    op.create_table(
        "grievance_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("grievance_id", sa.Uuid(), sa.ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=True),
        sa.Column("actor_type", sa.String(24), nullable=False),
        sa.Column("actor_reference", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_grievance_events_grievance", "grievance_events", ["grievance_id", "created_at"])

    op.create_table(
        "grievance_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("grievance_id", sa.Uuid(), sa.ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_type", sa.String(24), nullable=False),
        sa.Column("sender_reference", sa.String(128), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(24), nullable=False, server_default="customer_visible"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "visibility IN ('customer_visible', 'internal_only')",
            name="ck_grievance_messages_visibility",
        ),
    )
    op.create_index("ix_grievance_messages_grievance", "grievance_messages", ["grievance_id", "created_at"])

    op.create_table(
        "grievance_attachments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("grievance_id", sa.Uuid(), sa.ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("file_name", sa.String(200), nullable=False),
        sa.Column("mime_type", sa.String(80), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_grievance_attachments_grievance", "grievance_attachments", ["grievance_id"])

    op.create_table(
        "customer_settings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("preferred_language", sa.String(10), nullable=False, server_default="en"),
        sa.Column("text_size", sa.String(20), nullable=False, server_default="standard"),
        sa.Column("high_contrast", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reduced_motion", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("screen_reader_hints", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("date_format", sa.String(16), nullable=False, server_default="DD/MM/YYYY"),
        sa.Column("currency_display", sa.String(8), nullable=False, server_default="INR"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", name="uq_customer_settings_customer"),
        sa.CheckConstraint("preferred_language IN ('en', 'ta')", name="ck_customer_settings_language"),
        sa.CheckConstraint("text_size IN ('standard', 'large', 'extra_large')", name="ck_customer_settings_text_size"),
    )

    op.create_table(
        "privacy_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("request_reference", sa.String(40), nullable=False),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("request_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="submitted"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("hold_summary", sa.Text(), nullable=True),
        sa.Column("details_json", sa.JSON(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("request_reference", name="uq_privacy_requests_reference"),
        sa.CheckConstraint(
            "request_type IN ('data_export', 'data_correction', 'consent_withdrawal', 'account_deletion')",
            name="ck_privacy_requests_type",
        ),
        sa.CheckConstraint(
            "status IN ('submitted', 'in_review', 'on_hold', 'completed', 'cancelled', 'rejected')",
            name="ck_privacy_requests_status",
        ),
    )
    op.create_index("ix_privacy_requests_customer_type", "privacy_requests", ["customer_id", "request_type", "requested_at"])

    op.create_table(
        "deletion_holds",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "privacy_request_id",
            sa.Uuid(),
            sa.ForeignKey("privacy_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hold_type", sa.String(48), nullable=False),
        sa.Column("resource_type", sa.String(48), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("is_blocking", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_deletion_holds_request", "deletion_holds", ["privacy_request_id", "is_blocking"])

    if _is_postgres():
        customer_owned_tables = [
            "notification_preferences",
            "notification_outbox",
            "notification_delivery_attempts",
            "grievances",
            "grievance_events",
            "grievance_attachments",
            "customer_settings",
            "privacy_requests",
            "deletion_holds",
        ]
        for table in customer_owned_tables:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY {table}_customer_isolation ON {table}
                FOR ALL
                USING (customer_id = auth.uid())
                WITH CHECK (customer_id = auth.uid());
                """
            )

        # Visibility-split RLS on grievance_messages: customers never see internal_only notes
        op.execute("ALTER TABLE grievance_messages ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE grievance_messages FORCE ROW LEVEL SECURITY;")
        op.execute(
            """
            CREATE POLICY grievance_messages_customer_isolation ON grievance_messages
            FOR ALL
            USING (customer_id = auth.uid() AND visibility = 'customer_visible')
            WITH CHECK (customer_id = auth.uid() AND visibility = 'customer_visible');
            """
        )

        # Webhook events are strictly service-role / internal only (no customer access)
        op.execute("ALTER TABLE notification_webhook_events ENABLE ROW LEVEL SECURITY;")
        op.execute("ALTER TABLE notification_webhook_events FORCE ROW LEVEL SECURITY;")


def downgrade() -> None:
    for table in [
        "deletion_holds",
        "privacy_requests",
        "customer_settings",
        "grievance_attachments",
        "grievance_messages",
        "grievance_events",
        "grievances",
        "notification_webhook_events",
        "notification_delivery_attempts",
        "notification_outbox",
        "notification_preferences",
    ]:
        op.drop_table(table)

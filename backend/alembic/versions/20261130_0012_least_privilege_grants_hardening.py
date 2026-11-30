"""Harden PostgreSQL table grants (REVOKE PUBLIC/anon on Phase 7-9 & internal tables).

Revision ID: 20261130_0012
Revises: 20261130_0011
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261130_0012"
down_revision: str | None = "20261130_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


INTERNAL_ONLY_TABLES = (
    "alembic_version",
    "claim_model_versions",
    "claim_provider_events",
    "notification_webhook_events",
    "payment_webhook_events",
    "service_integration_events",
)

CUSTOMER_SCOPED_PHASE7_9_TABLES = (
    "ai_conversations",
    "ai_feedback",
    "ai_handoffs",
    "ai_message_sources",
    "ai_messages",
    "ai_preferences",
    "customer_settings",
    "deletion_holds",
    "grievance_attachments",
    "grievance_events",
    "grievance_messages",
    "grievances",
    "notification_delivery_attempts",
    "notification_outbox",
    "notification_preferences",
    "privacy_requests",
    "repair_approvals",
    "repair_estimates",
    "repair_events",
    "repair_jobs",
    "roadside_assistance_requests",
    "roadside_provider_assignments",
    "roadside_service_events",
    "support_ticket_attachments",
    "support_ticket_messages",
    "support_tickets",
    "surveyor_appointments",
    "surveyor_assignments",
    "vehicle_deliveries",
)


def upgrade() -> None:
    if not _is_postgres():
        return

    for table in INTERNAL_ONLY_TABLES:
        op.execute(f"REVOKE ALL ON TABLE {table} FROM PUBLIC, anon, authenticated;")

    for table in CUSTOMER_SCOPED_PHASE7_9_TABLES:
        op.execute(f"REVOKE ALL ON TABLE {table} FROM PUBLIC, anon, authenticated;")
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE {table} TO authenticated;")


def downgrade() -> None:
    # Intentionally preserve least-privilege revocations on downgrade; no destructive grant restoration.
    pass

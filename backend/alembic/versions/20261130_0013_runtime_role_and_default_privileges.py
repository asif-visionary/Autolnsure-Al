"""Provision least-privilege runtime role autoinsure_app and lock down future default privileges.

Revision ID: 20261130_0013
Revises: 20261130_0012
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261130_0013"
down_revision: str | None = "20261130_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


READ_ONLY_REFERENCE_TABLES = (
    "claim_model_versions",
    "garage_services",
    "garages",
    "insurer_garage_networks",
    "insurers",
    "knowledge_articles",
    "knowledge_chunks",
)

APPEND_ONLY_AUDIT_AND_EVENT_TABLES = (
    "auth_audit_events",
    "claim_events",
    "consent_records",
    "customer_activity_events",
    "grievance_events",
    "payment_audit_events",
    "repair_events",
    "roadside_service_events",
)

WEBHOOK_AND_INTEGRATION_TABLES = (
    "claim_provider_events",
    "notification_webhook_events",
    "payment_webhook_events",
    "service_integration_events",
)

CUSTOMER_TRANSACTIONAL_TABLES = (
    "ai_conversations",
    "ai_feedback",
    "ai_handoffs",
    "ai_message_sources",
    "ai_messages",
    "ai_preferences",
    "avatar_upload_sessions",
    "claim_assessments",
    "claim_correction_requests",
    "claim_damage_details",
    "claim_decisions",
    "claim_document_requirements",
    "claim_documents",
    "claim_information_requests",
    "claim_information_responses",
    "claim_prediction_explanations",
    "claim_prediction_outcomes",
    "claim_predictions",
    "claim_settlements",
    "claims",
    "customer_profiles",
    "customer_settings",
    "deletion_holds",
    "document_correction_requests",
    "document_extracted_fields",
    "document_ocr_results",
    "document_processing_jobs",
    "document_verification_results",
    "documents",
    "grievance_attachments",
    "grievance_messages",
    "grievances",
    "insurance_proposals",
    "insurance_quotes",
    "notification_delivery_attempts",
    "notification_outbox",
    "notification_preferences",
    "notifications",
    "payment_attempts",
    "payment_orders",
    "payment_receipts",
    "payments",
    "policies",
    "policy_addons",
    "policy_cancellation_requests",
    "policy_change_requests",
    "policy_coverages",
    "policy_documents",
    "policy_exclusions",
    "policy_link_requests",
    "policy_vehicle_associations",
    "premium_obligations",
    "privacy_requests",
    "refunds",
    "renewal_requests",
    "repair_approvals",
    "repair_estimates",
    "repair_jobs",
    "roadside_assistance_requests",
    "roadside_provider_assignments",
    "support_ticket_attachments",
    "support_ticket_messages",
    "support_tickets",
    "surveyor_appointments",
    "surveyor_assignments",
    "user_roles",
    "vehicle_deliveries",
    "vehicle_documents",
    "vehicle_verification_records",
    "vehicles",
)


def upgrade() -> None:
    if not _is_postgres():
        return

    # 1. Create dedicated least-privilege runtime role (NOLOGIN until operator sets password out-of-band)
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autoinsure_app') THEN
                CREATE ROLE autoinsure_app NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
            END IF;
        END $$;
        """
    )

    # 2. Prevent future tables/sequences created by postgres from inheriting excessive PUBLIC/anon/authenticated grants
    op.execute("ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;")
    op.execute("ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated;")

    # 3. Grant minimal schema & sequence usage to autoinsure_app (no CREATE on public, no alembic_version access)
    op.execute("GRANT USAGE ON SCHEMA public TO autoinsure_app;")
    op.execute(
        """
        DO $$
        BEGIN
            GRANT USAGE ON SCHEMA auth TO autoinsure_app;
        EXCEPTION WHEN insufficient_privilege THEN
            NULL;
        END $$;
        """
    )
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO autoinsure_app;")
    op.execute("REVOKE ALL ON TABLE alembic_version FROM autoinsure_app;")

    # 4. Least-privilege table grants per category
    for table in READ_ONLY_REFERENCE_TABLES:
        op.execute(f"REVOKE ALL ON TABLE {table} FROM autoinsure_app;")
        op.execute(f"GRANT SELECT ON TABLE {table} TO autoinsure_app;")

    for table in APPEND_ONLY_AUDIT_AND_EVENT_TABLES:
        op.execute(f"REVOKE ALL ON TABLE {table} FROM autoinsure_app;")
        op.execute(f"GRANT SELECT, INSERT ON TABLE {table} TO autoinsure_app;")

    for table in WEBHOOK_AND_INTEGRATION_TABLES:
        op.execute(f"REVOKE ALL ON TABLE {table} FROM autoinsure_app;")
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON TABLE {table} TO autoinsure_app;")

    for table in CUSTOMER_TRANSACTIONAL_TABLES:
        op.execute(f"REVOKE ALL ON TABLE {table} FROM autoinsure_app;")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table} TO autoinsure_app;")


def downgrade() -> None:
    if not _is_postgres():
        return
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM autoinsure_app;")
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM autoinsure_app;")
    op.execute("REVOKE USAGE ON SCHEMA public FROM autoinsure_app;")

"""Phase 7: Repair Tracking, Surveyors, Garages, Roadside Assistance & Customer Support + RLS.

Revision ID: 20261130_0009
Revises: 20261130_0008
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0009"
down_revision: str | None = "20261130_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "garages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("state", sa.String(100), nullable=False),
        sa.Column("postal_code", sa.String(20), nullable=False),
        sa.Column("country", sa.String(2), nullable=False, server_default="IN"),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("verified_phone", sa.String(32), nullable=True),
        sa.Column("opening_hours_text", sa.String(200), nullable=True),
        sa.Column("website", sa.String(255), nullable=True),
        sa.Column("garage_status", sa.String(32), nullable=False, server_default="operational"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="directory_listed"),
        sa.Column("data_source", sa.String(64), nullable=False, server_default="verified_partner_directory"),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "garage_status IN ('operational', 'temporarily_closed', 'permanently_closed', 'unknown')",
            name="ck_garages_status",
        ),
        sa.CheckConstraint(
            "verification_status IN ('directory_listed', 'business_verified', 'network_affiliated', 'rejected', 'outdated')",
            name="ck_garages_verification",
        ),
    )
    op.create_index("ix_garages_city_postal", "garages", ["city", "postal_code"])
    op.create_index("ix_garages_status_verified", "garages", ["garage_status", "verification_status"])

    op.create_table(
        "garage_services",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("garage_id", sa.Uuid(as_uuid=True), sa.ForeignKey("garages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("service_type", sa.String(64), nullable=False),
        sa.Column("vehicle_categories_json", sa.JSON(), nullable=False),
        sa.Column("availability_status", sa.String(32), nullable=False, server_default="available"),
        sa.Column("source", sa.String(64), nullable=False, server_default="verified_partner_directory"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_garage_services_garage_type", "garage_services", ["garage_id", "service_type"])

    op.create_table(
        "insurer_garage_networks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("garage_id", sa.Uuid(as_uuid=True), sa.ForeignKey("garages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("insurer_code", sa.String(64), nullable=False),
        sa.Column("insurer_name", sa.String(150), nullable=False),
        sa.Column("network_status", sa.String(32), nullable=False, server_default="pending_verification"),
        sa.Column("eligible_product_types_json", sa.JSON(), nullable=False),
        sa.Column("vehicle_categories_json", sa.JSON(), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_source", sa.String(64), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "network_status IN ('cashless_verified', 'network_affiliated', 'pending_verification', 'expired', 'revoked')",
            name="ck_insurer_garage_network_status",
        ),
    )
    op.create_index(
        "ix_insurer_garage_networks_garage_insurer",
        "insurer_garage_networks",
        ["garage_id", "insurer_code", "network_status"],
    )

    op.create_table(
        "repair_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("garage_id", sa.Uuid(as_uuid=True), sa.ForeignKey("garages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("repair_reference", sa.String(40), nullable=False),
        sa.Column("repair_status", sa.String(40), nullable=False, server_default="awaiting_garage_assignment"),
        sa.Column("delay_reason_customer", sa.Text(), nullable=True),
        sa.Column("outstanding_info_note", sa.Text(), nullable=True),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_completion_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_completion_source", sa.String(64), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("repair_reference", name="uq_repair_jobs_reference"),
    )
    op.create_index("ix_repair_jobs_customer_status", "repair_jobs", ["customer_id", "repair_status", "updated_at"])
    op.create_index("ix_repair_jobs_claim", "repair_jobs", ["claim_id"])

    op.create_table(
        "repair_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("repair_job_id", sa.Uuid(as_uuid=True), sa.ForeignKey("repair_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("customer_visible", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("actor_type", sa.String(32), nullable=False),
        sa.Column("actor_reference", sa.String(128), nullable=True),
        sa.Column("attachment_document_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("dedup_key", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_repair_events_job_created", "repair_events", ["repair_job_id", "created_at"])

    op.create_table(
        "surveyor_assignments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("surveyor_display_name", sa.String(150), nullable=False),
        sa.Column("surveyor_reference", sa.String(64), nullable=False),
        sa.Column("organization_reference", sa.String(150), nullable=True),
        sa.Column("assignment_status", sa.String(32), nullable=False, server_default="assigned"),
        sa.Column("contact_instructions", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_surveyor_assignments_claim", "surveyor_assignments", ["claim_id"])

    op.create_table(
        "surveyor_appointments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("assignment_id", sa.Uuid(as_uuid=True), sa.ForeignKey("surveyor_assignments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("location", sa.Text(), nullable=False),
        sa.Column("appointment_status", sa.String(32), nullable=False, server_default="requested"),
        sa.Column("preparation_checklist_json", sa.JSON(), nullable=False),
        sa.Column("reschedule_reference", sa.String(128), nullable=True),
        sa.Column("notes_customer", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_surveyor_appointments_customer_status", "surveyor_appointments", ["customer_id", "appointment_status", "scheduled_at"])

    op.create_table(
        "repair_estimates",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("repair_job_id", sa.Uuid(as_uuid=True), sa.ForeignKey("repair_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("estimate_reference", sa.String(64), nullable=False),
        sa.Column("estimate_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("submitted_by", sa.String(48), nullable=False),
        sa.Column("parts_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("labour_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("discount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("estimate_amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("line_items_json", sa.JSON(), nullable=False),
        sa.Column("estimate_status", sa.String(40), nullable=False, server_default="pending"),
        sa.Column("document_reference", sa.String(128), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("estimate_amount_paise >= 0", name="ck_repair_estimates_nonneg"),
    )
    op.create_index("ix_repair_estimates_job_version", "repair_estimates", ["repair_job_id", "estimate_version"])

    op.create_table(
        "repair_approvals",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("repair_job_id", sa.Uuid(as_uuid=True), sa.ForeignKey("repair_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("estimate_id", sa.Uuid(as_uuid=True), sa.ForeignKey("repair_estimates.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approval_status", sa.String(40), nullable=False, server_default="pending"),
        sa.Column("approved_scope", sa.Text(), nullable=True),
        sa.Column("approved_amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("conditions_customer", sa.Text(), nullable=True),
        sa.Column("authorization_source", sa.String(64), nullable=False),
        sa.Column("approved_by_reference", sa.String(128), nullable=True),
        sa.Column("reference_document", sa.String(128), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("approved_amount_paise >= 0", name="ck_repair_approvals_nonneg"),
    )
    op.create_index("ix_repair_approvals_job", "repair_approvals", ["repair_job_id", "approved_at"])

    op.create_table(
        "vehicle_deliveries",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("repair_job_id", sa.Uuid(as_uuid=True), sa.ForeignKey("repair_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("delivery_status", sa.String(40), nullable=False, server_default="repair_not_completed"),
        sa.Column("quality_check_status", sa.String(40), nullable=False, server_default="pending"),
        sa.Column("pickup_location", sa.Text(), nullable=True),
        sa.Column("handover_notes", sa.Text(), nullable=True),
        sa.Column("final_invoice_reference", sa.String(128), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledgement_reference", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("repair_job_id", name="uq_vehicle_deliveries_repair_job"),
    )

    op.create_table(
        "roadside_assistance_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("public_request_reference", sa.String(40), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assistance_type", sa.String(48), nullable=False),
        sa.Column("request_status", sa.String(40), nullable=False, server_default="submitted"),
        sa.Column("coverage_eligibility_status", sa.String(40), nullable=False, server_default="eligibility_unknown"),
        sa.Column("eligibility_explanation", sa.Text(), nullable=True),
        sa.Column("location_address", sa.Text(), nullable=False),
        sa.Column("latitude_approx", sa.Float(), nullable=True),
        sa.Column("longitude_approx", sa.Float(), nullable=True),
        sa.Column("contact_phone_masked", sa.String(32), nullable=True),
        sa.Column("issue_description", sa.Text(), nullable=False),
        sa.Column("vehicle_condition", sa.String(64), nullable=True),
        sa.Column("obstructing_traffic", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("public_request_reference", name="uq_roadside_public_ref"),
        sa.UniqueConstraint("customer_id", "idempotency_key", name="uq_roadside_customer_idem"),
    )
    op.create_index("ix_roadside_customer_status", "roadside_assistance_requests", ["customer_id", "request_status", "created_at"])

    op.create_table(
        "roadside_provider_assignments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("assistance_request_id", sa.Uuid(as_uuid=True), sa.ForeignKey("roadside_assistance_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_name", sa.String(120), nullable=False),
        sa.Column("assigned_resource_reference", sa.String(128), nullable=True),
        sa.Column("assignment_status", sa.String(40), nullable=False, server_default="assigned"),
        sa.Column("estimated_arrival_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_roadside_assignments_request", "roadside_provider_assignments", ["assistance_request_id"])

    op.create_table(
        "roadside_service_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("assistance_request_id", sa.Uuid(as_uuid=True), sa.ForeignKey("roadside_assistance_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("provider_event_reference", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_roadside_events_request_created", "roadside_service_events", ["assistance_request_id", "created_at"])

    op.create_table(
        "support_tickets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("ticket_reference", sa.String(40), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("preferred_contact_method", sa.String(32), nullable=False, server_default="in_app"),
        sa.Column("related_claim_id", sa.Uuid(as_uuid=True), sa.ForeignKey("claims.id", ondelete="SET NULL"), nullable=True),
        sa.Column("related_policy_id", sa.Uuid(as_uuid=True), sa.ForeignKey("policies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("related_vehicle_id", sa.Uuid(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("related_payment_id", sa.Uuid(as_uuid=True), sa.ForeignKey("payments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("priority", sa.String(24), nullable=False, server_default="normal"),
        sa.Column("assigned_team", sa.String(64), nullable=True),
        sa.Column("resolution_summary", sa.Text(), nullable=True),
        sa.Column("feedback_rating", sa.Integer(), nullable=True),
        sa.Column("feedback_comment", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("ticket_reference", name="uq_support_tickets_reference"),
        sa.UniqueConstraint("customer_id", "idempotency_key", name="uq_support_tickets_customer_idem"),
    )
    op.create_index("ix_support_tickets_customer_status", "support_tickets", ["customer_id", "status", "updated_at"])

    op.create_table(
        "support_ticket_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("ticket_id", sa.Uuid(as_uuid=True), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_type", sa.String(24), nullable=False),
        sa.Column("sender_reference", sa.String(128), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(24), nullable=False, server_default="customer_visible"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("visibility IN ('customer_visible', 'internal_only')", name="ck_support_ticket_messages_visibility"),
    )
    op.create_index("ix_support_ticket_messages_ticket", "support_ticket_messages", ["ticket_id", "created_at"])

    op.create_table(
        "support_ticket_attachments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("ticket_id", sa.Uuid(as_uuid=True), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.Uuid(as_uuid=True), sa.ForeignKey("support_ticket_messages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("document_id", sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("uploaded_by", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_support_ticket_attachments_ticket", "support_ticket_attachments", ["ticket_id"])

    op.create_table(
        "service_integration_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("external_reference", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("signature_verification_status", sa.String(24), nullable=False),
        sa.Column("processing_status", sa.String(24), nullable=False, server_default="received"),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("safe_failure_category", sa.String(64), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("provider", "external_reference", name="uq_service_integration_provider_ref"),
    )
    op.create_index("ix_service_integration_status", "service_integration_events", ["processing_status", "received_at"])

    if _is_postgres():
        customer_tables = (
            "repair_jobs",
            "repair_events",
            "surveyor_assignments",
            "surveyor_appointments",
            "repair_estimates",
            "repair_approvals",
            "vehicle_deliveries",
            "roadside_assistance_requests",
            "roadside_provider_assignments",
            "roadside_service_events",
            "support_tickets",
            "support_ticket_messages",
            "support_ticket_attachments",
        )
        for tbl in customer_tables:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            if tbl == "support_ticket_messages":
                op.execute(
                    f"""
                    CREATE POLICY "{tbl}_customer_select" ON {tbl}
                    FOR SELECT TO authenticated
                    USING (customer_id = auth.uid() AND visibility = 'customer_visible');
                    """
                )
            elif tbl == "repair_events":
                op.execute(
                    f"""
                    CREATE POLICY "{tbl}_customer_select" ON {tbl}
                    FOR SELECT TO authenticated
                    USING (customer_id = auth.uid() AND customer_visible = true);
                    """
                )
            else:
                op.execute(
                    f"""
                    CREATE POLICY "{tbl}_customer_select" ON {tbl}
                    FOR SELECT TO authenticated
                    USING (customer_id = auth.uid());
                    """
                )
        for dir_tbl in ("garages", "garage_services", "insurer_garage_networks"):
            op.execute(f"REVOKE INSERT, UPDATE, DELETE ON {dir_tbl} FROM PUBLIC, anon, authenticated;")
            op.execute(f"GRANT SELECT ON {dir_tbl} TO authenticated;")
        op.execute("REVOKE ALL ON service_integration_events FROM PUBLIC, anon, authenticated;")


def downgrade() -> None:
    for tbl in (
        "service_integration_events",
        "support_ticket_attachments",
        "support_ticket_messages",
        "support_tickets",
        "roadside_service_events",
        "roadside_provider_assignments",
        "roadside_assistance_requests",
        "vehicle_deliveries",
        "repair_approvals",
        "repair_estimates",
        "surveyor_appointments",
        "surveyor_assignments",
        "repair_events",
        "repair_jobs",
        "insurer_garage_networks",
        "garage_services",
        "garages",
    ):
        op.drop_table(tbl)

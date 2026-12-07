"""Harden RLS and least-privilege grants across operational and governance tables.

Revision ID: 20261207_0028
Revises: 20261207_0027
Create Date: 2026-12-07 16:30:00.000000
"""

from __future__ import annotations

from alembic import op

revision = "20261207_0028"
down_revision = "20261207_0027"
branch_labels = None
depends_on = None

INTERNAL_OPERATIONAL_TABLES: tuple[str, ...] = (
    # 0016 Staff Portal & RBAC
    "departments",
    "designations",
    "roles",
    "permissions",
    "role_permissions",
    "staff_profiles",
    "staff_invitations",
    "staff_tasks",
    "staff_task_events",
    "staff_internal_notes",
    "staff_notifications",
    "staff_audit_logs",
    "fraud_cases",
    "underwriting_decisions",
    "staff_copilot_runs",
    # 0017 Admin & Super Admin Governance
    "admin_announcements",
    "approval_requests",
    "configuration_versions",
    "feature_flags",
    "motor_insurance_products",
    "product_versions",
    "ai_agent_configs",
    # 0018 Staff Claim Assignments
    "staff_availability",
    "staff_assignments",
    "staff_assignment_events",
    # 0019 Motor ML Inference
    "motor_ml_model_registry",
    "motor_ml_processing_jobs",
    "motor_claim_predictions",
    "motor_fraud_assessments",
    "motor_reserve_estimates",
    "motor_ml_review_events",
    # 0020 Fraud Investigations
    "motor_fraud_investigations",
    "fraud_investigation_notes",
    "fraud_investigation_evidence",
    "fraud_investigation_events",
    "fraud_investigation_outcomes",
    # 0021 Motor Claim Officer Assessments
    "motor_claim_assessments",
    "motor_claim_assessment_reviews",
    "motor_claim_assessment_evidence",
    "motor_claim_assessment_events",
    "motor_claim_assessment_amendments",
    # 0022 Motor Claim Decisions
    "motor_claim_decisions",
    "motor_claim_decision_evidence",
    "motor_claim_decision_events",
    "motor_claim_decision_approvals",
    "insurer_decision_records",
    # 0023 Operational Exceptions & Escalation
    "operational_exception_rules",
    "operational_exceptions",
    "operational_exception_assignments",
    "operational_exception_escalations",
    "operational_exception_events",
    # 0024 SLA Monitoring & Performance
    "sla_policies",
    "sla_measurements",
    "sla_clock_events",
    "operational_bottlenecks",
    # 0025 Finance Settlement & Reconciliation
    "beneficiary_payment_destinations",
    "finance_settlement_instructions",
    "finance_payment_attempts",
    "finance_webhook_events",
    "finance_reconciliation_batches",
    "finance_reconciliation_items",
    "finance_audit_events",
    # 0026 Super Admin Governance
    "super_admin_security_incidents",
    "super_admin_maintenance_windows",
    "super_admin_platform_alerts",
    # 0027 System Notification Templates & Audit
    "system_notification_templates",
    "system_notification_audit_logs",
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in INTERNAL_OPERATIONAL_TABLES:
        stmt = f"""
            DO $$
            BEGIN
                IF to_regclass('public.{table}') IS NOT NULL THEN
                    EXECUTE 'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY';
                    EXECUTE 'REVOKE ALL ON TABLE public.{table} FROM PUBLIC';
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                        EXECUTE 'REVOKE ALL ON TABLE public.{table} FROM anon';
                    END IF;
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                        EXECUTE 'REVOKE ALL ON TABLE public.{table} FROM authenticated';
                        EXECUTE 'DROP POLICY IF EXISTS deny_direct_client_access_{table} ON public.{table}';
                        EXECUTE 'CREATE POLICY deny_direct_client_access_{table} ON public.{table} FOR ALL TO anon, authenticated USING (false) WITH CHECK (false)';
                    END IF;
                END IF;
            END $$;
            """  # noqa: S608
        op.execute(stmt)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in INTERNAL_OPERATIONAL_TABLES:
        op.execute(  # noqa: S608
            f"""
            DO $$
            BEGIN
                IF to_regclass('public.{table}') IS NOT NULL THEN
                    EXECUTE 'DROP POLICY IF EXISTS deny_direct_client_access_{table} ON public.{table}';
                END IF;
            END $$;
            """
        )

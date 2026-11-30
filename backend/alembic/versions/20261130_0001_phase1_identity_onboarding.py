"""Phase 1: customer_profiles, user_roles, consent_records, policy_link_requests, auth_audit_events + PostgreSQL RLS.

Revision ID: 20261130_0001
Revises:
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        "customer_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("first_name", sa.String(80), nullable=True),
        sa.Column("last_name", sa.String(80), nullable=True),
        sa.Column("display_name", sa.String(150), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("phone_e164", sa.String(20), nullable=True, unique=True),
        sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("address_line_1", sa.String(255), nullable=True),
        sa.Column("address_line_2", sa.String(255), nullable=True),
        sa.Column("city", sa.String(100), nullable=True),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("postal_code", sa.String(20), nullable=True),
        sa.Column("country_code", sa.String(2), nullable=False, server_default="IN"),
        sa.Column("preferred_language", sa.String(10), nullable=False, server_default="en"),
        sa.Column("avatar_path", sa.Text(), nullable=True),
        sa.Column("account_status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("mfa_enrolled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("onboarding_step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("onboarding_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sessions_revoked_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("preferred_language IN ('en', 'ta')", name="ck_customer_profiles_preferred_language"),
        sa.CheckConstraint(
            "account_status IN ('active', 'suspended', 'disabled', 'deletion_pending', 'anonymized')",
            name="ck_customer_profiles_account_status",
        ),
        sa.CheckConstraint("onboarding_step BETWEEN 1 AND 5", name="ck_customer_profiles_onboarding_step"),
    )

    op.create_table(
        "user_roles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(32), nullable=False, server_default="customer"),
        sa.Column("assigned_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_user_roles_user_id"),
        sa.CheckConstraint(
            "role IN ('customer', 'claims_officer', 'fraud_investigator', 'finance_manager', 'admin')",
            name="ck_user_roles_role",
        ),
    )

    op.create_table(
        "consent_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("consent_type", sa.String(64), nullable=False),
        sa.Column("consent_version", sa.String(32), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("collection_context", sa.String(64), nullable=False, server_default="onboarding"),
        sa.Column("ip_hash", sa.String(64), nullable=True),
        sa.CheckConstraint(
            "consent_type IN ('terms_of_service', 'privacy_policy', 'email_marketing', 'sms_alerts', 'whatsapp_alerts', 'ai_assistant_data')",
            name="ck_consent_records_type",
        ),
    )
    op.create_index("ix_consent_records_user_type", "consent_records", ["user_id", "consent_type", "granted_at"])

    op.create_table(
        "policy_link_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(120), nullable=False),
        sa.Column("secure_policy_reference_hash", sa.String(64), nullable=False),
        sa.Column("encrypted_policy_reference", sa.Text(), nullable=False),
        sa.Column("policy_number_masked", sa.String(32), nullable=False),
        sa.Column("vehicle_registration_normalized", sa.String(20), nullable=False),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="pending_verification"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_category", sa.String(64), nullable=True),
        sa.Column("provider_summary_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "verification_status IN ('pending_verification', 'verified', 'rejected', 'conflict', 'provider_unavailable', 'manual_review_required')",
            name="ck_policy_link_requests_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_policy_link_requests_attempts"),
    )
    op.create_index("ix_policy_link_requests_user_created", "policy_link_requests", ["user_id", "requested_at"])
    op.create_index("ix_policy_link_requests_ref_hash", "policy_link_requests", ["secure_policy_reference_hash"])
    op.create_index(
        "uq_policy_link_verified_ref",
        "policy_link_requests",
        ["secure_policy_reference_hash"],
        unique=True,
        sqlite_where=sa.text("verification_status = 'verified'"),
        postgresql_where=sa.text("verification_status = 'verified'"),
    )

    op.create_table(
        "auth_audit_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(32), nullable=True),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("outcome", sa.String(24), nullable=False, server_default="success"),
        sa.Column("ip_hash", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(512), nullable=True),
        sa.Column("safe_metadata", sa.JSON(), nullable=True),
        sa.CheckConstraint("outcome IN ('success', 'failure', 'blocked')", name="ck_auth_audit_events_outcome"),
    )
    op.create_index("ix_auth_audit_events_user_time", "auth_audit_events", ["user_id", "event_time"])

    if _is_postgres():
        _upgrade_postgres_rls()


def _upgrade_postgres_rls() -> None:
    # Ensure Supabase-compatible roles and auth.uid() helper exist in standalone Postgres as well
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                CREATE ROLE anon NOLOGIN;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                CREATE ROLE authenticated NOLOGIN;
            END IF;
            IF to_regprocedure('auth.uid()') IS NULL THEN
                CREATE SCHEMA IF NOT EXISTS auth;
                CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid
                LANGUAGE sql STABLE
                AS $fn$
                    SELECT COALESCE(
                        NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid,
                        (NULLIF(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')::uuid,
                        NULLIF(current_setting('app.current_user_id', true), '')::uuid
                    );
                $fn$;
            END IF;
        END $$;
        """
    )

    # Enable Row Level Security on all customer-owned tables
    for table in (
        "customer_profiles",
        "user_roles",
        "consent_records",
        "policy_link_requests",
        "auth_audit_events",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC, anon;")

    # Least-privilege table/column grants for authenticated role (defense-in-depth if PostgREST is enabled)
    op.execute(
        """
        GRANT USAGE ON SCHEMA public TO authenticated;
        DO $$
        BEGIN
            GRANT USAGE ON SCHEMA auth TO authenticated;
        EXCEPTION WHEN insufficient_privilege THEN
            NULL;
        END $$;

        GRANT SELECT ON customer_profiles TO authenticated;
        GRANT UPDATE (
            first_name, last_name, display_name, date_of_birth,
            address_line_1, address_line_2, city, state, postal_code,
            country_code, preferred_language, avatar_path, onboarding_step
        ) ON customer_profiles TO authenticated;

        CREATE POLICY customer_profiles_select_own ON customer_profiles
            FOR SELECT TO authenticated
            USING (id = auth.uid());

        CREATE POLICY customer_profiles_update_own ON customer_profiles
            FOR UPDATE TO authenticated
            USING (id = auth.uid() AND account_status = 'active')
            WITH CHECK (id = auth.uid() AND account_status = 'active');

        -- user_roles: read own role only; NEVER allow authenticated customer writes
        GRANT SELECT ON user_roles TO authenticated;
        CREATE POLICY user_roles_select_own ON user_roles
            FOR SELECT TO authenticated
            USING (user_id = auth.uid());

        -- consent_records: append-only per customer
        GRANT SELECT, INSERT ON consent_records TO authenticated;
        CREATE POLICY consent_records_select_own ON consent_records
            FOR SELECT TO authenticated
            USING (user_id = auth.uid());
        CREATE POLICY consent_records_insert_own ON consent_records
            FOR INSERT TO authenticated
            WITH CHECK (user_id = auth.uid());

        -- policy_link_requests: customer can view own requests; verified status cannot be self-written
        GRANT SELECT ON policy_link_requests TO authenticated;
        CREATE POLICY policy_link_requests_select_own ON policy_link_requests
            FOR SELECT TO authenticated
            USING (user_id = auth.uid());

        -- auth_audit_events: customer can read own non-internal audit events; zero direct writes
        GRANT SELECT ON auth_audit_events TO authenticated;
        CREATE POLICY auth_audit_events_select_own ON auth_audit_events
            FOR SELECT TO authenticated
            USING (user_id = auth.uid() AND event_type NOT LIKE 'internal.%');
        """
    )


def downgrade() -> None:
    if _is_postgres():
        for table in (
            "auth_audit_events",
            "policy_link_requests",
            "consent_records",
            "user_roles",
            "customer_profiles",
        ):
            op.execute(f"DROP POLICY IF EXISTS {table}_select_own ON {table};")
        op.execute("DROP POLICY IF EXISTS customer_profiles_update_own ON customer_profiles;")
        op.execute("DROP POLICY IF EXISTS consent_records_insert_own ON consent_records;")

    op.drop_index("ix_auth_audit_events_user_time", table_name="auth_audit_events")
    op.drop_table("auth_audit_events")
    op.drop_index("uq_policy_link_verified_ref", table_name="policy_link_requests")
    op.drop_index("ix_policy_link_requests_ref_hash", table_name="policy_link_requests")
    op.drop_index("ix_policy_link_requests_user_created", table_name="policy_link_requests")
    op.drop_table("policy_link_requests")
    op.drop_index("ix_consent_records_user_type", table_name="consent_records")
    op.drop_table("consent_records")
    op.drop_table("user_roles")
    op.drop_table("customer_profiles")

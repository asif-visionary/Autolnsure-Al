"""Align PostgreSQL RLS, default privileges, and internal webhook table grants for pgTAP.

Revision ID: 20261207_0029
Revises: 20261207_0028
Create Date: 2026-12-07 18:45:00.000000
"""

from __future__ import annotations

from alembic import op

revision = "20261207_0029"
down_revision = "20261207_0028"
branch_labels = None
depends_on = None

REFERENCE_CATALOG_TABLES: tuple[str, ...] = (
    "insurers",
    "garages",
    "garage_services",
    "insurer_garage_networks",
    "knowledge_articles",
    "knowledge_chunks",
)

INTERNAL_RESTRICTED_TABLES: tuple[str, ...] = (
    "alembic_version",
    "claim_model_versions",
    "claim_provider_events",
    "notification_webhook_events",
    "payment_webhook_events",
    "service_integration_events",
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    # 1. Revoke global AND schema-level default table/sequence privileges for PUBLIC, anon, authenticated
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE postgres REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE postgres REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated;"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated;"
    )

    # 2. Enable RLS on reference/catalogue tables & scope read access to authenticated/runtime roles
    for table in REFERENCE_CATALOG_TABLES:
        stmt = f"""
            DO $$
            BEGIN
                IF to_regclass('public.{table}') IS NOT NULL THEN
                    EXECUTE 'ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY';
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                        EXECUTE 'DROP POLICY IF EXISTS {table}_scoped_read ON public.{table}';
                        EXECUTE 'CREATE POLICY {table}_scoped_read ON public.{table} FOR SELECT TO authenticated USING (auth.uid() IS NOT NULL)';
                    END IF;
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autoinsure_app') THEN
                        EXECUTE 'DROP POLICY IF EXISTS {table}_runtime_read ON public.{table}';
                        EXECUTE 'CREATE POLICY {table}_runtime_read ON public.{table} FOR SELECT TO autoinsure_app USING (current_user = ''autoinsure_app'')';
                    END IF;
                END IF;
            END $$;
            """  # noqa: S608
        op.execute(stmt)

    # 3. Enable RLS and revoke all client/runtime privileges on internal webhook & migration tables
    for table in INTERNAL_RESTRICTED_TABLES:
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
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autoinsure_app') THEN
                        EXECUTE 'REVOKE ALL ON TABLE public.{table} FROM autoinsure_app';
                    END IF;
                END IF;
            END $$;
            """  # noqa: S608
        op.execute(stmt)

    # 4. Enforce least-privilege authenticated grants on Phase 1 identity/audit tables (0001 only revoked PUBLIC, anon)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                IF to_regclass('public.user_roles') IS NOT NULL THEN
                    EXECUTE 'REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.user_roles FROM authenticated';
                END IF;
                IF to_regclass('public.auth_audit_events') IS NOT NULL THEN
                    EXECUTE 'REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.auth_audit_events FROM authenticated';
                END IF;
                IF to_regclass('public.customer_profiles') IS NOT NULL THEN
                    EXECUTE 'REVOKE INSERT, DELETE, TRUNCATE ON TABLE public.customer_profiles FROM authenticated';
                END IF;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    # Intentionally preserve least-privilege revocations and RLS enablement on downgrade (fail-closed).
    for table in REFERENCE_CATALOG_TABLES:
        stmt = f"""
            DO $$
            BEGIN
                IF to_regclass('public.{table}') IS NOT NULL THEN
                    EXECUTE 'DROP POLICY IF EXISTS {table}_scoped_read ON public.{table}';
                    EXECUTE 'DROP POLICY IF EXISTS {table}_runtime_read ON public.{table}';
                END IF;
            END $$;
            """  # noqa: S608
        op.execute(stmt)

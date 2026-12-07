"""Restore least-privilege runtime-role access (SELECT, INSERT, UPDATE) on internal app tables.

Revision ID: 20261207_0030
Revises: 20261207_0029
Create Date: 2026-12-07 18:55:00.000000
"""

from __future__ import annotations

from alembic import op

revision = "20261207_0030"
down_revision = "20261207_0029"
branch_labels = None
depends_on = None

RUNTIME_INTERNAL_APP_TABLES: tuple[str, ...] = (
    "claim_model_versions",
    "claim_provider_events",
    "notification_webhook_events",
    "payment_webhook_events",
    "service_integration_events",
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    # 1. Keep alembic_version strictly inaccessible to client & runtime roles; allow postgres to SET ROLE autoinsure_app
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autoinsure_app') THEN
                BEGIN
                    EXECUTE 'GRANT autoinsure_app TO postgres';
                EXCEPTION WHEN insufficient_privilege THEN
                    NULL;
                END;
            END IF;
            IF to_regclass('public.alembic_version') IS NOT NULL THEN
                EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM PUBLIC';
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                    EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM anon';
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                    EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM authenticated';
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autoinsure_app') THEN
                    EXECUTE 'REVOKE ALL ON TABLE public.alembic_version FROM autoinsure_app';
                END IF;
            END IF;
        END $$;
        """
    )

    # 2. Grant least-privilege SELECT, INSERT, UPDATE (no DELETE/TRUNCATE) + RLS policy to autoinsure_app
    for table in RUNTIME_INTERNAL_APP_TABLES:
        stmt = f"""
            DO $$
            BEGIN
                IF to_regclass('public.{table}') IS NOT NULL AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autoinsure_app') THEN
                    EXECUTE 'REVOKE ALL ON TABLE public.{table} FROM autoinsure_app';
                    EXECUTE 'GRANT SELECT, INSERT, UPDATE ON TABLE public.{table} TO autoinsure_app';
                    EXECUTE 'DROP POLICY IF EXISTS {table}_runtime_access ON public.{table}';
                    EXECUTE 'CREATE POLICY {table}_runtime_access ON public.{table} FOR ALL TO autoinsure_app USING (current_user = ''autoinsure_app'') WITH CHECK (current_user = ''autoinsure_app'')';
                END IF;
            END $$;
            """  # noqa: S608
        op.execute(stmt)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    for table in RUNTIME_INTERNAL_APP_TABLES:
        stmt = f"""
            DO $$
            BEGIN
                IF to_regclass('public.{table}') IS NOT NULL AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autoinsure_app') THEN
                    EXECUTE 'DROP POLICY IF EXISTS {table}_runtime_access ON public.{table}';
                    EXECUTE 'REVOKE ALL ON TABLE public.{table} FROM autoinsure_app';
                END IF;
            END $$;
            """  # noqa: S608
        op.execute(stmt)

"""Phase 2: vehicles, policies, claims, customer_activity_events, notifications, avatar_upload_sessions + RLS.

Revision ID: 20261130_0002
Revises: 20261130_0001
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261130_0002"
down_revision: str | None = "20261130_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    # Extend customer_profiles with non-sensitive avatar metadata
    op.add_column("customer_profiles", sa.Column("avatar_mime_type", sa.String(64), nullable=True))
    op.add_column("customer_profiles", sa.Column("avatar_size_bytes", sa.Integer(), nullable=True))
    op.add_column(
        "customer_profiles", sa.Column("avatar_updated_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.create_table(
        "vehicles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "customer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("registration_number", sa.String(20), nullable=False),
        sa.Column("make", sa.String(80), nullable=False),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("variant", sa.String(80), nullable=True),
        sa.Column("manufacturing_year", sa.SmallInteger(), nullable=False),
        sa.Column("fuel_type", sa.String(32), nullable=False, server_default="petrol"),
        sa.Column("vehicle_category", sa.String(32), nullable=False, server_default="private_car"),
        sa.Column("usage_type", sa.String(24), nullable=False, server_default="private"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="unverified"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "fuel_type IN ('petrol', 'diesel', 'cng', 'ev', 'hybrid')",
            name="ck_vehicles_fuel_type",
        ),
        sa.CheckConstraint(
            "vehicle_category IN ('two_wheeler', 'private_car', 'commercial_ltv', 'commercial_htv')",
            name="ck_vehicles_category",
        ),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'ocr_matched', 'partner_verified', 'mismatch_flagged', 'archived')",
            name="ck_vehicles_verification_status",
        ),
    )
    op.create_index("ix_vehicles_customer_active", "vehicles", ["customer_id", "deleted_at", "created_at"])
    op.create_index(
        "uq_vehicles_active_reg",
        "vehicles",
        ["registration_number"],
        unique=True,
        sqlite_where=sa.text("deleted_at IS NULL"),
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "customer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "vehicle_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("policy_number", sa.String(64), nullable=False),
        sa.Column("insurer_code", sa.String(64), nullable=False),
        sa.Column("insurer_name", sa.String(150), nullable=False),
        sa.Column("policy_type", sa.String(32), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="unverified_manual"),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending_verification"),
        sa.Column("idv_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("premium_amount_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("coverage_summary_json", sa.JSON(), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_policy_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("renewal_status", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("insurer_code", "policy_number", name="uq_policies_insurer_policy_no"),
        sa.CheckConstraint(
            "policy_type IN ('comprehensive', 'third_party', 'standalone_od')",
            name="ck_policies_type",
        ),
        sa.CheckConstraint(
            "source_type IN ('verified_existing', 'partner_live', 'demonstration_sandbox', 'unverified_manual')",
            name="ck_policies_source_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending_verification', 'active', 'expiring_soon', 'expired', 'cancelled', 'suspended', 'lapsed')",
            name="ck_policies_status",
        ),
    )
    op.create_index(
        "ix_policies_customer_status_expiry", "policies", ["customer_id", "status", "effective_to"]
    )

    op.create_table(
        "claims",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_number", sa.String(32), nullable=False),
        sa.Column(
            "customer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "policy_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("policies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "vehicle_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("internal_status", sa.String(40), nullable=False, server_default="submitted"),
        sa.Column("customer_status", sa.String(40), nullable=False, server_default="submitted"),
        sa.Column("accident_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accident_type", sa.String(48), nullable=False, server_default="collision"),
        sa.Column("fraud_review_flagged", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("claim_number", name="uq_claims_claim_number"),
    )
    op.create_index("ix_claims_customer_status", "claims", ["customer_id", "customer_status", "created_at"])

    op.create_table(
        "customer_activity_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "customer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("related_resource_type", sa.String(48), nullable=True),
        sa.Column("related_resource_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("dedup_key", sa.String(128), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_activity_events_customer_time",
        "customer_activity_events",
        ["customer_id", "occurred_at", "id"],
    )
    op.create_index(
        "uq_activity_events_customer_dedup",
        "customer_activity_events",
        ["customer_id", "dedup_key"],
        unique=True,
        sqlite_where=sa.text("dedup_key IS NOT NULL"),
        postgresql_where=sa.text("dedup_key IS NOT NULL"),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "customer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("channel", sa.String(24), nullable=False, server_default="in_app"),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("dedup_key", sa.String(128), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("action_url", sa.String(255), nullable=True),
        sa.Column("delivery_status", sa.String(32), nullable=False, server_default="delivered"),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "channel", "dedup_key", name="uq_notifications_dedup"),
        sa.CheckConstraint(
            "channel IN ('in_app', 'email', 'sms', 'whatsapp')",
            name="ck_notifications_channel",
        ),
    )
    op.create_index(
        "ix_notifications_customer_read_created",
        "notifications",
        ["customer_id", "read_at", "created_at"],
    )

    op.create_table(
        "avatar_upload_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "customer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("customer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("object_key", sa.Text(), nullable=False, unique=True),
        sa.Column("declared_mime_type", sa.String(64), nullable=False),
        sa.Column("expected_size_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="upload_pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('upload_pending', 'verified', 'replaced', 'removed', 'expired', 'failed')",
            name="ck_avatar_upload_sessions_status",
        ),
    )
    op.create_index(
        "ix_avatar_uploads_customer_status",
        "avatar_upload_sessions",
        ["customer_id", "status", "expires_at"],
    )

    if _is_postgres():
        op.execute(
            """
            ALTER TABLE vehicles ENABLE ROW LEVEL SECURITY;
            ALTER TABLE policies ENABLE ROW LEVEL SECURITY;
            ALTER TABLE claims ENABLE ROW LEVEL SECURITY;
            ALTER TABLE customer_activity_events ENABLE ROW LEVEL SECURITY;
            ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
            ALTER TABLE avatar_upload_sessions ENABLE ROW LEVEL SECURITY;

            REVOKE ALL ON vehicles, policies, claims, customer_activity_events, notifications, avatar_upload_sessions
                FROM PUBLIC, anon, authenticated;

            GRANT SELECT ON vehicles, policies, customer_activity_events, avatar_upload_sessions TO authenticated;
            -- Strict column-level projection: never allow authenticated role to read fraud_review_flagged or internal_status
            GRANT SELECT (
                id, claim_number, customer_id, policy_id, vehicle_id,
                customer_status, accident_at, accident_type, submitted_at, created_at, updated_at
            ) ON claims TO authenticated;
            GRANT SELECT, UPDATE (read_at) ON notifications TO authenticated;

            CREATE POLICY vehicles_select_own ON vehicles
                FOR SELECT TO authenticated
                USING (customer_id = auth.uid() AND deleted_at IS NULL);

            CREATE POLICY policies_select_own ON policies
                FOR SELECT TO authenticated
                USING (customer_id = auth.uid());

            CREATE POLICY claims_select_own ON claims
                FOR SELECT TO authenticated
                USING (customer_id = auth.uid());

            CREATE POLICY customer_activity_events_select_own ON customer_activity_events
                FOR SELECT TO authenticated
                USING (customer_id = auth.uid());

            CREATE POLICY notifications_select_own ON notifications
                FOR SELECT TO authenticated
                USING (customer_id = auth.uid() AND channel = 'in_app');

            CREATE POLICY notifications_update_own ON notifications
                FOR UPDATE TO authenticated
                USING (customer_id = auth.uid() AND channel = 'in_app')
                WITH CHECK (customer_id = auth.uid() AND channel = 'in_app');

            CREATE POLICY avatar_upload_sessions_select_own ON avatar_upload_sessions
                FOR SELECT TO authenticated
                USING (customer_id = auth.uid());

            -- Private Supabase Storage bucket + prefix isolation when Supabase storage schema is present
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'storage' AND table_name = 'objects'
                ) THEN
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_schema = 'storage' AND table_name = 'buckets'
                    ) THEN
                        INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
                        VALUES (
                            'customer-avatars',
                            'customer-avatars',
                            false,
                            2097152,
                            ARRAY['image/jpeg', 'image/png', 'image/webp']
                        )
                        ON CONFLICT (id) DO NOTHING;
                    END IF;

                    EXECUTE 'DROP POLICY IF EXISTS customer_avatars_select_own ON storage.objects';
                    EXECUTE 'DROP POLICY IF EXISTS customer_avatars_insert_own ON storage.objects';
                    EXECUTE 'DROP POLICY IF EXISTS customer_avatars_delete_own ON storage.objects';

                    EXECUTE $p$
                        CREATE POLICY customer_avatars_select_own ON storage.objects
                        FOR SELECT TO authenticated
                        USING (
                            bucket_id = 'customer-avatars'
                            AND (storage.foldername(name))[1] = auth.uid()::text
                        )
                    $p$;

                    EXECUTE $p$
                        CREATE POLICY customer_avatars_insert_own ON storage.objects
                        FOR INSERT TO authenticated
                        WITH CHECK (
                            bucket_id = 'customer-avatars'
                            AND (storage.foldername(name))[1] = auth.uid()::text
                        )
                    $p$;

                    EXECUTE $p$
                        CREATE POLICY customer_avatars_delete_own ON storage.objects
                        FOR DELETE TO authenticated
                        USING (
                            bucket_id = 'customer-avatars'
                            AND (storage.foldername(name))[1] = auth.uid()::text
                        )
                    $p$;
                END IF;
            EXCEPTION WHEN insufficient_privilege THEN
                NULL;
            END $$;
            """
        )


def downgrade() -> None:
    if _is_postgres():
        for table in (
            "avatar_upload_sessions",
            "notifications",
            "customer_activity_events",
            "claims",
            "policies",
            "vehicles",
        ):
            op.execute(f"DROP POLICY IF EXISTS {table}_select_own ON {table};")
        op.execute("DROP POLICY IF EXISTS notifications_update_own ON notifications;")
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'storage' AND table_name = 'objects'
                ) THEN
                    EXECUTE 'DROP POLICY IF EXISTS customer_avatars_select_own ON storage.objects';
                    EXECUTE 'DROP POLICY IF EXISTS customer_avatars_insert_own ON storage.objects';
                    EXECUTE 'DROP POLICY IF EXISTS customer_avatars_delete_own ON storage.objects';
                END IF;
            EXCEPTION WHEN insufficient_privilege THEN
                NULL;
            END $$;
            """
        )

    op.drop_index("ix_avatar_uploads_customer_status", table_name="avatar_upload_sessions")
    op.drop_table("avatar_upload_sessions")
    op.drop_index("ix_notifications_customer_read_created", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("uq_activity_events_customer_dedup", table_name="customer_activity_events")
    op.drop_index("ix_activity_events_customer_time", table_name="customer_activity_events")
    op.drop_table("customer_activity_events")
    op.drop_index("ix_claims_customer_status", table_name="claims")
    op.drop_table("claims")
    op.drop_index("ix_policies_customer_status_expiry", table_name="policies")
    op.drop_table("policies")
    op.drop_index("uq_vehicles_active_reg", table_name="vehicles")
    op.drop_index("ix_vehicles_customer_active", table_name="vehicles")
    op.drop_table("vehicles")

    with op.batch_alter_table("customer_profiles") as batch_op:
        batch_op.drop_column("avatar_updated_at")
        batch_op.drop_column("avatar_size_bytes")
        batch_op.drop_column("avatar_mime_type")

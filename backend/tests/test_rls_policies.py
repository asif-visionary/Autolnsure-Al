"""Row Level Security (RLS) verification tests (Migration SQL assertions + live Postgres RLS runner)."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "20261130_0001_phase1_identity_onboarding.py"
)
MIGRATION_P2_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "20261130_0002_phase2_dashboard_profile_avatar.py"
)
MIGRATION_P3_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "20261130_0003_phase3_vehicles_and_policies.py"
)
MIGRATION_P4_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "20261130_0005_phase4_claims_system.py"
)
MIGRATION_P5_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "20261130_0007_phase5_documents_and_ml.py"
)


def test_rls_migration_enforces_least_privilege_for_all_phase1_tables() -> None:
    sql_source = MIGRATION_PATH.read_text(encoding="utf-8")
    for table in (
        "customer_profiles",
        "user_roles",
        "consent_records",
        "policy_link_requests",
        "auth_audit_events",
    ):
        assert f'"{table}"' in sql_source
    assert "ENABLE ROW LEVEL SECURITY;" in sql_source
    assert "REVOKE ALL ON {table} FROM PUBLIC, anon;" in sql_source

    # Confirm user_roles never grants INSERT/UPDATE/DELETE to authenticated
    assert "GRANT SELECT ON user_roles TO authenticated;" in sql_source
    assert "GRANT INSERT ON user_roles" not in sql_source
    assert "GRANT UPDATE ON user_roles" not in sql_source
    assert "GRANT DELETE ON user_roles" not in sql_source

    # Confirm internal audit events are excluded from customer RLS policy
    assert "event_type NOT LIKE 'internal.%'" in sql_source


def test_phase2_rls_and_storage_migration_least_privilege() -> None:
    sql_source = MIGRATION_P2_PATH.read_text(encoding="utf-8")
    for table in (
        "vehicles",
        "policies",
        "claims",
        "customer_activity_events",
        "notifications",
        "avatar_upload_sessions",
    ):
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" in sql_source
        assert f"CREATE POLICY {table}_select_own ON {table}" in sql_source

    # Confirm fraud_review_flagged & internal_status are NOT selectable by authenticated role on claims
    claims_grant_idx = sql_source.index("ON claims TO authenticated;")
    claims_grant_block = sql_source[claims_grant_idx - 220 : claims_grant_idx]
    assert "fraud_review_flagged" not in claims_grant_block
    assert "internal_status" not in claims_grant_block

    # Confirm private storage bucket & auth.uid() folder isolation are declared
    assert "customer-avatars" in sql_source
    assert "(storage.foldername(name))[1] = auth.uid()::text" in sql_source


def test_phase3_rls_storage_and_vehicle_identifier_column_locks() -> None:
    sql_source = MIGRATION_P3_PATH.read_text(encoding="utf-8")
    assert 'op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")' in sql_source
    assert 'op.execute(f"REVOKE ALL ON {tbl} FROM PUBLIC, anon, authenticated;")' in sql_source
    assert 'f"CREATE POLICY {tbl}_select_own ON {tbl} "' in sql_source
    assert "USING (customer_id = auth.uid());" in sql_source
    for table in (
        "vehicle_documents",
        "vehicle_verification_records",
        "policy_coverages",
        "policy_addons",
        "policy_exclusions",
        "policy_documents",
        "policy_vehicle_associations",
        "renewal_requests",
        "policy_change_requests",
        "policy_cancellation_requests",
        "insurance_quotes",
        "insurance_proposals",
    ):
        assert f'"{table}"' in sql_source

    # Confirm encrypted VIN/chassis/engine columns are omitted from authenticated vehicle SELECT grant
    veh_grant_start = sql_source.index("REVOKE ALL ON vehicles FROM authenticated;")
    veh_grant_block = sql_source[veh_grant_start : veh_grant_start + 550]
    assert "vin_encrypted" not in veh_grant_block
    assert "chassis_encrypted" not in veh_grant_block
    assert "engine_encrypted" not in veh_grant_block
    assert "customer-documents" in sql_source
    assert "(storage.foldername(name))[1] = auth.uid()::text" in sql_source


def test_phase4_claims_rls_and_column_restrictions() -> None:
    sql_source = MIGRATION_P4_PATH.read_text(encoding="utf-8")
    assert 'op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")' in sql_source
    assert 'op.execute(f"REVOKE ALL ON {tbl} FROM PUBLIC, anon, authenticated;")' in sql_source
    assert 'f"CREATE POLICY {tbl}_select_own ON {tbl} "' in sql_source
    assert "USING (customer_id = auth.uid());" in sql_source
    for table in (
        "claim_damage_details",
        "claim_documents",
        "claim_events",
        "claim_information_requests",
        "claim_information_responses",
        "claim_assessments",
        "claim_decisions",
        "claim_settlements",
        "claim_correction_requests",
    ):
        assert f'"{table}"' in sql_source
    assert "REVOKE ALL ON claim_provider_events FROM PUBLIC, anon, authenticated;" in sql_source

    claims_grant_start = sql_source.index("REVOKE ALL ON claims FROM authenticated;")
    claims_grant_block = sql_source[claims_grant_start : claims_grant_start + 700]
    assert "internal_status" not in claims_grant_block
    assert "fraud_review_flagged" not in claims_grant_block


def test_phase5_documents_and_ml_rls() -> None:
    sql_text = MIGRATION_P5_PATH.read_text(encoding="utf-8")
    for tbl in (
        "documents",
        "document_processing_jobs",
        "document_ocr_results",
        "document_extracted_fields",
        "document_verification_results",
        "document_correction_requests",
        "claim_document_requirements",
        "claim_predictions",
        "claim_prediction_explanations",
        "claim_prediction_outcomes",
    ):
        assert f'"{tbl}"' in sql_text
    assert "REVOKE ALL ON claim_model_versions FROM PUBLIC, anon, authenticated;" in sql_text
    assert "customer_id = auth.uid()" in sql_text


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL not set; skipping live PostgreSQL RLS execution suite.",
)
async def test_live_postgres_rls_policies() -> None:
    """Executes real PostgreSQL RLS checks when TEST_DATABASE_URL (PostgreSQL) is configured."""
    db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(db_url, future=True)

    customer_a = str(uuid4())
    customer_b = str(uuid4())

    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO customer_profiles (id, display_name) VALUES (:a, 'Cust A'), (:b, 'Cust B')"),
            {"a": customer_a, "b": customer_b},
        )
        await conn.execute(
            text("INSERT INTO user_roles (id, user_id, role) VALUES (gen_random_uuid(), :a, 'customer'), (gen_random_uuid(), :b, 'customer')"),
            {"a": customer_a, "b": customer_b},
        )
        await conn.execute(
            text("INSERT INTO auth_audit_events (id, user_id, event_type, outcome) VALUES (gen_random_uuid(), :a, 'internal.role_assigned', 'success'), (gen_random_uuid(), :a, 'auth.session_synced', 'success')"),
            {"a": customer_a},
        )

        # 1. Anonymous user cannot read customer_profiles
        await conn.execute(text("SET LOCAL ROLE anon"))
        await conn.execute(text("SAVEPOINT sp_anon"))
        with pytest.raises(SQLAlchemyError):
            await conn.execute(text("SELECT * FROM customer_profiles"))
        await conn.execute(text("ROLLBACK TO SAVEPOINT sp_anon"))
        await conn.execute(text("RESET ROLE"))

        # 2. Customer A authenticated can read only Customer A, never B
        await conn.execute(text("SET LOCAL ROLE authenticated"))
        await conn.execute(text("SELECT set_config('request.jwt.claim.sub', :a, true)"), {"a": customer_a})
        rows = (await conn.execute(text("SELECT id::text FROM customer_profiles"))).scalars().all()
        assert rows == [customer_a]

        # 3. Customer A cannot update Customer B's profile
        upd = await conn.execute(
            text("UPDATE customer_profiles SET display_name = 'Hacked' WHERE id = :b"),
            {"b": customer_b},
        )
        assert upd.rowcount == 0

        # 4. Customer A cannot elevate role
        await conn.execute(text("SAVEPOINT sp_role"))
        with pytest.raises(SQLAlchemyError):
            await conn.execute(
                text("UPDATE user_roles SET role = 'admin' WHERE user_id = :a"),
                {"a": customer_a},
            )
        await conn.execute(text("ROLLBACK TO SAVEPOINT sp_role"))

        # 5. Customer A cannot see internal.* audit events
        events = (await conn.execute(text("SELECT event_type FROM auth_audit_events"))).scalars().all()
        assert "internal.role_assigned" not in events

        # 6. Phase 2 tables isolation & claims column projection (requires RESET ROLE to seed)
        await conn.execute(text("RESET ROLE"))
        await conn.execute(
            text(
                "INSERT INTO notifications (id, customer_id, channel, event_type, dedup_key, title, body) "
                "VALUES (gen_random_uuid(), :a, 'in_app', 'test', 'k-a', 'A Title', 'Body A'), "
                "(gen_random_uuid(), :b, 'in_app', 'test', 'k-b', 'B Title', 'Body B')"
            ),
            {"a": customer_a, "b": customer_b},
        )
        await conn.execute(text("SET LOCAL ROLE authenticated"))
        await conn.execute(text("SELECT set_config('request.jwt.claim.sub', :a, true)"), {"a": customer_a})
        notif_titles = (await conn.execute(text("SELECT title FROM notifications"))).scalars().all()
        assert notif_titles == ["A Title"]
        upd_b_notif = await conn.execute(
            text("UPDATE notifications SET read_at = NOW() WHERE customer_id = :b"),
            {"b": customer_b},
        )
        assert upd_b_notif.rowcount == 0

        # authenticated DB role cannot read claims.fraud_review_flagged or internal_status
        await conn.execute(text("SAVEPOINT sp_claims_col"))
        with pytest.raises(SQLAlchemyError):
            await conn.execute(text("SELECT fraud_review_flagged FROM claims"))
        await conn.execute(text("ROLLBACK TO SAVEPOINT sp_claims_col"))

    await engine.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL not set; skipping live PostgreSQL connection-pool isolation test.",
)
async def test_connection_pool_rls_context_isolation() -> None:
    """Verify transaction-local JWT/RLS context never leaks across pooled connections."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.core.database import apply_postgres_rls_context

    db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(db_url, pool_size=1, max_overflow=0, future=True)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    cust_a = uuid4()
    cust_b = uuid4()

    try:
        # 1. Transaction 1 as Customer A -> commit
        async with factory() as s1:
            await apply_postgres_rls_context(s1, cust_a, "customer")
            sub_a = (await s1.execute(text("SELECT current_setting('request.jwt.claim.sub', true)"))).scalar()
            assert sub_a == str(cust_a)
            await s1.commit()

        # 2. Reuse the exact single pooled connection with NO context -> must be empty/null
        async with factory() as s2:
            sub_after_commit = (
                await s2.execute(text("SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')"))
            ).scalar()
            assert sub_after_commit is None

            # 3. Bind Customer B, then fail/rollback -> must not retain Customer B
            await apply_postgres_rls_context(s2, cust_b, "customer")
            await s2.rollback()

        async with factory() as s3:
            sub_after_rollback = (
                await s3.execute(text("SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')"))
            ).scalar()
            assert sub_after_rollback is None
    finally:
        await engine.dispose()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL not set; skipping live PostgreSQL runtime-role integration test.",
)
async def test_runtime_role_internal_table_operations() -> None:
    """Verify autoinsure_app can SELECT/INSERT/UPDATE internal webhook tables but cannot DELETE or read alembic_version."""
    from sqlalchemy.exc import DBAPIError

    db_url = os.environ["TEST_DATABASE_URL"]
    engine = create_async_engine(db_url, future=True)
    event_id = str(uuid4())
    prov_event_id = f"rt-evt-{uuid4().hex[:12]}"

    try:
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL ROLE autoinsure_app;"))

            # 1. INSERT & SELECT on notification_webhook_events
            await conn.execute(
                text(
                    """
                    INSERT INTO notification_webhook_events
                        (id, provider_name, provider_event_id, event_type, signature_verified, payload_json, processed_status)
                    VALUES
                        (:id, 'brevo', :peid, 'delivered', true, '{}'::jsonb, 'received')
                    """
                ),
                {"id": event_id, "peid": prov_event_id},
            )
            row = (
                await conn.execute(
                    text("SELECT processed_status FROM notification_webhook_events WHERE id = :id"),
                    {"id": event_id},
                )
            ).scalar_one()
            assert row == "received"

            # 2. UPDATE on notification_webhook_events
            await conn.execute(
                text("UPDATE notification_webhook_events SET processed_status = 'processed' WHERE id = :id"),
                {"id": event_id},
            )

            # 3. DELETE on notification_webhook_events must be denied (42501)
            try:
                await conn.execute(text("SAVEPOINT sp_del;"))
                await conn.execute(
                    text("DELETE FROM notification_webhook_events WHERE id = :id"),
                    {"id": event_id},
                )
                raise AssertionError("autoinsure_app was unexpectedly allowed to DELETE notification_webhook_events")
            except DBAPIError:
                await conn.execute(text("ROLLBACK TO SAVEPOINT sp_del;"))

            # 4. SELECT on alembic_version must be denied (42501)
            try:
                await conn.execute(text("SAVEPOINT sp_alembic;"))
                await conn.execute(text("SELECT version_num FROM alembic_version"))
                raise AssertionError("autoinsure_app was unexpectedly allowed to SELECT alembic_version")
            except DBAPIError:
                await conn.execute(text("ROLLBACK TO SAVEPOINT sp_alembic;"))

            await conn.rollback()
    finally:
        await engine.dispose()

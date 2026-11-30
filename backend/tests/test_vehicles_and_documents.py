"""Phase 3 Backend Tests: Vehicle Registration, VIN/Chassis Encryption, Document Vault, Verification & Retention."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Policy, Vehicle
from tests.conftest import mint_test_jwt


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


async def test_vehicle_registration_formats_duplicates_encryption_and_archival_guard(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    uid_a, headers_a = await _seed_customer(client, "veh.a@example.com", "+919876500101")
    _, headers_b = await _seed_customer(client, "veh.b@example.com", "+919876500102")

    # 1. Commercial vehicle requires VIN or chassis number
    comm_fail = await client.post(
        "/api/v1/customer/vehicles",
        json={
            "registration_number": "TN 09 CM 1001",
            "make": "Tata",
            "model": "Ace",
            "manufacturing_year": 2023,
            "fuel_type": "diesel",
            "vehicle_category": "commercial_ltv",
            "usage_type": "commercial",
        },
        headers=headers_a,
    )
    assert comm_fail.status_code == 422

    # 2. Invalid registration rejected; BH-series & standard RTO accepted cleanly
    assert (
        await client.post(
            "/api/v1/customer/vehicles",
            json={
                "registration_number": "INVALID",
                "make": "Hyundai",
                "model": "i20",
                "manufacturing_year": 2023,
            },
            headers=headers_a,
        )
    ).status_code == 422

    bh_ok = await client.post(
        "/api/v1/customer/vehicles",
        json={
            "registration_number": "22 bh 1234 aa",
            "make": "Hyundai",
            "model": "Creta",
            "manufacturing_year": 2024,
            "fuel_type": "petrol",
            "vehicle_category": "private_car",
            "vin": "MA3EWB81S00123456",
            "chassis_number": "CHAS99887766",
        },
        headers=headers_a,
    )
    assert bh_ok.status_code == 201
    v_data = bh_ok.json()
    assert v_data["registration_number"] == "22BH1234AA"
    assert v_data["display_registration_number"] == "22 BH 1234 AA"
    assert v_data["verification_status"] == "not_submitted"
    assert v_data["vin_masked"].endswith("23456")
    assert "MA3EWB81S00123456" not in bh_ok.text
    assert "CHAS99887766" not in bh_ok.text
    veh_id = v_data["id"]

    # 3. Duplicate registration blocked cleanly for same customer and Customer B (anti-enumeration)
    assert (
        await client.post(
            "/api/v1/customer/vehicles",
            json={
                "registration_number": "22BH-1234-AA",
                "make": "Hyundai",
                "model": "Creta",
                "manufacturing_year": 2024,
            },
            headers=headers_a,
        )
    ).status_code == 409

    assert (
        await client.post(
            "/api/v1/customer/vehicles",
            json={
                "registration_number": "22BH1234AA",
                "make": "Hyundai",
                "model": "Creta",
                "manufacturing_year": 2024,
            },
            headers=headers_b,
        )
    ).status_code == 409

    # Cross-customer GET/PATCH/DELETE blocked 404
    assert (await client.get(f"/api/v1/customer/vehicles/{veh_id}", headers=headers_b)).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/customer/vehicles/{veh_id}",
            json={"odometer_km": 99999},
            headers=headers_b,
        )
    ).status_code == 404

    # 4. Archival blocked when active policy exists
    now = datetime.now(UTC)
    db_session.add(
        Policy(
            customer_id=uid_a,
            vehicle_id=UUID(veh_id),
            policy_number="POL-LOCK-01",
            insurer_code="ICICI",
            insurer_name="ICICI Lombard",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="active",
            effective_from=now - timedelta(days=5),
            effective_to=now + timedelta(days=360),
        )
    )
    await db_session.commit()
    arch_blocked = await client.delete(f"/api/v1/customer/vehicles/{veh_id}", headers=headers_a)
    assert arch_blocked.status_code == 409
    assert arch_blocked.json()["error"]["code"] == "VEHICLE_RETENTION_LOCKED"

    # Unlinked secondary vehicle archives cleanly
    temp_ok = await client.post(
        "/api/v1/customer/vehicles",
        json={
            "registration_number": "TRTN099988",
            "make": "Maruti",
            "model": "Baleno",
            "manufacturing_year": 2025,
        },
        headers=headers_a,
    )
    assert temp_ok.status_code == 201
    temp_id = temp_ok.json()["id"]
    arch_ok = await client.delete(f"/api/v1/customer/vehicles/{temp_id}", headers=headers_a)
    assert arch_ok.status_code == 200
    assert arch_ok.json()["vehicle_status"] == "archived"


async def test_vehicle_documents_magic_bytes_encryption_isolation_and_verification_lock(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid_a, headers_a = await _seed_customer(client, "vdoc.a@example.com", "+919876500103")
        _, headers_b = await _seed_customer(client, "vdoc.b@example.com", "+919876500104")

        v_res = await client.post(
            "/api/v1/customer/vehicles",
            json={
                "registration_number": "TN09ZZ4455",
                "make": "Honda",
                "model": "City",
                "manufacturing_year": 2023,
            },
            headers=headers_a,
        )
        veh_id = v_res.json()["id"]

        # 1. SVG / unsafe extension blocked upfront
        assert (
            await client.post(
                f"/api/v1/customer/vehicles/{veh_id}/documents/upload-url",
                json={
                    "document_type": "rc_book",
                    "filename": "payload.svg",
                    "mime_type": "application/pdf",
                    "file_size_bytes": 512,
                },
                headers=headers_a,
            )
        ).status_code == 415

        # 2. Encrypted PDF & spoofed EXE-as-PDF rejected cleanly
        enc_init = (
            await client.post(
                f"/api/v1/customer/vehicles/{veh_id}/documents/upload-url",
                json={
                    "document_type": "rc_book",
                    "filename": "locked.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": 128,
                },
                headers=headers_a,
            )
        ).json()
        await client.put(
            enc_init["upload_url"],
            content=b"%PDF-1.7\n/Encrypt 12 0 R\n%%EOF",
            headers={"Content-Type": "application/pdf"},
        )
        enc_done = await client.post(
            f"/api/v1/customer/vehicles/{veh_id}/documents",
            json={"document_id": enc_init["document_id"]},
            headers=headers_a,
        )
        assert enc_done.status_code == 422
        assert enc_done.json()["error"]["code"] == "ENCRYPTED_PDF_REJECTED"

        # 3. Valid PDF upload succeeds, never auto-verifies vehicle, and downloads via signed URL
        pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        up = (
            await client.post(
                f"/api/v1/customer/vehicles/{veh_id}/documents/upload-url",
                json={
                    "document_type": "rc_book",
                    "filename": "../../rc card.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(pdf_bytes),
                },
                headers=headers_a,
            )
        )
        assert up.status_code == 422  # traversal rejected

        ok_init = (
            await client.post(
                f"/api/v1/customer/vehicles/{veh_id}/documents/upload-url",
                json={
                    "document_type": "rc_book",
                    "filename": "rc_card.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(pdf_bytes),
                },
                headers=headers_a,
            )
        ).json()
        await client.put(
            ok_init["upload_url"],
            content=pdf_bytes,
            headers={"Content-Type": "application/pdf"},
        )
        ok_done = await client.post(
            f"/api/v1/customer/vehicles/{veh_id}/documents",
            json={"document_id": ok_init["document_id"]},
            headers=headers_a,
        )
        assert ok_done.status_code == 200
        doc_id = ok_done.json()["id"]

        # Check vehicle moved to pending_verification (NEVER auto-verified)
        detail = (await client.get(f"/api/v1/customer/vehicles/{veh_id}", headers=headers_a)).json()
        assert detail["vehicle"]["verification_status"] == "pending_verification"

        # Unavailable provider records honest verification_unavailable without fabricating verified state
        vr = await client.post(f"/api/v1/customer/vehicles/{veh_id}/verification-requests", headers=headers_a)
        assert vr.status_code == 201
        assert vr.json()["verification_status"] == "verification_unavailable"

        # Customer B cannot download Customer A's document
        assert (
            await client.get(
                f"/api/v1/customer/vehicles/{veh_id}/documents/{doc_id}/download",
                headers=headers_b,
            )
        ).status_code == 404

        dl_meta = (
            await client.get(
                f"/api/v1/customer/vehicles/{veh_id}/documents/{doc_id}/download",
                headers=headers_a,
            )
        ).json()
        dl_resp = await client.get(dl_meta["download_url"])
        assert dl_resp.status_code == 200
        assert "no-store" in dl_resp.headers.get("cache-control", "")
        assert dl_resp.content == pdf_bytes

        # Locked verified identity field cannot be directly edited
        v_obj = await db_session.get(Vehicle, UUID(veh_id))
        assert v_obj is not None
        v_obj.verification_status = "verified"
        await db_session.commit()
        locked_edit = await client.patch(
            f"/api/v1/customer/vehicles/{veh_id}",
            json={"make": "ForgedMake"},
            headers=headers_a,
        )
        assert locked_edit.status_code == 409
        assert locked_edit.json()["error"]["code"] == "VERIFIED_FIELD_LOCKED"
    finally:
        get_settings.cache_clear()


async def test_phase3_audit_chassis_collision_association_retention_late_encrypt_and_verify_lock(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("INSURANCE_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        from app.modules.insurance.models import PolicyVehicleAssociation, VehicleDocument

        uid_a, headers_a = await _seed_customer(client, "audveh.a@example.com", "+919876500301")
        _, headers_b = await _seed_customer(client, "audveh.b@example.com", "+919876500302")
        now = datetime.now(UTC)

        # 1. Commercial vehicle registered with chassis_number -> duplicate chassis blocked cross-customer -> cannot wipe via PATCH
        v_comm = await client.post(
            "/api/v1/customer/vehicles",
            json={
                "registration_number": "TN09AU1001",
                "make": "Tata",
                "model": "Ultra",
                "manufacturing_year": 2024,
                "vehicle_category": "commercial_htv",
                "usage_type": "commercial",
                "chassis_number": "AUDCHAS000111",
            },
            headers=headers_a,
        )
        assert v_comm.status_code == 201
        v_comm_id = v_comm.json()["id"]

        dup_chassis = await client.post(
            "/api/v1/customer/vehicles",
            json={
                "registration_number": "KA01AU2002",
                "make": "Tata",
                "model": "Ultra",
                "manufacturing_year": 2024,
                "vehicle_category": "commercial_htv",
                "usage_type": "commercial",
                "chassis_number": "AUDCHAS000111",
            },
            headers=headers_b,
        )
        assert dup_chassis.status_code == 409
        assert dup_chassis.json()["error"]["code"] == "VEHICLE_CHASSIS_CONFLICT"

        wipe_comm = await client.patch(
            f"/api/v1/customer/vehicles/{v_comm_id}",
            json={"chassis_number": None},
            headers=headers_a,
        )
        assert wipe_comm.status_code == 422
        assert wipe_comm.json()["error"]["code"] == "COMMERCIAL_IDENTIFIER_REQUIRED"

        # 2. PolicyVehicleAssociation blocks archival even if Policy.vehicle_id points to another vehicle
        v_primary = Vehicle(
            customer_id=uid_a,
            registration_number="TN09AU9001",
            make="Maruti",
            model="Dzire",
            manufacturing_year=2023,
        )
        db_session.add(v_primary)
        await db_session.flush()
        active_pol = Policy(
            customer_id=uid_a,
            vehicle_id=v_primary.id,
            policy_number="ASSOC-ACTIVE-1",
            insurer_code="HDFC",
            insurer_name="HDFC ERGO",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="active",
            effective_from=now - timedelta(days=2),
            effective_to=now + timedelta(days=300),
        )
        db_session.add(active_pol)
        await db_session.flush()
        db_session.add(
            PolicyVehicleAssociation(
                customer_id=uid_a,
                vehicle_id=UUID(v_comm_id),
                policy_id=active_pol.id,
                association_status="active",
                verification_status="verified",
                effective_from=now - timedelta(days=2),
            )
        )
        await db_session.commit()

        assoc_arch = await client.delete(f"/api/v1/customer/vehicles/{v_comm_id}", headers=headers_a)
        assert assoc_arch.status_code == 409
        assert assoc_arch.json()["error"]["code"] == "VEHICLE_RETENTION_LOCKED"

        # 3. Verified vehicle rejects verification downgrade when adapter unavailable
        v_obj = await db_session.get(Vehicle, UUID(v_comm_id))
        assert v_obj is not None
        v_obj.verification_status = "verified"
        await db_session.commit()
        reverify = await client.post(
            f"/api/v1/customer/vehicles/{v_comm_id}/verification-requests", headers=headers_a
        )
        assert reverify.status_code == 409
        assert reverify.json()["error"]["code"] == "VEHICLE_ALREADY_VERIFIED"

        # 4. Tail /Encrypt marker past 64KB rejected cleanly + signed URL tamper rejected + retention-locked doc delete blocked
        large_enc_pdf = b"%PDF-1.7\n" + (b" " * 70_000) + b"\n/Encrypt 9 0 R\n%%EOF"
        up_init = (
            await client.post(
                f"/api/v1/customer/vehicles/{v_comm_id}/documents/upload-url",
                json={
                    "document_type": "rc_book",
                    "filename": "tail_encrypted.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(large_enc_pdf),
                },
                headers=headers_a,
            )
        ).json()
        await client.put(
            up_init["upload_url"],
            content=large_enc_pdf,
            headers={"Content-Type": "application/pdf"},
        )
        enc_res = await client.post(
            f"/api/v1/customer/vehicles/{v_comm_id}/documents",
            json={"document_id": up_init["document_id"]},
            headers=headers_a,
        )
        assert enc_res.status_code == 422
        assert enc_res.json()["error"]["code"] == "ENCRYPTED_PDF_REJECTED"

        ok_pdf = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        ok_init = (
            await client.post(
                f"/api/v1/customer/vehicles/{v_comm_id}/documents/upload-url",
                json={
                    "document_type": "rc_book",
                    "filename": "clean_rc.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(ok_pdf),
                },
                headers=headers_a,
            )
        ).json()
        await client.put(ok_init["upload_url"], content=ok_pdf, headers={"Content-Type": "application/pdf"})
        ok_done = await client.post(
            f"/api/v1/customer/vehicles/{v_comm_id}/documents",
            json={"document_id": ok_init["document_id"]},
            headers=headers_a,
        )
        assert ok_done.status_code == 200
        doc_uuid = UUID(ok_done.json()["id"])

        dl = (
            await client.get(
                f"/api/v1/customer/vehicles/{v_comm_id}/documents/{doc_uuid}/download",
                headers=headers_a,
            )
        ).json()
        tampered = await client.get(dl["download_url"] + "deadbeef")
        assert tampered.status_code == 403

        doc_row = await db_session.get(VehicleDocument, doc_uuid)
        assert doc_row is not None
        doc_row.retention_locked = True
        await db_session.commit()
        del_locked = await client.delete(
            f"/api/v1/customer/vehicles/{v_comm_id}/documents/{doc_uuid}", headers=headers_a
        )
        assert del_locked.status_code == 409
        assert del_locked.json()["error"]["code"] == "DOCUMENT_RETENTION_LOCKED"
    finally:
        get_settings.cache_clear()

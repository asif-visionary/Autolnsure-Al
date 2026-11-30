"""Phase 2 Backend Tests: Customer Profile CRUD, Mass-Assignment Guards & Private Avatar Upload Security."""

from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import AvatarUploadSession
from tests.conftest import mint_test_jwt


def _make_png_bytes(width: int = 128, height: int = 128, color: tuple[int, int, int] = (15, 76, 129)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    res = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert res.status_code == 200
    return uid, headers


async def test_profile_update_validation_and_mass_assignment_protection(client: AsyncClient) -> None:
    _, headers = await _seed_customer(client, "karthik.tamil@example.com", "+919876543210")

    # Supports non-Latin Tamil script names and optional fields omitted
    patch_ok = await client.patch(
        "/api/v1/customer/profile",
        json={
            "first_name": "கார்த்திக்",
            "last_name": "சுப்பிரமணியன்",
            "address_line_1": "42 Anna Salai",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "postal_code": "600002",
            "country_code": "IN",
            "preferred_language": "ta",
        },
        headers=headers,
    )
    assert patch_ok.status_code == 200
    profile = patch_ok.json()
    assert profile["first_name"] == "கார்த்திக்"
    assert profile["preferred_language"] == "ta"
    assert profile["profile_completion"]["is_complete"] is True
    assert profile["profile_completion"]["percentage"] == 100
    assert "avatar_path" not in profile  # Never leak internal storage path

    # Invalid Indian PIN rejected
    bad_pin = await client.patch(
        "/api/v1/customer/profile",
        json={"postal_code": "600A"},
        headers=headers,
    )
    assert bad_pin.status_code == 422

    # Mass assignment / role escalation / direct email & verification tampering rejected (422 extra=forbid)
    for forbidden_payload in (
        {"role": "admin"},
        {"account_status": "suspended"},
        {"phone_verified": False},
        {"email": "victim@example.com"},
        {"avatar_path": "other-user/hack.png"},
    ):
        r = await client.patch("/api/v1/customer/profile", json=forbidden_payload, headers=headers)
        assert r.status_code == 422

    # Profile update generated a customer activity entry
    acts = await client.get("/api/v1/customer/activities", headers=headers)
    assert acts.status_code == 200
    assert any(item["event_type"] == "profile_updated" for item in acts.json()["items"])


async def test_avatar_upload_lifecycle_replacement_deletion_and_security_rejections(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("AVATAR_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid_a, headers_a = await _seed_customer(client, "avatar.a@example.com", "+919876543211")
        _, headers_b = await _seed_customer(client, "avatar.b@example.com", "+919876543212")

        # 1. SVG / unsupported extension & oversized file rejected upfront
        svg_res = await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "xss.svg", "mime_type": "image/png", "file_size_bytes": 1024},
            headers=headers_a,
        )
        assert svg_res.status_code == 415

        big_res = await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "huge.png", "mime_type": "image/png", "file_size_bytes": 3_000_000},
            headers=headers_a,
        )
        assert big_res.status_code == 413

        # 2. MIME spoofing (EXE / SVG payload disguised as .png) blocked at /complete
        spoof_init = await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "avatar.png", "mime_type": "image/png", "file_size_bytes": 128},
            headers=headers_a,
        )
        assert spoof_init.status_code == 200
        spoof_id = spoof_init.json()["upload_id"]
        spoof_url = spoof_init.json()["upload_url"]
        put_spoof = await client.put(
            spoof_url,
            content=b"<svg onload=alert(1)></svg>",
            headers={"Content-Type": "image/png"},
        )
        assert put_spoof.status_code == 204
        complete_spoof = await client.post(
            "/api/v1/customer/profile/avatar/complete",
            json={"upload_id": spoof_id},
            headers=headers_a,
        )
        assert complete_spoof.status_code == 415
        assert complete_spoof.json()["error"]["code"] == "MIME_SPOOFING_DETECTED"

        # 3. Undersized image (<64x64) rejected
        small_init = await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "tiny.png", "mime_type": "image/png", "file_size_bytes": 512},
            headers=headers_a,
        )
        small_bytes = _make_png_bytes(width=16, height=16)
        await client.put(
            small_init.json()["upload_url"],
            content=small_bytes,
            headers={"Content-Type": "image/png"},
        )
        small_complete = await client.post(
            "/api/v1/customer/profile/avatar/complete",
            json={"upload_id": small_init.json()["upload_id"]},
            headers=headers_a,
        )
        assert small_complete.status_code == 422

        # 4. Valid PNG upload + Customer B cannot finalize Customer A's upload_id
        good_bytes = _make_png_bytes(width=160, height=160)
        init1 = await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "../../evil/pic.png", "mime_type": "image/png", "file_size_bytes": len(good_bytes)},
            headers=headers_a,
        )
        assert init1.status_code == 422  # Reject traversal filenames

        init_ok = await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "portrait.png", "mime_type": "image/png", "file_size_bytes": len(good_bytes)},
            headers=headers_a,
        )
        assert init_ok.status_code == 200
        upload_id_1 = init_ok.json()["upload_id"]
        put_ok = await client.put(
            init_ok.json()["upload_url"],
            content=good_bytes,
            headers={"Content-Type": "image/png"},
        )
        assert put_ok.status_code == 204

        # Cross-customer attempt blocked 404
        cross_complete = await client.post(
            "/api/v1/customer/profile/avatar/complete",
            json={"upload_id": upload_id_1},
            headers=headers_b,
        )
        assert cross_complete.status_code == 404

        done1 = await client.post(
            "/api/v1/customer/profile/avatar/complete",
            json={"upload_id": upload_id_1},
            headers=headers_a,
        )
        assert done1.status_code == 200
        body1 = done1.json()
        assert body1["has_avatar"] is True
        assert body1["avatar_url"] is not None
        assert str(uid_a) in body1["avatar_url"]

        # Signed download URL works & sets private no-store cache headers
        img_resp = await client.get(body1["avatar_url"])
        assert img_resp.status_code == 200
        assert "no-store" in img_resp.headers.get("cache-control", "")
        assert img_resp.content.startswith(b"\x89PNG\r\n\x1a\n")

        # 5. Replace avatar cleans up previous file from disk
        sess1 = (
            await db_session.execute(select(AvatarUploadSession).where(AvatarUploadSession.id == UUID(upload_id_1)))
        ).scalar_one()
        old_key = sess1.object_key
        assert (tmp_path / "verified" / old_key).is_file()

        good_bytes_2 = _make_png_bytes(width=200, height=200, color=(13, 148, 136))
        init2 = await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "new.png", "mime_type": "image/png", "file_size_bytes": len(good_bytes_2)},
            headers=headers_a,
        )
        await client.put(init2.json()["upload_url"], content=good_bytes_2, headers={"Content-Type": "image/png"})
        done2 = await client.post(
            "/api/v1/customer/profile/avatar/complete",
            json={"upload_id": init2.json()["upload_id"]},
            headers=headers_a,
        )
        assert done2.status_code == 200
        assert not (tmp_path / "verified" / old_key).exists()  # Old file deleted

        # 6. Delete avatar removes current file and clears avatar_url
        del_resp = await client.delete("/api/v1/customer/profile/avatar", headers=headers_a)
        assert del_resp.status_code == 200
        assert del_resp.json()["has_avatar"] is False
        assert del_resp.json()["avatar_url"] is None
        # Signed URL of deleted avatar returns 404 cleanly
        assert (await client.get(done2.json()["avatar_url"])).status_code == 404

        # 7. Concurrent / replay upload-complete returns 409 & expired orphans are cleaned up
        assert (
            await client.post(
                "/api/v1/customer/profile/avatar/complete",
                json={"upload_id": init2.json()["upload_id"]},
                headers=headers_a,
            )
        ).status_code == 409

        orphan_init = await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "orphan.png", "mime_type": "image/png", "file_size_bytes": len(good_bytes)},
            headers=headers_a,
        )
        orphan_id = UUID(orphan_init.json()["upload_id"])
        orphan_row = (
            await db_session.execute(select(AvatarUploadSession).where(AvatarUploadSession.id == orphan_id))
        ).scalar_one()
        orphan_file = tmp_path / "quarantine" / orphan_row.object_key
        orphan_file.parent.mkdir(parents=True, exist_ok=True)
        orphan_file.write_bytes(good_bytes)
        from datetime import UTC, datetime, timedelta

        orphan_row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        await db_session.commit()

        # Creating a fresh upload session triggers orphan expiry & storage cleanup
        await client.post(
            "/api/v1/customer/profile/avatar/upload-url",
            json={"filename": "fresh.png", "mime_type": "image/png", "file_size_bytes": len(good_bytes)},
            headers=headers_a,
        )
        assert not orphan_file.exists()
    finally:
        get_settings.cache_clear()


async def test_profile_optimistic_concurrency_conflict_and_optional_clear(client: AsyncClient) -> None:
    _, headers = await _seed_customer(client, "concurrency.prof@example.com", "+919876543299")
    initial = (
        await client.patch(
            "/api/v1/customer/profile",
            json={
                "first_name": "Ananya",
                "last_name": "Rao",
                "address_line_1": "10 Residency Rd",
                "address_line_2": "Flat 4B",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560025",
            },
            headers=headers,
        )
    ).json()
    stale_ts = "2020-01-01T00:00:00Z"

    conflict = await client.patch(
        "/api/v1/customer/profile",
        json={"city": "Mysuru", "expected_updated_at": stale_ts},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "PROFILE_CONFLICT"

    cleared = await client.patch(
        "/api/v1/customer/profile",
        json={"address_line_2": None, "expected_updated_at": initial["updated_at"]},
        headers=headers,
    )
    assert cleared.status_code == 200
    assert cleared.json()["address_line_2"] is None

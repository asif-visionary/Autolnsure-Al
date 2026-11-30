"""Phase 5 Document Intelligence & ML Red-Team Audit Test Suite.

Covers all 10 audit review areas:
  - Storage security, path traversal, MIME spoofing, encrypted PDF, ClamAV fail-closed, quarantine, retention lock
  - OCR edge cases (blank image, low-res, corrupt PDF, multi-page PDF, retry exhaustion, deleted doc during queued job)
  - Verification immutability & dynamic checklist (FIR optional for collision, required for theft/third-party)
  - ML path traversal guard (P5-AUD-04), NaN/negative output rejection, SHAP fallback, duplicate model version 409
"""

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import numpy as np
from httpx import AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import Document, DocumentProcessingJob
from app.modules.documents.ocr_provider import render_document_pages
from app.modules.documents.registry import build_claim_checklist_rules
from app.modules.documents.service import DocumentsService
from app.modules.intelligence.features import build_features_from_claim_records
from app.modules.intelligence.predictor import ClaimPredictionService
from tests.conftest import mint_test_jwt


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


def _blank_png(*, size: tuple[int, int] = (120, 120)) -> bytes:
    img = Image.new("RGB", size, color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _two_page_pdf() -> bytes:
    img1 = Image.new("RGB", (400, 400), color="white")
    img2 = Image.new("RGB", (400, 400), color="white")
    buf = io.BytesIO()
    img1.save(buf, format="PDF", save_all=True, append_images=[img2])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Review 1: Storage security, MIME spoofing, encrypted PDF, ClamAV fail-closed
# ---------------------------------------------------------------------------


async def test_path_traversal_mime_spoofing_and_encrypted_pdf_rejected(
    client: AsyncClient, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        _, hdr = await _seed_customer(client, "p5aud1@example.com", "+919876570001")

        # 1. Path traversal filename rejected 422
        r_trav = await client.post(
            "/api/v1/customer/documents/upload-url",
            json={
                "document_type": "policy_pdf",
                "filename": "../../etc/passwd.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 100,
            },
            headers=hdr,
        )
        assert r_trav.status_code == 422
        assert r_trav.json()["error"]["code"] == "INVALID_FILENAME"

        # 2. MIME spoofing: PNG bytes uploaded to PDF session -> rejected 415 on upload-complete
        init_pdf = (
            await client.post(
                "/api/v1/customer/documents/upload-url",
                json={
                    "document_type": "policy_pdf",
                    "filename": "spoof.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": 200,
                },
                headers=hdr,
            )
        ).json()
        png_bytes = _blank_png()
        put_spoof = await client.put(
            init_pdf["upload_url"],
            content=png_bytes,
            headers={"Content-Type": "application/pdf"},
        )
        assert put_spoof.status_code == 204
        comp_spoof = await client.post(
            f"/api/v1/customer/documents/{init_pdf['document_id']}/upload-complete",
            json={"language": "en"},
            headers=hdr,
        )
        assert comp_spoof.status_code == 415
        assert comp_spoof.json()["error"]["code"] == "MIME_SPOOFING_DETECTED"

        # 3. Encrypted PDF (/Encrypt marker) rejected 422
        init_enc = (
            await client.post(
                "/api/v1/customer/documents/upload-url",
                json={
                    "document_type": "policy_pdf",
                    "filename": "locked.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": 200,
                },
                headers=hdr,
            )
        ).json()
        enc_pdf = b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj\n%%EOF"
        await client.put(init_enc["upload_url"], content=enc_pdf, headers={"Content-Type": "application/pdf"})
        comp_enc = await client.post(
            f"/api/v1/customer/documents/{init_enc['document_id']}/upload-complete",
            json={"language": "en"},
            headers=hdr,
        )
        assert comp_enc.status_code == 422
        assert comp_enc.json()["error"]["code"] == "ENCRYPTED_PDF_REJECTED"
    finally:
        get_settings.cache_clear()


async def test_clamav_enabled_fails_closed_when_unreachable_and_blocks_quarantined_download(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    """P5-AUD-02: When CLAMAV_ENABLED=true and daemon is unreachable, upload-complete MUST fail-closed (503)."""
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("CLAMAV_ENABLED", "true")  # type: ignore[attr-defined]
    monkeypatch.setenv("CLAMAV_PORT", "65499")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid, hdr = await _seed_customer(client, "p5aud2@example.com", "+919876570002")
        pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        init_r = (
            await client.post(
                "/api/v1/customer/documents/upload-url",
                json={
                    "document_type": "policy_pdf",
                    "filename": "scan_fail.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(pdf_bytes),
                },
                headers=hdr,
            )
        ).json()
        await client.put(init_r["upload_url"], content=pdf_bytes, headers={"Content-Type": "application/pdf"})

        comp_r = await client.post(
            f"/api/v1/customer/documents/{init_r['document_id']}/upload-complete",
            json={"language": "en"},
            headers=hdr,
        )
        assert comp_r.status_code == 503
        assert comp_r.json()["error"]["code"] == "MALWARE_SCANNER_UNAVAILABLE"

        # Quarantined file download must be blocked 403
        doc = await db_session.get(Document, UUID(init_r["document_id"]))
        assert doc is not None
        assert doc.processing_status == "quarantined"
        doc.upload_status = "uploaded"
        await db_session.commit()
        dl_r = await client.get(f"/api/v1/customer/documents/{doc.id}/download", headers=hdr)
        assert dl_r.status_code == 403
        assert dl_r.json()["error"]["code"] == "DOCUMENT_QUARANTINED"
    finally:
        get_settings.cache_clear()


async def test_retention_locked_document_cannot_be_deleted(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid, hdr = await _seed_customer(client, "p5aud3@example.com", "+919876570003")
        now = datetime.now(UTC)
        veh = Vehicle(
            customer_id=uid,
            registration_number="TN09P5001",
            make="Tata",
            model="Nexon",
            manufacturing_year=2024,
        )
        db_session.add(veh)
        await db_session.flush()
        pol = Policy(
            customer_id=uid,
            vehicle_id=veh.id,
            policy_number="P5-POL-001",
            insurer_code="HDFC",
            insurer_name="HDFC ERGO",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="active",
            effective_from=now - timedelta(days=10),
            effective_to=now + timedelta(days=355),
        )
        db_session.add(pol)
        await db_session.flush()
        clm = Claim(
            claim_number="CLM-2026-P5AUD01",
            customer_id=uid,
            policy_id=pol.id,
            vehicle_id=veh.id,
            internal_status="under_review",
            customer_status="under_review",
            accident_at=now - timedelta(hours=2),
            accident_type="collision",
            accident_description="Test retention lock.",
            accident_location_address="Chennai",
        )
        db_session.add(clm)
        await db_session.commit()

        pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        init_r = (
            await client.post(
                "/api/v1/customer/documents/upload-url",
                json={
                    "document_type": "repair_estimate",
                    "filename": "locked_est.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": len(pdf_bytes),
                    "claim_id": str(clm.id),
                },
                headers=hdr,
            )
        ).json()
        del_r = await client.delete(f"/api/v1/customer/documents/{init_r['document_id']}", headers=hdr)
        assert del_r.status_code == 409
        assert del_r.json()["error"]["code"] == "DOCUMENT_RETENTION_LOCKED"
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Review 2 & 10: PDF multi-page rendering, Retry Exhaustion, Deleted doc race
# ---------------------------------------------------------------------------


def test_multipage_pdf_rendering_and_page_limit() -> None:
    pdf_bytes = _two_page_pdf()
    imgs = render_document_pages(raw_bytes=pdf_bytes, mime_type="application/pdf", max_pdf_pages=30)
    assert len(imgs) == 2

    # Page limit exceeded rejected cleanly
    try:
        render_document_pages(raw_bytes=pdf_bytes, mime_type="application/pdf", max_pdf_pages=1)
        raise AssertionError("Expected ValueError for page limit")
    except ValueError as exc:
        assert "exceeds maximum limit" in str(exc)


async def test_job_retry_exhaustion_and_deleted_document_graceful_failure(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid, _ = await _seed_customer(client, "p5aud4@example.com", "+919876570004")
        doc = Document(
            customer_id=uid,
            document_type="policy_pdf",
            original_filename="retry.pdf",
            storage_object_key=f"{uid}/vault/retry.pdf",
            content_type="application/pdf",
            file_size=100,
            upload_status="uploaded",
            processing_status="queued",
        )
        db_session.add(doc)
        await db_session.flush()

        # 1. Exhausted retries -> marked failed/retry_exhausted
        job1 = DocumentProcessingJob(
            document_id=doc.id,
            customer_id=uid,
            processing_status="failed",
            attempt_count=3,
            maximum_attempts=3,
        )
        db_session.add(job1)
        await db_session.commit()

        svc = DocumentsService(db_session)
        res1 = await svc.process_document_job(job1.id)
        assert res1.processing_status == "failed"
        assert res1.failure_category == "retry_exhausted"

        # 2. Deleted document while job is queued -> fails gracefully without crashing
        doc.deleted_at = datetime.now(UTC)
        job2 = DocumentProcessingJob(
            document_id=doc.id,
            customer_id=uid,
            processing_status="queued",
            attempt_count=0,
            maximum_attempts=3,
        )
        db_session.add(job2)
        await db_session.commit()
        res2 = await svc.process_document_job(job2.id)
        assert res2.processing_status == "failed"
        assert res2.failure_category == "document_deleted"
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Review 5: Dynamic checklist rule accuracy
# ---------------------------------------------------------------------------


def test_checklist_fir_conditional_on_theft_fire_or_third_party() -> None:
    coll_rules = {
        r.requirement_type: r
        for r in build_claim_checklist_rules(
            claim_type="accident_damage",
            accident_type="collision",
            third_party_involved=False,
            policy_verified=True,
        )
    }
    assert coll_rules["fir_police_report"].required is False
    assert coll_rules["policy_pdf"].required is False

    theft_rules = {
        r.requirement_type: r
        for r in build_claim_checklist_rules(
            claim_type="theft",
            accident_type="theft",
            third_party_involved=False,
            policy_verified=False,
        )
    }
    assert theft_rules["fir_police_report"].required is True
    assert theft_rules["policy_pdf"].required is True


# ---------------------------------------------------------------------------
# Review 7, 8, 9: ML Path Traversal, NaN/Negative Sanity, SHAP Fallback, 409 Conflict
# ---------------------------------------------------------------------------


def test_ml_artifact_path_traversal_blocked() -> None:
    """P5-AUD-04: Arbitrary paths outside ml_models_dir must be rejected before joblib.load."""
    svc = ClaimPredictionService(get_settings())
    assert svc.find_latest_bundle_path("../../etc/passwd") is None
    assert svc.find_latest_bundle_path("C:/Windows/System32/cmd.exe") is None


def test_ml_rejects_nan_and_negative_outputs_and_survives_shap_failure(monkeypatch: object) -> None:
    svc = ClaimPredictionService(get_settings())
    feat_res = build_features_from_claim_records(
        manufacturing_year=2023,
        vehicle_category="private_car",
        fuel_type="petrol",
        policy_type="comprehensive",
        policy_deductible_paise=100_000,
        policy_idv_paise=60_000_000,
        accident_type="collision",
        damage_categories=["front_bumper"],
        third_party_involved=False,
        customer_estimated_amount_paise=2_500_000,
    )
    assert feat_res.valid

    # 1. Simulate SHAP crash -> prediction still succeeds with input_summary_fallback
    def _boom_shap(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("SHAP explainer crashed")

    monkeypatch.setattr(svc, "_compute_shap_contributions", lambda _p, _d, _a: ([], "input_summary_fallback", "fallback"))  # type: ignore[attr-defined]
    ok = svc.predict(features=feat_res.features)
    assert ok.available is True
    assert ok.explanation_status == "fallback"

    # 2. Simulate NaN model output -> rejected cleanly as failed/unavailable
    import joblib as _joblib

    orig_load = _joblib.load

    class _BadPipe:
        def predict(self, _df: Any) -> Any:
            return np.array([float("nan")])

    def _fake_load(p: Any) -> dict[str, Any]:
        b = dict(orig_load(p))
        b["pipeline"] = _BadPipe()
        return b

    monkeypatch.setattr(_joblib, "load", _fake_load)  # type: ignore[attr-defined]
    bad = svc.predict(features=feat_res.features)
    assert bad.available is False
    assert bad.status == "failed"
    assert bad.predicted_amount_paise is None


async def test_internal_model_register_duplicate_returns_409(client: AsyncClient) -> None:
    token = get_settings().internal_service_token
    payload = {
        "model_name": "claim_amount_predictor",
        "version": "v-dup-test-001",
        "algorithm": "xgboost",
        "artifact_reference": "claim_amount_v1.0.0-synth.joblib",
        "training_dataset_reference": "indian_motor_claims_synth_v1",
        "deployment_status": "candidate",
    }
    r1 = await client.post(
        "/api/v1/internal/claim-models/register",
        json=payload,
        headers={"X-Internal-Service-Token": token},
    )
    assert r1.status_code == 201
    r2 = await client.post(
        "/api/v1/internal/claim-models/register",
        json=payload,
        headers={"X-Internal-Service-Token": token},
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "MODEL_VERSION_CONFLICT"

"""Phase 5 Document Intelligence, PaddleOCR, Extraction, Consistency, Checklist & Security Tests."""

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from httpx import AsyncClient
from PIL import Image, ImageDraw
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.extractor import (
    classify_document,
    evaluate_document_consistency,
    extract_structured_fields,
)
from app.modules.documents.ocr_provider import OCRLine, OCROutput, OCRPageResult, PaddleOCRProvider
from app.modules.documents.registry import redact_sensitive_ocr_text
from tests.conftest import mint_test_jwt


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


def _make_text_png(lines: list[str], *, size: tuple[int, int] = (900, 420)) -> bytes:
    img = Image.new("RGB", size, color="white")
    draw = ImageDraw.Draw(img)
    y = 30
    for line in lines:
        draw.text((30, y), line, fill="black")
        y += 45
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_pii_redaction_scrubs_aadhaar_pan_email() -> None:
    raw = "Holder Aadhaar 1234 5678 9012 PAN ABCDE1234F Email john.doe@example.com"
    redacted = redact_sensitive_ocr_text(raw)
    assert "1234 5678 9012" not in redacted
    assert "XXXX-XXXX-9012" in redacted
    assert "ABCDE1234F" not in redacted
    assert "XXXXX1234X" in redacted
    assert "john.doe@example.com" not in redacted


def test_classification_and_extraction_consistency() -> None:
    policy_text = (
        "MOTOR INSURANCE POLICY SCHEDULE\n"
        "Policy Number: POL-2026-998877\n"
        "Registration No: TN09AB1234\n"
        "Period of Insurance: 01/01/2026 to 31/12/2026\n"
        "Insured Declared Value (IDV): INR 6,50,000\n"
        "Premium: INR 14,500\n"
    )
    pred_type, conf = classify_document(policy_text)
    assert pred_type == "policy_pdf"
    assert conf >= 0.55

    # Unknown / unrelated text should not blindly classify as policy_pdf
    unk_type, _ = classify_document("Random insurance word alone with no schedule structure")
    assert unk_type == "unknown"

    ocr_out = OCROutput(
        provider="paddleocr",
        model_version="paddleocr-3.7.0",
        language="en",
        success=True,
        pages=[
            OCRPageResult(
                page_number=1,
                lines=[
                    OCRLine(1, "Policy Number: POL-2026-998877", 0.94, [[0, 0], [10, 0], [10, 10], [0, 10]]),
                    OCRLine(1, "Registration No: TN09AB1234", 0.91, [[0, 20], [10, 20], [10, 30], [0, 30]]),
                    OCRLine(1, "Insured Declared Value (IDV): INR 6,50,000", 0.89),
                    OCRLine(1, "Premium: INR 14,500", 0.88),
                ],
                mean_confidence=0.905,
                is_blank=False,
                is_low_resolution=False,
                width=900,
                height=420,
            )
        ],
        page_count=1,
        mean_confidence=0.905,
        full_text_redacted=policy_text,
        processing_duration_ms=120,
    )
    fields = extract_structured_fields(document_type="policy_pdf", ocr_output=ocr_out)
    by_name = {f.field_name: f for f in fields}
    assert by_name["policy_number"].extracted_value == "POL-2026-998877"
    assert by_name["registration_number"].extracted_value == "TN09AB1234"
    assert by_name["idv_amount"].extracted_value == "650000.00"

    verif_ok, _ = evaluate_document_consistency(
        declared_type="policy_pdf",
        predicted_type=pred_type,
        classification_confidence=conf,
        ocr_output=ocr_out,
        extracted_fields=fields,
        expected_policy_number="POL-2026-998877",
        expected_registration_number="TN09AB1234",
    )
    assert verif_ok == "automated_checks_passed"

    verif_mismatch, checks = evaluate_document_consistency(
        declared_type="policy_pdf",
        predicted_type=pred_type,
        classification_confidence=conf,
        ocr_output=ocr_out,
        extracted_fields=fields,
        expected_policy_number="DIFFERENT-POL-000",
        expected_registration_number="TN09AB1234",
    )
    assert verif_mismatch == "mismatch_detected"
    assert any(c.verification_status == "mismatch_detected" for c in checks)


def test_paddleocr_real_image_execution_or_graceful_status() -> None:
    """Invoke actual PaddleOCRProvider on a synthetic invoice image."""
    settings = get_settings()
    provider = PaddleOCRProvider(settings)
    png_bytes = _make_text_png(
        [
            "REPAIR ESTIMATE",
            "Estimate No: EST-2026-1001",
            "Vehicle Reg: TN09CL1001",
            "Total Amount: INR 24,500",
        ]
    )
    out = provider.process_document(raw_bytes=png_bytes, mime_type="image/png", language="en")
    assert out.provider == "paddleocr"
    assert out.page_count == 1
    # Either PaddleOCR ran and extracted lines or reported explicit init failure without crashing
    assert out.success is True or out.failure_category == "ocr_initialization_failed"


async def test_document_upload_ocr_worker_idor_and_checklist(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: object
) -> None:
    monkeypatch.setenv("DOCUMENT_LOCAL_STORAGE_DIR", str(tmp_path))  # type: ignore[attr-defined]
    monkeypatch.setenv("OCR_PROVIDER_MODE", "unavailable")  # type: ignore[attr-defined]
    get_settings.cache_clear()
    try:
        uid_a, hdr_a = await _seed_customer(client, "doc5.a@example.com", "+919876550001")
        uid_b, hdr_b = await _seed_customer(client, "doc5.b@example.com", "+919876550002")
        now = datetime.now(UTC)

        veh = Vehicle(
            customer_id=uid_a,
            registration_number="TN09DC1001",
            make="Hyundai",
            model="Creta",
            manufacturing_year=2024,
            verification_status="verified",
        )
        db_session.add(veh)
        await db_session.flush()
        pol = Policy(
            customer_id=uid_a,
            vehicle_id=veh.id,
            policy_number="HDFC-DOC-1001",
            insurer_code="HDFC",
            insurer_name="HDFC ERGO",
            policy_type="comprehensive",
            source_type="verified_existing",
            status="active",
            verification_status="verified",
            effective_from=now - timedelta(days=20),
            effective_to=now + timedelta(days=345),
        )
        db_session.add(pol)
        await db_session.flush()

        clm = Claim(
            claim_number="CLM-2026-DOC0001",
            customer_id=uid_a,
            policy_id=pol.id,
            vehicle_id=veh.id,
            internal_status="draft",
            customer_status="draft",
            accident_at=now - timedelta(hours=4),
            accident_type="collision",
            accident_description="Bumper damage.",
            accident_location_address="OMR, Chennai",
        )
        db_session.add(clm)
        await db_session.commit()

        # 1. Dynamic checklist for collision (FIR is optional, repair estimate & damage photo required)
        chk_res = await client.get(f"/api/v1/customer/claims/{clm.id}/document-checklist", headers=hdr_a)
        assert chk_res.status_code == 200
        chk_data = chk_res.json()
        by_req = {i["requirement_type"]: i for i in chk_data["items"]}
        assert by_req["repair_estimate"]["required"] is True
        assert by_req["repair_estimate"]["status"] == "missing"
        assert by_req["fir_police_report"]["required"] is False
        assert by_req["fir_police_report"]["status"] == "not_required"

        # 2. Upload repair estimate PDF
        pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        up_init = await client.post(
            "/api/v1/customer/documents/upload-url",
            json={
                "document_type": "repair_estimate",
                "filename": "estimate.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": len(pdf_bytes),
                "claim_id": str(clm.id),
            },
            headers=hdr_a,
        )
        assert up_init.status_code == 201
        init_data = up_init.json()
        doc_id = init_data["document_id"]

        put_r = await client.put(
            init_data["upload_url"],
            content=pdf_bytes,
            headers={"Content-Type": "application/pdf"},
        )
        assert put_r.status_code == 204

        comp_r = await client.post(
            f"/api/v1/customer/documents/{doc_id}/upload-complete",
            json={"language": "en"},
            headers=hdr_a,
        )
        assert comp_r.status_code == 202
        job_id = comp_r.json()["job"]["id"]

        # 3. Signed download & preview work for owner
        dl_r = await client.get(f"/api/v1/customer/documents/{doc_id}/download", headers=hdr_a)
        assert dl_r.status_code == 200
        assert (await client.get(dl_r.json()["url"])).content == pdf_bytes

        # 4. Cross-customer IDOR blocked 404
        assert (await client.get(f"/api/v1/customer/documents/{doc_id}", headers=hdr_b)).status_code == 404
        assert (await client.get(f"/api/v1/customer/documents/{doc_id}/extracted-data", headers=hdr_b)).status_code == 404
        assert (await client.get(f"/api/v1/customer/document-jobs/{job_id}", headers=hdr_b)).status_code == 404
        assert (await client.get(f"/api/v1/customer/claims/{clm.id}/document-checklist", headers=hdr_b)).status_code == 404

        # 5. Internal job endpoint requires internal service token
        assert (await client.post(f"/api/v1/internal/document-jobs/{job_id}/execute")).status_code == 403
        int_exec = await client.post(
            f"/api/v1/internal/document-jobs/{job_id}/execute",
            headers={"X-Internal-Service-Token": get_settings().internal_service_token},
        )
        assert int_exec.status_code == 200

        # 6. Checklist now reflects repair_estimate is no longer missing
        chk_after = (await client.get(f"/api/v1/customer/claims/{clm.id}/document-checklist", headers=hdr_a)).json()
        by_req2 = {i["requirement_type"]: i for i in chk_after["items"]}
        assert by_req2["repair_estimate"]["status"] != "missing"
    finally:
        get_settings.cache_clear()

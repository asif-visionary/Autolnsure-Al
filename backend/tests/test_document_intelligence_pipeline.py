"""Document Intelligence & PaddleOCR Extraction, Customer API & Staff Review Tests."""

import io
from uuid import UUID, uuid4

from httpx import AsyncClient
from PIL import Image, ImageDraw
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.documents.extractor import classify_document, extract_structured_fields
from app.modules.documents.models import DocumentCorrectionRequest, DocumentExtractedField
from app.modules.documents.ocr_provider import OCRLine, OCROutput, OCRPageResult
from app.modules.identity.models import UserRole
from app.modules.staff.models import StaffProfile
from tests.conftest import mint_test_jwt


async def _seed_customer(client: AsyncClient, email: str, phone: str) -> tuple[UUID, dict[str, str]]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, email_verified=True, phone=phone)
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/v1/auth/session-sync", headers=headers)
    assert r.status_code == 200
    return uid, headers


async def _provision_staff(
    client: AsyncClient,
    db: AsyncSession,
    *,
    role: str = "document_verifier",
    email: str = "verifier-docintel@autoinsure.in",
) -> dict[str, str]:
    uid = uuid4()
    token = mint_test_jwt(user_id=uid, email=email, aal="aal2")
    sync = await client.post("/api/v1/auth/session-sync", headers={"Authorization": f"Bearer {token}"})
    assert sync.status_code == 200
    ur = await db.scalar(select(UserRole).where(UserRole.user_id == uid))
    assert ur is not None
    ur.role = role
    db.add(
        StaffProfile(
            id=uid,
            employee_code=f"EMP-{str(uid)[:6].upper()}",
            full_name=f"Test {role}",
            work_email=email,
            insurance_scope="all",
            employment_status="active",
            account_status="active",
            underwriting_authority_limit_paise=0,
            claims_authority_limit_paise=0,
        )
    )
    await db.commit()
    return {"Authorization": f"Bearer {token}"}


def _make_png(lines: list[str]) -> bytes:
    img = Image.new("RGB", (900, 420), color="white")
    draw = ImageDraw.Draw(img)
    y = 30
    for line in lines:
        draw.text((30, y), line, fill="black")
        y += 45
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_driving_licence_rc_and_fir_extraction_masks_sensitive_ids() -> None:
    dl_text = (
        "DRIVING LICENCE\n"
        "DL No: TN0920180012345\n"
        "Name: ARJUN KUMAR\n"
        "Date of Birth: 14/05/1992\n"
        "Issue Date: 10/08/2018\n"
        "Valid Till: 09/08/2038\n"
        "Class of Vehicle: LMV\n"
        "Licensing Authority: RTO CHENNAI SOUTH\n"
    )
    pred_dl, conf_dl = classify_document(dl_text)
    assert pred_dl == "driving_licence"
    assert conf_dl >= 0.55

    dl_ocr = OCROutput(
        provider="paddleocr",
        model_version="paddleocr-3.7.0",
        language="en",
        success=True,
        processing_duration_ms=25,
        pages=[
            OCRPageResult(
                page_number=1,
                lines=[
                    OCRLine(1, line, 0.95, [[0, 0], [100, 0], [100, 20], [0, 20]])
                    for line in dl_text.splitlines()
                ],
                mean_confidence=0.95,
                is_blank=False,
                is_low_resolution=False,
                width=900,
                height=420,
            )
        ],
        page_count=1,
        mean_confidence=0.95,
        full_text_redacted=dl_text,
    )
    dl_fields = {
        f.field_name: f
        for f in extract_structured_fields(document_type="driving_licence", ocr_output=dl_ocr)
    }
    assert dl_fields["driving_licence_number"].extracted_value is not None
    assert dl_fields["driving_licence_number"].extracted_value.endswith("2345")
    assert dl_fields["driving_licence_number"].extracted_value.startswith("****")
    assert "TN0920180012345" not in dl_fields["driving_licence_number"].extracted_value
    assert dl_fields["driving_licence_number"].validation_status == "valid"
    assert dl_fields["holder_name"].extracted_value == "ARJUN KUMAR"
    assert dl_fields["date_of_birth"].extracted_value == "14/05/1992"
    assert dl_fields["validity_date"].extracted_value == "09/08/2038"
    assert dl_fields["vehicle_class"].extracted_value == "LMV"

    rc_text = (
        "CERTIFICATE OF REGISTRATION\n"
        "Registration No: KA01AB1234\n"
        "Chassis No: MA3EW51S000987654\n"
        "Engine No: K12MN1234567\n"
        "Owner Name: PRIYA SHARMA\n"
        "Registration Date: 15/03/2023\n"
        "Vehicle Class: LMV\n"
    )
    rc_ocr = OCROutput(
        provider="paddleocr",
        model_version="paddleocr-3.7.0",
        language="en",
        success=True,
        processing_duration_ms=25,
        pages=[
            OCRPageResult(
                page_number=1,
                lines=[
                    OCRLine(1, line, 0.92, [[0, 0], [100, 0], [100, 20], [0, 20]])
                    for line in rc_text.splitlines()
                ],
                mean_confidence=0.92,
                is_blank=False,
                is_low_resolution=False,
                width=900,
                height=420,
            )
        ],
        page_count=1,
        mean_confidence=0.92,
        full_text_redacted=rc_text,
    )
    rc_fields = {
        f.field_name: f
        for f in extract_structured_fields(document_type="rc_book", ocr_output=rc_ocr)
    }
    assert rc_fields["vin_or_chassis"].extracted_value is not None
    assert rc_fields["vin_or_chassis"].extracted_value.endswith("7654")
    assert rc_fields["vin_or_chassis"].extracted_value.startswith("****")
    assert rc_fields["engine_number"].extracted_value is not None
    assert rc_fields["engine_number"].extracted_value.endswith("4567")
    assert rc_fields["engine_number"].extracted_value.startswith("****")
    assert rc_fields["registered_owner_name"].extracted_value == "PRIYA SHARMA"
    assert rc_fields["registration_date"].extracted_value == "15/03/2023"

    fir_text = (
        "FIRST INFORMATION REPORT\n"
        "FIR No: 123/2026\n"
        "Police Station: ADYAR PS\n"
        "Complainant: VIKRAM RAO\n"
        "Date of Occurrence: 02/12/2026\n"
    )
    fir_ocr = OCROutput(
        provider="paddleocr",
        model_version="paddleocr-3.7.0",
        language="en",
        success=True,
        processing_duration_ms=25,
        pages=[
            OCRPageResult(
                page_number=1,
                lines=[
                    OCRLine(1, line, 0.90, [[0, 0], [100, 0], [100, 20], [0, 20]])
                    for line in fir_text.splitlines()
                ],
                mean_confidence=0.90,
                is_blank=False,
                is_low_resolution=False,
                width=900,
                height=420,
            )
        ],
        page_count=1,
        mean_confidence=0.90,
        full_text_redacted=fir_text,
    )
    fir_fields = {
        f.field_name: f
        for f in extract_structured_fields(document_type="fir_police_report", ocr_output=fir_ocr)
    }
    assert fir_fields["report_reference"].extracted_value == "123/2026"
    assert fir_fields["police_station"].extracted_value == "ADYAR PS"
    assert fir_fields["complainant_name"].extracted_value == "VIKRAM RAO"


async def test_document_processing_customer_endpoints_and_staff_field_review(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch,
) -> None:
    # Mock OCR provider for deterministic fast test execution
    from app.modules.documents.ocr_provider import PaddleOCRProvider

    def _mock_process_document(self, *args, **kwargs) -> OCROutput:
        language = str(kwargs.get("language", "en"))
        raw_text = "DRIVING LICENCE\nDL No: TN0920180012345\nName: ARJUN KUMAR\nValid Till: 09/08/2038"
        return OCROutput(
            provider="paddleocr",
            model_version="paddleocr-3.7.0",
            language=language,
            success=True,
            processing_duration_ms=25,
            pages=[
                OCRPageResult(
                    page_number=1,
                    lines=[
                        OCRLine(1, "DRIVING LICENCE", 0.96, [[0, 0], [10, 0], [10, 10], [0, 10]]),
                        OCRLine(1, "DL No: TN0920180012345", 0.94, [[0, 20], [10, 20], [10, 30], [0, 30]]),
                        OCRLine(1, "Name: ARJUN KUMAR", 0.93, [[0, 40], [10, 40], [10, 50], [0, 50]]),
                        OCRLine(1, "Valid Till: 09/08/2038", 0.91, [[0, 60], [10, 60], [10, 70], [0, 70]]),
                    ],
                    mean_confidence=0.935,
                    is_blank=False,
                    is_low_resolution=False,
                    width=900,
                    height=420,
                )
            ],
            page_count=1,
            mean_confidence=0.935,
            full_text_redacted=raw_text,
        )

    monkeypatch.setattr(PaddleOCRProvider, "process_document", _mock_process_document)

    _, cust_headers = await _seed_customer(client, "docintel-cust@example.com", "+919876500111")
    _, other_headers = await _seed_customer(client, "docintel-other@example.com", "+919876500222")
    staff_headers = await _provision_staff(client, db_session, role="document_verifier")

    png = _make_png(["DRIVING LICENCE", "DL No: TN0920180012345"])
    up_url = await client.post(
        "/api/v1/customer/documents/upload-url",
        headers=cust_headers,
        json={
            "document_type": "driving_licence",
            "filename": "dl_scan.png",
            "mime_type": "image/png",
            "file_size_bytes": len(png),
        },
    )
    assert up_url.status_code == 201
    doc_id = up_url.json()["document_id"]
    put_url = up_url.json()["upload_url"]
    put_path = "/" + put_url.split("://", 1)[1].split("/", 1)[1]
    put_res = await client.put(put_path, content=png, headers=up_url.json()["required_headers"])
    assert put_res.status_code in (200, 204)

    # Trigger OCR via new /documents/{id}/process endpoint
    proc_res = await client.post(
        f"/api/v1/documents/{doc_id}/process",
        headers=cust_headers,
        json={"language": "en"},
    )
    assert proc_res.status_code == 202
    job_id = proc_res.json()["job"]["id"]

    # Execute queued job deterministically on the test session
    exec_res = await client.post(
        f"/api/v1/internal/document-jobs/{job_id}/execute",
        headers={"X-Internal-Service-Token": get_settings().internal_service_token},
    )
    assert exec_res.status_code == 200

    # Check processing status, ocr-results, and extracted-fields via new routes
    st_res = await client.get(f"/api/v1/documents/{doc_id}/processing-status", headers=cust_headers)
    assert st_res.status_code == 200
    assert st_res.json()["processing_status"] == "completed"

    ocr_res = await client.get(f"/api/v1/documents/{doc_id}/ocr-results", headers=cust_headers)
    assert ocr_res.status_code == 200
    assert ocr_res.json()["ocr_provider"] == "paddleocr"

    fields_res = await client.get(f"/api/v1/documents/{doc_id}/extracted-fields", headers=cust_headers)
    assert fields_res.status_code == 200
    fields_list = fields_res.json()
    assert len(fields_list) >= 3
    dl_field = next(f for f in fields_list if f["field_name"] == "driving_licence_number")
    assert dl_field["extracted_value"].endswith("2345")
    assert dl_field["extracted_value"].startswith("****")

    # Cross-customer isolation -> 404
    iso_res = await client.get(f"/api/v1/documents/{doc_id}/ocr-results", headers=other_headers)
    assert iso_res.status_code == 404

    # Customer cannot access staff document verification queue -> 403
    cust_staff_res = await client.get("/api/v1/staff/documents/verification-queue", headers=cust_headers)
    assert cust_staff_res.status_code == 403

    # Staff fetches verification queue and two-panel review detail
    queue_res = await client.get("/api/v1/staff/documents/verification-queue", headers=staff_headers)
    assert queue_res.status_code == 200
    assert any(item["id"] == doc_id for item in queue_res.json())

    rev_res = await client.get(f"/api/v1/staff/documents/{doc_id}/review", headers=staff_headers)
    assert rev_res.status_code == 200
    rev_body = rev_res.json()
    assert rev_body["ocr_provider"] == "paddleocr"
    assert "DRIVING LICENCE" in (rev_body["raw_ocr_text_redacted"] or "")

    # Staff corrects holder_name without overwriting raw extracted_value
    holder_field = next(f for f in rev_body["fields"] if f["field_name"] == "holder_name")
    patch_res = await client.patch(
        f"/api/v1/staff/documents/{doc_id}/fields/{holder_field['id']}",
        headers=staff_headers,
        json={
            "review_status": "corrected",
            "corrected_value": "ARJUN KUMAR S",
            "reason": "Initial missed in OCR",
        },
    )
    assert patch_res.status_code == 200
    patch_body = patch_res.json()
    assert patch_body["correction_recorded"] is True
    assert patch_body["field"]["review_status"] == "corrected"
    assert patch_body["field"]["extracted_value"] == "ARJUN KUMAR"

    # Verify DB preserves raw OCR value and creates DocumentCorrectionRequest
    db_field = await db_session.scalar(select(DocumentExtractedField).where(DocumentExtractedField.id == UUID(holder_field["id"])))
    assert db_field is not None
    assert db_field.extracted_value == "ARJUN KUMAR"
    assert db_field.review_status == "corrected"

    corr_row = await db_session.scalar(select(DocumentCorrectionRequest).where(DocumentCorrectionRequest.document_id == UUID(doc_id)))
    assert corr_row is not None
    assert "ARJUN KUMAR S" in corr_row.notes

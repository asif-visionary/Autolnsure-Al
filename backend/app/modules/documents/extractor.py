"""Document Type Classification, Structured Field Extraction & Cross-Document Consistency Verification (Stages F & G)."""

import re
from dataclasses import dataclass
from typing import Any

from app.modules.documents.ocr_provider import OCRLine, OCROutput
from app.modules.documents.registry import (
    DEFAULT_FIELD_CONFIDENCE_THRESHOLD,
    FIELD_CONFIDENCE_THRESHOLDS,
)


@dataclass(frozen=True)
class ExtractedFieldCandidate:
    field_name: str
    extracted_value: str
    data_type: str
    confidence: float
    page_number: int
    bounding_coordinates: list[list[float]] | None
    extraction_method: str
    validation_status: str  # valid | invalid | unverified


@dataclass(frozen=True)
class VerificationCheckResult:
    verification_type: str
    verification_status: str
    validation_rule: str
    result_summary: str
    source_reference: str | None = None


_CLASSIFICATION_SIGNATURES: dict[str, tuple[tuple[str, float], ...]] = {
    "policy_pdf": (
        ("policy number", 0.30),
        ("policy schedule", 0.25),
        ("insured declared value", 0.25),
        ("idv", 0.15),
        ("period of insurance", 0.20),
        ("comprehensive", 0.10),
        ("third party", 0.10),
    ),
    "rc_book": (
        ("registration certificate", 0.35),
        ("certificate of registration", 0.35),
        ("chassis no", 0.25),
        ("engine no", 0.20),
        ("registering authority", 0.25),
        ("form 23", 0.25),
        ("fuel used", 0.15),
    ),
    "garage_invoice": (
        ("tax invoice", 0.35),
        ("gstin", 0.20),
        ("invoice no", 0.25),
        ("labour charges", 0.20),
        ("grand total", 0.15),
        ("bill to", 0.15),
    ),
    "repair_estimate": (
        ("repair estimate", 0.40),
        ("proforma", 0.25),
        ("estimated cost", 0.25),
        ("estimate no", 0.25),
        ("parts", 0.10),
        ("labour", 0.10),
    ),
    "fir_police_report": (
        ("first information report", 0.40),
        ("fir no", 0.30),
        ("police station", 0.25),
        ("gd entry", 0.25),
        ("ipc", 0.15),
        ("bns", 0.15),
    ),
    "accident_report": (
        ("accident report", 0.35),
        ("incident date", 0.20),
        ("spot panchnama", 0.25),
        ("motor accident", 0.20),
    ),
    "surveyor_report": (
        ("surveyor", 0.35),
        ("survey report", 0.35),
        ("assessed amount", 0.25),
        ("loss assessment", 0.25),
    ),
    "driving_licence": (
        ("driving licence", 0.40),
        ("driving license", 0.40),
        ("dl no", 0.30),
        ("non-transport", 0.20),
        ("valid till", 0.20),
        ("date of birth", 0.15),
        ("issuing authority", 0.20),
    ),
}


def classify_document(text: str) -> tuple[str, float]:
    """Classify OCR text into a document category with explicit 'unknown' fallback."""
    lower = text.lower()
    if not lower.strip():
        return "unknown", 0.0

    scores: dict[str, float] = {}
    for doc_type, signals in _CLASSIFICATION_SIGNATURES.items():
        score = 0.0
        for phrase, weight in signals:
            if phrase in lower:
                score += weight
        scores[doc_type] = min(round(score, 4), 0.99)

    best_type = max(scores, key=lambda k: scores[k])
    best_score = scores[best_type]
    if best_score < 0.35:
        return "unknown", best_score
    return best_type, best_score


_REG_NO_RE = re.compile(r"\b([A-Z]{2}[\s-]?\d{1,2}[\s-]?[A-Z]{0,3}[\s-]?\d{4}|\d{2}[\s-]?BH[\s-]?\d{4}[\s-]?[A-Z]{1,2})\b")
_POLICY_NO_RE = re.compile(r"(?:Policy\s*(?:No|Number|#)[:\s-]*)([A-Z0-9/-]{6,32})", re.IGNORECASE)
_INVOICE_NO_RE = re.compile(r"(?:Invoice|Estimate|Bill)\s*(?:No|Number|#)[:\s-]*([A-Z0-9/-]{4,32})", re.IGNORECASE)
_FIR_NO_RE = re.compile(r"(?:FIR|Report|GD)\s*(?:No|Number|#)[:\s-]*([A-Z0-9/-]{3,32})", re.IGNORECASE)
_DATE_RE = re.compile(r"\b(\d{2}[/-]\d{2}[/-]\d{4}|\d{4}-\d{2}-\d{2})\b")
_AMOUNT_RE = re.compile(r"(?:INR|Rs\.?|₹)\s*([0-9,]+(?:\.\d{1,2})?)", re.IGNORECASE)
_CHASSIS_RE = re.compile(r"(?:Chassis|VIN)\s*(?:No|Number)?[:\s-]*([A-HJ-NPR-Z0-9]{8,17})", re.IGNORECASE)
_ENGINE_RE = re.compile(r"(?:Engine)\s*(?:No|Number)?[:\s-]*([A-Z0-9]{6,17})", re.IGNORECASE)
_DL_NO_RE = re.compile(r"\b([A-Z]{2}[-\s]?\d{2}[-\s]?(?:19|20)\d{2}[-\s]?\d{6,8})\b")


def _find_line_for_match(lines: list[OCRLine], needle: str) -> OCRLine | None:
    n_low = needle.lower()
    for ln in lines:
        if n_low in ln.text.lower():
            return ln
    return lines[0] if lines else None


def _parse_money_to_str(raw_num: str) -> str | None:
    cleaned = raw_num.replace(",", "").strip()
    try:
        val = float(cleaned)
        if val <= 0 or val > 1_000_000_000:
            return None
        return f"{val:.2f}"
    except ValueError:
        return None


def extract_structured_fields(
    *,
    document_type: str,
    ocr_output: OCROutput,
) -> list[ExtractedFieldCandidate]:
    """Extract structured, field-confidence-annotated fields from OCR output."""
    all_lines: list[OCRLine] = [ln for p in ocr_output.pages for ln in p.lines]
    full_text = ocr_output.full_text_redacted
    if not full_text.strip():
        return []

    fields: list[ExtractedFieldCandidate] = []

    def _add(
        name: str,
        value: str,
        dtype: str,
        matched_line: OCRLine | None,
        valid: bool = True,
    ) -> None:
        conf = matched_line.confidence if matched_line else ocr_output.mean_confidence
        fields.append(
            ExtractedFieldCandidate(
                field_name=name,
                extracted_value=value,
                data_type=dtype,
                confidence=round(float(conf), 4),
                page_number=matched_line.page_number if matched_line else 1,
                bounding_coordinates=matched_line.bbox if matched_line and matched_line.bbox else None,
                extraction_method="paddleocr_regex",
                validation_status="valid" if valid else "invalid",
            )
        )

    # Registration number (common across policy, RC, invoice, accident report)
    reg_m = _REG_NO_RE.search(full_text.upper())
    if reg_m:
        raw_reg = re.sub(r"[\s-]+", "", reg_m.group(1))
        _add("registration_number", raw_reg, "string", _find_line_for_match(all_lines, reg_m.group(1)))

    if document_type in ("policy_pdf", "policy_schedule", "policy_endorsement", "renewal_document"):
        pol_m = _POLICY_NO_RE.search(full_text)
        if pol_m:
            _add("policy_number", pol_m.group(1).strip(), "string", _find_line_for_match(all_lines, pol_m.group(1)))
        dates = _DATE_RE.findall(full_text)
        if len(dates) >= 1:
            _add("policy_start_date", dates[0], "date", _find_line_for_match(all_lines, dates[0]))
        if len(dates) >= 2:
            _add("policy_expiry_date", dates[1], "date", _find_line_for_match(all_lines, dates[1]))
        for kw, fname in (("idv", "idv_amount"), ("premium", "premium_amount"), ("deductible", "deductible_amount")):
            for ln in all_lines:
                if kw in ln.text.lower():
                    am = _AMOUNT_RE.search(ln.text)
                    if am:
                        parsed = _parse_money_to_str(am.group(1))
                        if parsed:
                            _add(fname, parsed, "currency_inr", ln)
                            break

    elif document_type in ("repair_estimate", "garage_invoice"):
        inv_m = _INVOICE_NO_RE.search(full_text)
        if inv_m:
            _add("invoice_number", inv_m.group(1).strip(), "string", _find_line_for_match(all_lines, inv_m.group(1)))
        dates = _DATE_RE.findall(full_text)
        if dates:
            _add("invoice_date", dates[0], "date", _find_line_for_match(all_lines, dates[0]))
        for kw, fname in (
            ("total", "total_amount"),
            ("labour", "labour_charges"),
            ("tax", "tax_amount"),
            ("gst", "tax_amount"),
        ):
            for ln in all_lines:
                if kw in ln.text.lower():
                    am = _AMOUNT_RE.search(ln.text)
                    if am:
                        parsed = _parse_money_to_str(am.group(1))
                        if parsed:
                            _add(fname, parsed, "currency_inr", ln)
                            break

    elif document_type in ("rc_book", "purchase_invoice"):
        ch_m = _CHASSIS_RE.search(full_text)
        if ch_m:
            val = ch_m.group(1).strip()
            masked = f"{'*' * max(0, len(val) - 4)}{val[-4:]}"
            _add("vin_or_chassis", masked, "masked_identifier", _find_line_for_match(all_lines, ch_m.group(1)))
        eng_m = _ENGINE_RE.search(full_text)
        if eng_m:
            eval_s = eng_m.group(1).strip()
            masked_eng = f"{'*' * max(0, len(eval_s) - 4)}{eval_s[-4:]}"
            _add("engine_number", masked_eng, "masked_identifier", _find_line_for_match(all_lines, eng_m.group(1)))
        for kw, fname in (
            ("owner", "registered_owner_name"),
            ("fuel", "fuel_type"),
            ("maker", "manufacturer"),
            ("manufacturer", "manufacturer"),
            ("model", "model"),
            ("vehicle class", "vehicle_class"),
        ):
            for ln in all_lines:
                if kw in ln.text.lower() and ":" in ln.text:
                    part = ln.text.split(":", 1)[1].strip()
                    if part:
                        _add(fname, part[:80], "string", ln)
                        break
        dates = _DATE_RE.findall(full_text)
        if dates:
            _add("registration_date", dates[0], "date", _find_line_for_match(all_lines, dates[0]))

    elif document_type in ("driving_licence",):
        dl_m = _DL_NO_RE.search(full_text.upper())
        if dl_m:
            dl_val = re.sub(r"[\s-]+", "", dl_m.group(1))
            masked_dl = f"{'*' * max(0, len(dl_val) - 4)}{dl_val[-4:]}"
            _add("driving_licence_number", masked_dl, "masked_identifier", _find_line_for_match(all_lines, dl_m.group(1)))
        for kw, fname in (
            ("name", "holder_name"),
            ("authority", "issuing_authority"),
            ("class", "vehicle_class"),
        ):
            for ln in all_lines:
                if kw in ln.text.lower() and ":" in ln.text:
                    part = ln.text.split(":", 1)[1].strip()
                    if part:
                        _add(fname, part[:80], "string", ln)
                        break
        dates = _DATE_RE.findall(full_text)
        if len(dates) >= 1:
            _add("date_of_birth", dates[0], "date", _find_line_for_match(all_lines, dates[0]))
        if len(dates) >= 2:
            _add("issue_date", dates[1], "date", _find_line_for_match(all_lines, dates[1]))
        if len(dates) >= 3:
            _add("validity_date", dates[2], "date", _find_line_for_match(all_lines, dates[2]))

    elif document_type in ("fir_police_report", "accident_report"):
        rep_m = _FIR_NO_RE.search(full_text)
        if rep_m:
            _add("report_reference", rep_m.group(1).strip(), "string", _find_line_for_match(all_lines, rep_m.group(1)))
        for kw, fname in (("police station", "police_station"), ("complainant", "complainant_name")):
            for ln in all_lines:
                if kw in ln.text.lower() and ":" in ln.text:
                    part = ln.text.split(":", 1)[1].strip()
                    if part:
                        _add(fname, part[:80], "string", ln)
                        break
        dates = _DATE_RE.findall(full_text)
        if dates:
            _add("incident_date", dates[0], "date", _find_line_for_match(all_lines, dates[0]))

    return fields


def evaluate_document_consistency(
    *,
    declared_type: str,
    predicted_type: str,
    classification_confidence: float,
    ocr_output: OCROutput,
    extracted_fields: list[ExtractedFieldCandidate],
    expected_policy_number: str | None = None,
    expected_registration_number: str | None = None,
    is_duplicate_hash: bool = False,
) -> tuple[str, list[VerificationCheckResult]]:
    """Run deterministic cross-document consistency checks (never marks 'verified_by_authorized_reviewer')."""
    checks: list[VerificationCheckResult] = []
    has_mismatch = False
    has_low_conf = False

    if not ocr_output.success:
        checks.append(
            VerificationCheckResult(
                verification_type="ocr_execution",
                verification_status="verification_unavailable",
                validation_rule="OCR_EXECUTION_REQUIRED",
                result_summary=ocr_output.safe_error_message or "OCR could not process this document.",
            )
        )
        return "verification_unavailable", checks

    if all(p.is_blank for p in ocr_output.pages):
        checks.append(
            VerificationCheckResult(
                verification_type="readability",
                verification_status="low_confidence",
                validation_rule="NON_BLANK_CONTENT",
                result_summary="No readable text was detected in the uploaded document.",
            )
        )
        return "low_confidence", checks

    if is_duplicate_hash:
        checks.append(
            VerificationCheckResult(
                verification_type="duplicate_check",
                verification_status="review_required",
                validation_rule="DUPLICATE_SHA256_DETECTION",
                result_summary="An identical file hash already exists in your document vault.",
            )
        )
        has_mismatch = True

    if predicted_type != "unknown" and predicted_type != declared_type and classification_confidence >= 0.55:
        checks.append(
            VerificationCheckResult(
                verification_type="category_classification",
                verification_status="mismatch_detected",
                validation_rule="DECLARED_VS_CLASSIFIED_TYPE",
                result_summary=(
                    f"Uploaded document appears to match '{predicted_type}' "
                    f"(confidence {classification_confidence:.0%}) rather than '{declared_type}'."
                ),
            )
        )
        has_mismatch = True

    field_map: dict[str, ExtractedFieldCandidate] = {f.field_name: f for f in extracted_fields}

    # Field-level confidence checks using field-specific thresholds
    for f in extracted_fields:
        threshold = FIELD_CONFIDENCE_THRESHOLDS.get(f.field_name, DEFAULT_FIELD_CONFIDENCE_THRESHOLD)
        if f.confidence < threshold:
            has_low_conf = True
            checks.append(
                VerificationCheckResult(
                    verification_type="field_confidence",
                    verification_status="low_confidence",
                    validation_rule=f"MIN_CONFIDENCE_{f.field_name.upper()}",
                    result_summary=f"Field '{f.field_name}' extracted with low confidence ({f.confidence:.0%} < {threshold:.0%}).",
                )
            )

    if expected_registration_number and "registration_number" in field_map:
        ext_reg = re.sub(r"[\s-]+", "", field_map["registration_number"].extracted_value.upper())
        exp_reg = re.sub(r"[\s-]+", "", expected_registration_number.upper())
        if ext_reg != exp_reg:
            has_mismatch = True
            checks.append(
                VerificationCheckResult(
                    verification_type="cross_record_consistency",
                    verification_status="mismatch_detected",
                    validation_rule="VEHICLE_REGISTRATION_MATCH",
                    result_summary="Extracted vehicle registration number does not match the associated vehicle.",
                    source_reference="vehicle_record",
                )
            )
        else:
            checks.append(
                VerificationCheckResult(
                    verification_type="cross_record_consistency",
                    verification_status="automated_checks_passed",
                    validation_rule="VEHICLE_REGISTRATION_MATCH",
                    result_summary="Extracted vehicle registration number matches the associated vehicle.",
                    source_reference="vehicle_record",
                )
            )

    if expected_policy_number and "policy_number" in field_map:
        ext_pol = field_map["policy_number"].extracted_value.strip().upper()
        exp_pol = expected_policy_number.strip().upper()
        if ext_pol != exp_pol:
            has_mismatch = True
            checks.append(
                VerificationCheckResult(
                    verification_type="cross_record_consistency",
                    verification_status="mismatch_detected",
                    validation_rule="POLICY_NUMBER_MATCH",
                    result_summary="Extracted policy number does not match the linked policy.",
                    source_reference="policy_record",
                )
            )
        else:
            checks.append(
                VerificationCheckResult(
                    verification_type="cross_record_consistency",
                    verification_status="automated_checks_passed",
                    validation_rule="POLICY_NUMBER_MATCH",
                    result_summary="Extracted policy number matches the linked policy.",
                    source_reference="policy_record",
                )
            )

    if has_mismatch:
        return "mismatch_detected", checks
    if has_low_conf:
        return "low_confidence", checks
    if not checks:
        checks.append(
            VerificationCheckResult(
                verification_type="automated_pipeline",
                verification_status="source_verification_pending",
                validation_rule="OCR_EXTRACTION_ONLY",
                result_summary="Document processed by OCR; awaiting authorized reviewer or provider verification.",
            )
        )
        return "source_verification_pending", checks
    return "automated_checks_passed", checks


def compute_ocr_summary_metrics(ocr_output: OCROutput) -> dict[str, Any]:
    return {
        "page_count": ocr_output.page_count,
        "mean_confidence": ocr_output.mean_confidence,
        "processing_duration_ms": ocr_output.processing_duration_ms,
        "any_blank_page": any(p.is_blank for p in ocr_output.pages),
        "any_low_resolution_page": any(p.is_low_resolution for p in ocr_output.pages),
    }

"""Feature extraction and data-provenance pipeline for Motor Insurance ML inference."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claims.models import ClaimDamageDetail
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import Document, DocumentExtractedField
from app.modules.intelligence.features import build_features_from_claim_records

_AMOUNT_DIGITS_RE = re.compile(r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)")


@dataclass(frozen=True)
class MotorMLFeatureBundle:
    claim_id: UUID
    customer_id: UUID
    claim_version: int
    prediction_features: dict[str, Any]
    prediction_valid: bool
    prediction_invalid_reasons: list[str]
    fraud_features: dict[str, Any]
    reserve_inputs: dict[str, Any]
    data_provenance: dict[str, str]
    missing_required_fields: list[str]
    ocr_completed_count: int


async def extract_motor_claim_features(db: AsyncSession, claim_id: UUID) -> MotorMLFeatureBundle | None:
    claim = await db.scalar(select(Claim).where(Claim.id == claim_id))
    if claim is None:
        return None

    vehicle = await db.scalar(select(Vehicle).where(Vehicle.id == claim.vehicle_id))
    policy = await db.scalar(select(Policy).where(Policy.id == claim.policy_id))
    damages = (
        await db.scalars(select(ClaimDamageDetail).where(ClaimDamageDetail.claim_id == claim.id))
    ).all()
    docs = (
        await db.scalars(select(Document).where(Document.claim_id == claim.id, Document.deleted_at.is_(None)))
    ).all()

    missing: list[str] = []
    if vehicle is None:
        missing.append("vehicle")
    if policy is None:
        missing.append("policy")
    if vehicle is None or policy is None:
        return MotorMLFeatureBundle(
            claim_id=claim.id,
            customer_id=claim.customer_id,
            claim_version=claim.version,
            prediction_features={},
            prediction_valid=False,
            prediction_invalid_reasons=["Missing associated vehicle or policy record."],
            fraud_features={},
            reserve_inputs={"claim_id": str(claim.id)},
            data_provenance={},
            missing_required_fields=missing,
            ocr_completed_count=0,
        )

    ocr_completed_count = sum(1 for d in docs if d.processing_status == "completed")

    # Inspect verified/valid OCR repair estimate if available (never treat unverified OCR as authoritative)
    ocr_repair_estimate_paise: int | None = None
    doc_ids = [d.id for d in docs]
    if doc_ids:
        est_fields = (
            await db.scalars(
                select(DocumentExtractedField).where(
                    DocumentExtractedField.document_id.in_(doc_ids),
                    DocumentExtractedField.field_name.in_(("repair_estimate_amount", "invoice_total_amount")),
                    DocumentExtractedField.validation_status == "valid",
                )
            )
        ).all()
        for ef in est_fields:
            if ef.review_status == "rejected" or not ef.extracted_value:
                continue
            m = _AMOUNT_DIGITS_RE.search(ef.extracted_value)
            if m:
                try:
                    val_inr = float(m.group(1).replace(",", ""))
                    if val_inr > 0:
                        ocr_repair_estimate_paise = int(round(val_inr * 100))
                        break
                except ValueError:
                    continue

    effective_est_paise = claim.customer_estimated_amount_paise or ocr_repair_estimate_paise
    third_party = bool((claim.third_party_details_json or {}).get("third_party_involved"))
    total_deductible_paise = (
        (policy.compulsory_deductible_paise or 0) + (policy.voluntary_deductible_paise or 0)
    ) or None

    feat_res = build_features_from_claim_records(
        manufacturing_year=vehicle.manufacturing_year,
        vehicle_category=vehicle.vehicle_category,
        fuel_type=vehicle.fuel_type,
        policy_type=policy.policy_type,
        policy_deductible_paise=total_deductible_paise,
        policy_idv_paise=policy.idv_paise,
        accident_type=claim.accident_type,
        damage_categories=[d.damage_category for d in damages],
        third_party_involved=third_party,
        customer_estimated_amount_paise=effective_est_paise,
    )

    cust_claim_count = int(
        await db.scalar(select(func.count()).select_from(Claim).where(Claim.customer_id == claim.customer_id))
        or 1
    )
    days_from_start = 30.0
    if policy.effective_from and claim.accident_at:
        eff = policy.effective_from.replace(tzinfo=UTC) if policy.effective_from.tzinfo is None else policy.effective_from
        acc = claim.accident_at.replace(tzinfo=UTC) if claim.accident_at.tzinfo is None else claim.accident_at
        days_from_start = max(0.0, (acc - eff).total_seconds() / 86400.0)

    idv_paise = policy.idv_paise if policy.idv_paise and policy.idv_paise > 0 else 500_000_00
    est_paise = int(effective_est_paise or 0)
    ratio = float(est_paise) / float(max(idv_paise, 1))

    fraud_features = {
        "claim_to_idv_ratio": round(ratio, 4),
        "days_from_policy_inception": round(days_from_start, 2),
        "claim_frequency": cust_claim_count,
        "estimated_amount_paise": est_paise,
        "policy_idv_paise": idv_paise,
        "fraud_review_flagged": bool(claim.fraud_review_flagged),
    }

    reserve_inputs = {
        "claim_id": str(claim.id),
        "customer_estimated_amount_paise": claim.customer_estimated_amount_paise,
        "ocr_repair_estimate_paise": ocr_repair_estimate_paise,
    }

    provenance = {
        "policy_and_idv": "authoritative_policy_records",
        "vehicle_specs": "authoritative_vehicle_records",
        "incident_and_damages": "customer_declared",
        "repair_estimate": (
            "customer_declared"
            if claim.customer_estimated_amount_paise
            else ("ocr_extracted" if ocr_repair_estimate_paise else "not_provided")
        ),
    }

    invalid_reasons = feat_res.missing_reasons + feat_res.out_of_distribution_reasons
    return MotorMLFeatureBundle(
        claim_id=claim.id,
        customer_id=claim.customer_id,
        claim_version=claim.version,
        prediction_features=feat_res.features,
        prediction_valid=feat_res.valid,
        prediction_invalid_reasons=invalid_reasons,
        fraud_features=fraud_features,
        reserve_inputs=reserve_inputs,
        data_provenance=provenance,
        missing_required_fields=[],
        ocr_completed_count=ocr_completed_count,
    )

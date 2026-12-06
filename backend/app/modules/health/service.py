"""Service layer for Health Insurance catalogue, estimator, policies, claims, OCR, tax, and AI."""

import base64
import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.health.models import (
    HealthAuditLog,
    HealthClaimDocument,
    HealthInsuranceClaim,
    HealthInsurancePolicy,
    HealthInsuranceProduct,
    HealthInsuranceQuote,
    HealthInsuredMember,
)
from app.modules.health.schemas import (
    AdminHealthProductUpsertRequest,
    HealthAssistantChatResponse,
    HealthClaimCreateRequest,
    HealthClaimDocumentResponse,
    HealthClaimResponse,
    HealthMemberInput,
    HealthPolicyApplyRequest,
    HealthPolicyResponse,
    HealthProductResponse,
    HealthQuoteEstimateRequest,
    HealthQuoteEstimateResponse,
    HealthRecommendationItem,
    HealthTaxEstimateRequest,
    HealthTaxEstimateResponse,
)

ALLOWED_DOC_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
}
MAX_HEALTH_DOC_BYTES = 10 * 1024 * 1024

REFERENCE_PRODUCTS: list[dict[str, Any]] = [
    {
        "code": "HLTH-IND-REF-01",
        "name": "AutoInsure Reference Individual Health Plan",
        "insurer_name": "Reference Schedule (Demo)",
        "product_type": "individual",
        "min_sum_insured_paise": 30_000_000,  # ₹3L
        "max_sum_insured_paise": 500_000_000,  # ₹50L
        "min_entry_age": 18,
        "max_entry_age": 65,
        "policy_duration_months": 12,
        "copayment_percent": 0,
        "room_rent_limit": "Single Private AC Room (No sub-limit on standard room)",
        "icu_limit": "At actuals up to Sum Insured",
        "initial_waiting_days": 30,
        "ped_waiting_months": 36,
        "specific_disease_waiting_months": 24,
        "pre_hospitalisation_days": 60,
        "post_hospitalisation_days": 90,
        "daycare_covered": True,
        "ambulance_limit_paise": 300_000,
        "ayush_covered": True,
        "modern_treatment_covered": True,
        "ncb_summary": "10%–50% cumulative bonus on claim-free renewals",
        "network_hospitals_info": "Configurable insurer cashless network",
        "exclusions_json": [
            "Cosmetic procedures unless accident-related",
            "Self-inflicted injury or substance abuse",
            "Waiting-period conditions before completion",
        ],
        "renewal_conditions": "Lifetime renewability subject to continuous renewal before grace expiry.",
        "base_annual_rate_bps": 150,
        "source_reference": "AutoInsure AI Reference Health Schedule",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "HLTH-FAM-REF-01",
        "name": "AutoInsure Reference Family Floater Plan",
        "insurer_name": "Reference Schedule (Demo)",
        "product_type": "family_floater",
        "min_sum_insured_paise": 50_000_000,  # ₹5L
        "max_sum_insured_paise": 1_000_000_000,  # ₹1 Cr
        "min_entry_age": 18,
        "max_entry_age": 65,
        "policy_duration_months": 12,
        "copayment_percent": 0,
        "room_rent_limit": "Single Private AC Room",
        "icu_limit": "At actuals up to Sum Insured",
        "initial_waiting_days": 30,
        "ped_waiting_months": 36,
        "specific_disease_waiting_months": 24,
        "pre_hospitalisation_days": 60,
        "post_hospitalisation_days": 180,
        "daycare_covered": True,
        "ambulance_limit_paise": 500_000,
        "ayush_covered": True,
        "modern_treatment_covered": True,
        "ncb_summary": "Shared Sum Insured with cumulative NCB on claim-free years",
        "network_hospitals_info": "Multi-city cashless hospital network (subject to insurer)",
        "exclusions_json": [
            "Non-allopathic experimental therapy outside AYUSH",
            "Maternity waiting period unless specifically endorsed",
        ],
        "renewal_conditions": "Lifetime renewability; eldest member age drives underwriting.",
        "base_annual_rate_bps": 165,
        "source_reference": "AutoInsure AI Reference Health Schedule",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "HLTH-PAR-REF-01",
        "name": "AutoInsure Reference Parents Care Plan",
        "insurer_name": "Reference Schedule (Demo)",
        "product_type": "parents",
        "min_sum_insured_paise": 50_000_000,
        "max_sum_insured_paise": 500_000_000,
        "min_entry_age": 45,
        "max_entry_age": 80,
        "policy_duration_months": 12,
        "copayment_percent": 10,
        "room_rent_limit": "1%–2% of Sum Insured or Single Standard Room",
        "icu_limit": "Up to 2% of Sum Insured per day",
        "initial_waiting_days": 30,
        "ped_waiting_months": 24,
        "specific_disease_waiting_months": 24,
        "pre_hospitalisation_days": 30,
        "post_hospitalisation_days": 60,
        "daycare_covered": True,
        "ambulance_limit_paise": 250_000,
        "ayush_covered": True,
        "modern_treatment_covered": True,
        "ncb_summary": "10% renewal bonus subject to policy wording",
        "network_hospitals_info": "Dedicated cashless hospital network",
        "exclusions_json": [
            "Pre-existing conditions during waiting period",
            "Domiciliary exclusions as per insurer schedule",
        ],
        "renewal_conditions": "Lifetime renewability; medical underwriting may apply above age 60.",
        "base_annual_rate_bps": 280,
        "source_reference": "AutoInsure AI Reference Parents Health Schedule",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "HLTH-SNR-REF-01",
        "name": "AutoInsure Reference Senior Citizen Plan",
        "insurer_name": "Reference Schedule (Demo)",
        "product_type": "senior_citizen",
        "min_sum_insured_paise": 30_000_000,
        "max_sum_insured_paise": 250_000_000,
        "min_entry_age": 60,
        "max_entry_age": 85,
        "policy_duration_months": 12,
        "copayment_percent": 20,
        "room_rent_limit": "1% of Sum Insured per day (subject to policy sub-limits)",
        "icu_limit": "2% of Sum Insured per day",
        "initial_waiting_days": 30,
        "ped_waiting_months": 24,
        "specific_disease_waiting_months": 24,
        "pre_hospitalisation_days": 30,
        "post_hospitalisation_days": 60,
        "daycare_covered": True,
        "ambulance_limit_paise": 200_000,
        "ayush_covered": True,
        "modern_treatment_covered": True,
        "ncb_summary": "5%–10% NCB subject to senior citizen wording",
        "network_hospitals_info": "Cashless hospitals subject to pre-policy medical check-up",
        "exclusions_json": [
            "20% mandatory co-payment on admissible claims",
            "Sub-limits on cataract and joint replacement",
        ],
        "renewal_conditions": "Lifetime renewability; pre-policy medical screening required.",
        "base_annual_rate_bps": 360,
        "source_reference": "AutoInsure AI Reference Senior Citizen Schedule",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "HLTH-AROGYA-REF-01",
        "name": "Arogya Sanjeevani Standard Health Insurance (Reference)",
        "insurer_name": "Standard IRDAI Reference Product",
        "product_type": "arogya_sanjeevani",
        "min_sum_insured_paise": 5_000_000,  # ₹50,000
        "max_sum_insured_paise": 100_000_000,  # ₹10,00,000
        "min_entry_age": 18,
        "max_entry_age": 65,
        "policy_duration_months": 12,
        "copayment_percent": 5,
        "room_rent_limit": "2% of Sum Insured per day (subject to stated maximum ₹5,000/day)",
        "icu_limit": "5% of Sum Insured per day (subject to stated maximum ₹10,000/day)",
        "initial_waiting_days": 30,
        "ped_waiting_months": 48,
        "specific_disease_waiting_months": 24,
        "pre_hospitalisation_days": 30,
        "post_hospitalisation_days": 60,
        "daycare_covered": True,
        "ambulance_limit_paise": 200_000,
        "ayush_covered": True,
        "modern_treatment_covered": True,
        "ncb_summary": "5% cumulative bonus per claim-free year up to 50%",
        "network_hospitals_info": "Standard cashless hospital network (verify with issuing insurer)",
        "exclusions_json": [
            "5% co-payment on admissible claim amounts",
            "48-month pre-existing disease waiting period in reference wording",
            "Cataract subject to stated waiting period and sub-limit",
        ],
        "renewal_conditions": "One-year policy term with lifetime renewability subject to terms.",
        "base_annual_rate_bps": 140,
        "source_reference": "Supplied Arogya Sanjeevani Reference Material (Non-Live)",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "HLTH-TOPUP-REF-01",
        "name": "AutoInsure Reference Super Top-Up Plan",
        "insurer_name": "Reference Schedule (Demo)",
        "product_type": "super_top_up",
        "min_sum_insured_paise": 100_000_000,
        "max_sum_insured_paise": 1_000_000_000,
        "min_entry_age": 18,
        "max_entry_age": 75,
        "policy_duration_months": 12,
        "copayment_percent": 0,
        "room_rent_limit": "No room-rent restriction above aggregate deductible",
        "icu_limit": "At actuals above aggregate deductible",
        "initial_waiting_days": 30,
        "ped_waiting_months": 36,
        "specific_disease_waiting_months": 24,
        "pre_hospitalisation_days": 60,
        "post_hospitalisation_days": 90,
        "daycare_covered": True,
        "ambulance_limit_paise": 300_000,
        "ayush_covered": True,
        "modern_treatment_covered": True,
        "ncb_summary": "Aggregate deductible applies once per policy year",
        "network_hospitals_info": "Cashless network above deductible threshold",
        "exclusions_json": [
            "Expenses below the chosen aggregate annual deductible",
        ],
        "renewal_conditions": "Lifetime renewability; complements base corporate/individual cover.",
        "base_annual_rate_bps": 65,
        "source_reference": "AutoInsure AI Reference Super Top-Up Schedule",
        "last_verified_date": "2026-12-01",
    },
]

HEALTH_KB_ENTRIES = [
    {
        "keywords": ("family floater", "floater", "parents", "share"),
        "en": "A Family Floater policy provides one shared Sum Insured for eligible family members (self, spouse, dependent children, and dependent parents where permitted). Adding older parents increases premium because pricing follows the eldest member's age.",
        "ta": "குடும்ப மிதவை (Family Floater) காப்பீட்டில் ஒரே காப்பீட்டுத் தொகையை குடும்ப உறுப்பினர்கள் பகிர்ந்து கொள்ளலாம். பெற்றோரின் வயது அதிகமாக இருந்தால், தனிப் பெற்றோர் திட்டத்தை ஒப்பிடுவது சிறந்தது.",
        "source": "AutoInsure AI Health Knowledge Base — Family Floater Guide",
    },
    {
        "keywords": ("arogya", "sanjeevani", "room rent", "co-pay", "copay"),
        "en": "In the Arogya Sanjeevani reference wording, Sum Insured ranges from ₹50,000 to ₹10,00,000 with a 5% co-payment, 2% daily room-rent limit, 5% ICU limit, 30-day pre-hospitalisation, and 60-day post-hospitalisation, subject to issuing insurer verification.",
        "ta": "ஆரோக்கிய சஞ்சீவனி திட்டத்தில் ₹50,000 முதல் ₹10,00,000 வரை காப்பீட்டுத் தொகை, 5% இணை-கட்டணம் (co-payment), 2% அறை வாடகை வரம்பு மற்றும் 30/60 நாள் மருத்துவமனை முன்/பின் செலவுகள் உள்ளன.",
        "source": "Arogya Sanjeevani Standard Reference Wording",
    },
    {
        "keywords": ("waiting", "diabetes", "ped", "pre-existing"),
        "en": "Health policies typically carry a 30-day initial waiting period (accidents exempt), 24-month specific disease waiting period, and 24–48 month Pre-Existing Disease (PED) waiting period (48 months in the Arogya Sanjeevani reference). Always disclose existing conditions accurately.",
        "ta": "மருத்துவக் காப்பீட்டில் ஆரம்ப 30 நாள் காத்திருப்பு காலமும் (விபத்துகளுக்கு விலக்கு), சர்க்கரை நோய் போன்ற முன்பே உள்ள நோய்களுக்கு (PED) 24 முதல் 48 மாதங்கள் வரை காத்திருப்பு காலமும் இருக்கும்.",
        "source": "AutoInsure AI Health Waiting Period Guide",
    },
    {
        "keywords": ("80d", "80c", "tax", "deduction", "evlo"),
        "en": "Under the Old Tax Regime, Section 80D permits deductions for eligible health insurance premiums (up to ₹25,000 for self/family below 60, or ₹50,000 for senior citizens, plus an additional ₹25,000/₹50,000 for parents), and Section 80C covers qualifying investments up to ₹1,50,000. Under the New Tax Regime, 80D/80C deductions generally do not apply.",
        "ta": "பழைய வரி முறையில் (Old Tax Regime), பிரிவு 80D கீழ் மருத்துவக் காப்பீட்டு பிரீமியத்திற்கு ₹25,000 (மூத்த குடிமக்களுக்கு ₹50,000) வரை வரி விலக்கு பெறலாம்; புதிய வரி முறையில் இது பொதுவாகப் பொருந்தாது.",
        "source": "Income Tax Act Section 80D / 80C Informational Guide",
    },
    {
        "keywords": ("claim", "reimbursement", "cashless", "surgery", "அறுவை", "மருத்துவ"),
        "en": "Eligible inpatient hospitalisation and daycare surgeries are covered under Cashless (at network hospitals with pre-authorization) or Reimbursement (submit hospital bills, discharge summary, prescriptions, and diagnostic reports). AutoInsure AI submits records to your insurer workflow and never auto-approves claims.",
        "ta": "மருத்துவமனையில் தங்கி சிகிச்சை அல்லது அறுவை சிகிச்சை செலவுகளை நெட்வொர்க் மருத்துவமனைகளில் Cashless மூலமாகவோ, அல்லது ரசீதுகள் மற்றும் Discharge Summary சமர்ப்பித்து Reimbursement மூலமாகவோ கோரலாம்.",
        "source": "AutoInsure AI Health Claims Procedure",
    },
]


def _to_product_response(p: HealthInsuranceProduct) -> HealthProductResponse:
    return HealthProductResponse(
        id=p.id,
        code=p.code,
        name=p.name,
        insurer_name=p.insurer_name,
        product_type=p.product_type,
        min_sum_insured_paise=p.min_sum_insured_paise,
        max_sum_insured_paise=p.max_sum_insured_paise,
        min_entry_age=p.min_entry_age,
        max_entry_age=p.max_entry_age,
        policy_duration_months=p.policy_duration_months,
        copayment_percent=p.copayment_percent,
        room_rent_limit=p.room_rent_limit,
        icu_limit=p.icu_limit,
        initial_waiting_days=p.initial_waiting_days,
        ped_waiting_months=p.ped_waiting_months,
        specific_disease_waiting_months=p.specific_disease_waiting_months,
        pre_hospitalisation_days=p.pre_hospitalisation_days,
        post_hospitalisation_days=p.post_hospitalisation_days,
        daycare_covered=p.daycare_covered,
        ambulance_limit_paise=p.ambulance_limit_paise,
        ayush_covered=p.ayush_covered,
        modern_treatment_covered=p.modern_treatment_covered,
        ncb_summary=p.ncb_summary,
        network_hospitals_info=p.network_hospitals_info,
        exclusions=list(p.exclusions_json or []),
        renewal_conditions=p.renewal_conditions,
        base_annual_rate_bps=p.base_annual_rate_bps,
        source_reference=p.source_reference,
        last_verified_date=p.last_verified_date,
        is_reference_only=p.is_reference_only,
    )


class HealthInsuranceService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def ensure_reference_catalogue(self) -> None:
        existing = await self.db.scalar(select(HealthInsuranceProduct.id).limit(1))
        if existing is not None:
            return
        for item in REFERENCE_PRODUCTS:
            self.db.add(HealthInsuranceProduct(**item, is_reference_only=True, is_active=True))
        await self.db.commit()

    async def list_products(self, product_type: str | None = None) -> list[HealthProductResponse]:
        await self.ensure_reference_catalogue()
        stmt = select(HealthInsuranceProduct).where(HealthInsuranceProduct.is_active.is_(True))
        if product_type:
            stmt = stmt.where(HealthInsuranceProduct.product_type == product_type)
        products = (await self.db.scalars(stmt.order_by(HealthInsuranceProduct.created_at.asc()))).all()
        return [_to_product_response(p) for p in products]

    async def get_product(self, product_id: UUID) -> HealthProductResponse:
        await self.ensure_reference_catalogue()
        product = await self.db.scalar(
            select(HealthInsuranceProduct).where(HealthInsuranceProduct.id == product_id)
        )
        if product is None:
            raise AppError("HEALTH_PRODUCT_NOT_FOUND", "Health insurance product not found.", status.HTTP_404_NOT_FOUND)
        return _to_product_response(product)

    def _compute_indicative_premium_paise(
        self,
        product: HealthInsuranceProduct,
        *,
        applicant_age: int,
        members_count: int,
        sum_insured_paise: int,
        deductible_paise: int,
        duration_years: int,
        has_ped: bool,
    ) -> tuple[int, int, int]:
        age_factor = 1.0 if applicant_age <= 35 else 1.25 if applicant_age <= 50 else 1.65 if applicant_age <= 65 else 2.1
        member_factor = 1.0 + max(0, members_count - 1) * 0.35
        ped_factor = 1.15 if has_ped else 1.0
        deductible_discount = 0.75 if deductible_paise >= 20_000_000 else 0.9 if deductible_paise > 0 else 1.0
        duration_discount = 0.92 if duration_years == 3 else 0.96 if duration_years == 2 else 1.0

        annual_base = int(
            (sum_insured_paise * (product.base_annual_rate_bps / 10_000.0))
            * age_factor
            * member_factor
            * ped_factor
            * deductible_discount
        )
        base_total = int(annual_base * duration_years * duration_discount)
        gst = int(round(base_total * 0.18))
        return base_total, gst, base_total + gst

    async def estimate_and_recommend(
        self,
        payload: HealthQuoteEstimateRequest,
        principal: CurrentPrincipal | None = None,
    ) -> HealthQuoteEstimateResponse:
        await self.ensure_reference_catalogue()
        products = (
            await self.db.scalars(
                select(HealthInsuranceProduct).where(HealthInsuranceProduct.is_active.is_(True))
            )
        ).all()

        recs: list[HealthRecommendationItem] = []
        for p in products:
            if payload.applicant_age < p.min_entry_age or payload.applicant_age > p.max_entry_age:
                continue
            si = max(p.min_sum_insured_paise, min(p.max_sum_insured_paise, payload.sum_insured_paise))
            base_p, gst_p, total_p = self._compute_indicative_premium_paise(
                p,
                applicant_age=payload.applicant_age,
                members_count=payload.members_count,
                sum_insured_paise=si,
                deductible_paise=payload.deductible_paise,
                duration_years=payload.policy_duration_years,
                has_ped=payload.has_pre_existing_conditions,
            )

            score = 70
            if p.product_type == payload.product_type:
                score += 18
            if p.copayment_percent == 0:
                score += 6
            if p.ped_waiting_months <= 24 and payload.has_pre_existing_conditions:
                score += 8
            if payload.budget_paise and total_p <= payload.budget_paise:
                score += 5

            recs.append(
                HealthRecommendationItem(
                    product_id=p.id,
                    plan_name=p.name,
                    insurer_name=p.insurer_name,
                    product_type=p.product_type,
                    fit_score=min(99, score),
                    base_premium_paise=base_p,
                    gst_paise=gst_p,
                    total_premium_paise=total_p,
                    relevance_reason=(
                        f"Matches age {payload.applicant_age} and {payload.members_count} member(s) "
                        f"with {p.copayment_percent}% co-pay and {p.ped_waiting_months}-month PED waiting."
                    ),
                    coverage_highlights=[
                        f"Room Rent: {p.room_rent_limit}",
                        f"Pre/Post Hospitalisation: {p.pre_hospitalisation_days}/{p.post_hospitalisation_days} days",
                        f"NCB: {p.ncb_summary}",
                    ],
                    waiting_periods_summary=(
                        f"Initial {p.initial_waiting_days}d | Specific {p.specific_disease_waiting_months}m | PED {p.ped_waiting_months}m"
                    ),
                    copayment_percent=p.copayment_percent,
                    major_exclusions=list(p.exclusions_json or []),
                    limitations=p.renewal_conditions,
                    is_reference_only=p.is_reference_only,
                )
            )

        recs.sort(key=lambda r: r.fit_score, reverse=True)
        quote = HealthInsuranceQuote(
            customer_id=principal.user_id if principal else None,
            product_type=payload.product_type,
            pincode=payload.pincode,
            applicant_age=payload.applicant_age,
            members_count=payload.members_count,
            sum_insured_paise=payload.sum_insured_paise,
            deductible_paise=payload.deductible_paise,
            policy_duration_years=payload.policy_duration_years,
            has_pre_existing_conditions=payload.has_pre_existing_conditions,
            recommendations_json=[r.model_dump(mode="json") for r in recs[:4]],
            is_indicative=True,
        )
        self.db.add(quote)
        await self.db.commit()

        return HealthQuoteEstimateResponse(
            quote_id=quote.id,
            is_indicative=True,
            disclaimer=(
                "Indicative estimate — not an insurer quotation. Final premiums depend on "
                "insurer underwriting, medical disclosures, and policy conditions."
            ),
            pricing_factors=[
                f"Applicant age: {payload.applicant_age} years",
                f"Members covered: {payload.members_count}",
                f"PIN code zone: {payload.pincode}",
                f"Requested Sum Insured: ₹{payload.sum_insured_paise // 100:,}",
                "18% GST shown separately",
            ],
            recommendations=recs[:4],
        )

    async def compare_plans(self, product_ids: list[UUID]) -> list[HealthProductResponse]:
        await self.ensure_reference_catalogue()
        products = (
            await self.db.scalars(
                select(HealthInsuranceProduct).where(HealthInsuranceProduct.id.in_(product_ids))
            )
        ).all()
        return [_to_product_response(p) for p in products]

    async def apply_policy(
        self,
        principal: CurrentPrincipal,
        payload: HealthPolicyApplyRequest,
        *,
        idempotency_key: str,
    ) -> HealthPolicyResponse:
        if not payload.medical_disclosure_consent:
            raise AppError(
                "MEDICAL_CONSENT_REQUIRED",
                "Explicit medical disclosure consent is required before submitting an application.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        existing = await self.db.scalar(
            select(HealthInsurancePolicy).where(
                HealthInsurancePolicy.customer_id == principal.user_id,
                HealthInsurancePolicy.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return await self._to_policy_response(existing)

        product = await self.db.scalar(
            select(HealthInsuranceProduct).where(HealthInsuranceProduct.id == payload.product_id)
        )
        if product is None:
            raise AppError("HEALTH_PRODUCT_NOT_FOUND", "Selected health product not found.", status.HTTP_404_NOT_FOUND)

        eldest_age = max(m.age for m in payload.members)
        has_ped = any(bool(m.medical_disclosures and m.medical_disclosures.strip()) for m in payload.members)
        base_p, gst_p, total_p = self._compute_indicative_premium_paise(
            product,
            applicant_age=eldest_age,
            members_count=len(payload.members),
            sum_insured_paise=payload.sum_insured_paise,
            deductible_paise=0,
            duration_years=payload.policy_duration_years,
            has_ped=has_ped,
        )

        now = datetime.now(UTC)
        policy = HealthInsurancePolicy(
            customer_id=principal.user_id,
            product_id=product.id,
            policy_reference=f"HLTH-DEMO-{now.year}-{uuid4().hex[:8].upper()}",
            product_type=product.product_type,
            insurer_name=product.insurer_name,
            plan_name=product.name,
            pincode=payload.pincode,
            sum_insured_paise=payload.sum_insured_paise,
            base_premium_paise=base_p,
            gst_paise=gst_p,
            total_premium_paise=total_p,
            policy_duration_years=payload.policy_duration_years,
            policy_status="demo_issued",
            is_demonstration=True,
            medical_disclosure_consent=True,
            idempotency_key=idempotency_key,
            start_date=now,
            expiry_date=now + timedelta(days=365 * payload.policy_duration_years),
        )
        self.db.add(policy)
        await self.db.flush()

        for m in payload.members:
            self.db.add(
                HealthInsuredMember(
                    policy_id=policy.id,
                    customer_id=principal.user_id,
                    full_name=m.full_name,
                    relationship=m.relationship,
                    age=m.age,
                    date_of_birth=m.date_of_birth,
                    gender=m.gender,
                    medical_disclosures=m.medical_disclosures,
                )
            )
        self.db.add(
            HealthAuditLog(
                customer_id=principal.user_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="health_policy_demo_applied",
                resource_type="health_policy",
                resource_id=str(policy.id),
                details_json={"is_demonstration": True, "members_count": len(payload.members)},
            )
        )
        await self.db.commit()
        return await self._to_policy_response(policy)

    async def list_policies(self, principal: CurrentPrincipal) -> list[HealthPolicyResponse]:
        policies = (
            await self.db.scalars(
                select(HealthInsurancePolicy)
                .where(HealthInsurancePolicy.customer_id == principal.user_id)
                .order_by(HealthInsurancePolicy.created_at.desc())
            )
        ).all()
        return [await self._to_policy_response(p) for p in policies]

    async def get_policy(self, principal: CurrentPrincipal, policy_id: UUID) -> HealthPolicyResponse:
        policy = await self.db.scalar(
            select(HealthInsurancePolicy).where(
                HealthInsurancePolicy.id == policy_id,
                HealthInsurancePolicy.customer_id == principal.user_id,
            )
        )
        if policy is None:
            raise AppError("HEALTH_POLICY_NOT_FOUND", "Health policy not found.", status.HTTP_404_NOT_FOUND)
        return await self._to_policy_response(policy)

    async def renew_policy(self, principal: CurrentPrincipal, policy_id: UUID) -> HealthPolicyResponse:
        policy = await self.db.scalar(
            select(HealthInsurancePolicy).where(
                HealthInsurancePolicy.id == policy_id,
                HealthInsurancePolicy.customer_id == principal.user_id,
            )
        )
        if policy is None:
            raise AppError("HEALTH_POLICY_NOT_FOUND", "Health policy not found.", status.HTTP_404_NOT_FOUND)
        policy.policy_status = "renewal_pending"
        await self.db.commit()
        return await self._to_policy_response(policy)

    async def _to_policy_response(self, policy: HealthInsurancePolicy) -> HealthPolicyResponse:
        members = (
            await self.db.scalars(
                select(HealthInsuredMember).where(HealthInsuredMember.policy_id == policy.id)
            )
        ).all()
        return HealthPolicyResponse(
            id=policy.id,
            policy_reference=policy.policy_reference,
            product_id=policy.product_id,
            product_type=policy.product_type,
            insurer_name=policy.insurer_name,
            plan_name=policy.plan_name,
            pincode=policy.pincode,
            sum_insured_paise=policy.sum_insured_paise,
            base_premium_paise=policy.base_premium_paise,
            gst_paise=policy.gst_paise,
            total_premium_paise=policy.total_premium_paise,
            policy_duration_years=policy.policy_duration_years,
            policy_status=policy.policy_status,
            is_demonstration=policy.is_demonstration,
            members=[
                HealthMemberInput(
                    full_name=m.full_name,
                    relationship=m.relationship,
                    age=m.age,
                    date_of_birth=m.date_of_birth,
                    gender=m.gender,
                    medical_disclosures=m.medical_disclosures,
                )
                for m in members
            ],
            start_date=policy.start_date,
            expiry_date=policy.expiry_date,
            created_at=policy.created_at,
        )

    async def submit_claim(
        self, principal: CurrentPrincipal, payload: HealthClaimCreateRequest
    ) -> HealthClaimResponse:
        policy = await self.db.scalar(
            select(HealthInsurancePolicy).where(
                HealthInsurancePolicy.id == payload.policy_id,
                HealthInsurancePolicy.customer_id == principal.user_id,
            )
        )
        if policy is None:
            raise AppError("HEALTH_POLICY_NOT_FOUND", "Health policy not found.", status.HTTP_404_NOT_FOUND)

        claim = HealthInsuranceClaim(
            customer_id=principal.user_id,
            policy_id=policy.id,
            claim_reference=f"HCLM-{datetime.now(UTC).year}-{uuid4().hex[:8].upper()}",
            insured_member_name=payload.insured_member_name,
            claim_type=payload.claim_type,
            hospital_name=payload.hospital_name,
            hospital_location=payload.hospital_location,
            admission_date=payload.admission_date,
            discharge_date=payload.discharge_date,
            treatment_category=payload.treatment_category,
            provider_diagnosis=payload.provider_diagnosis,
            claimed_amount_paise=payload.claimed_amount_paise,
            claim_status="submitted",
        )
        self.db.add(claim)
        await self.db.commit()
        return await self._to_claim_response(claim)

    async def list_claims(self, principal: CurrentPrincipal) -> list[HealthClaimResponse]:
        claims = (
            await self.db.scalars(
                select(HealthInsuranceClaim)
                .where(HealthInsuranceClaim.customer_id == principal.user_id)
                .order_by(HealthInsuranceClaim.created_at.desc())
            )
        ).all()
        return [await self._to_claim_response(c) for c in claims]

    async def get_claim(self, principal: CurrentPrincipal, claim_id: UUID) -> HealthClaimResponse:
        claim = await self.db.scalar(
            select(HealthInsuranceClaim).where(
                HealthInsuranceClaim.id == claim_id,
                HealthInsuranceClaim.customer_id == principal.user_id,
            )
        )
        if claim is None:
            raise AppError("HEALTH_CLAIM_NOT_FOUND", "Health claim not found.", status.HTTP_404_NOT_FOUND)
        return await self._to_claim_response(claim)

    async def upload_claim_document(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        *,
        document_category: str,
        original_filename: str,
        content_type: str,
        file_base64: str,
    ) -> HealthClaimDocumentResponse:
        claim = await self.db.scalar(
            select(HealthInsuranceClaim).where(
                HealthInsuranceClaim.id == claim_id,
                HealthInsuranceClaim.customer_id == principal.user_id,
            )
        )
        if claim is None:
            raise AppError("HEALTH_CLAIM_NOT_FOUND", "Health claim not found.", status.HTTP_404_NOT_FOUND)

        mime = content_type.lower()
        if mime not in ALLOWED_DOC_MIME_TYPES:
            raise AppError("UNSUPPORTED_MEDIA_TYPE", "Upload a PDF, JPEG, PNG, or WebP document.", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)

        try:
            raw_bytes = base64.b64decode(file_base64, validate=True)
        except Exception as exc:
            raise AppError("INVALID_FILE_ENCODING", "Invalid base64 file payload.", status.HTTP_422_UNPROCESSABLE_CONTENT) from exc

        if len(raw_bytes) == 0 or len(raw_bytes) > MAX_HEALTH_DOC_BYTES:
            raise AppError("INVALID_FILE_SIZE", "File size must be between 1 byte and 10 MB.", status.HTTP_422_UNPROCESSABLE_CONTENT)

        from app.core.config import get_settings
        from app.modules.documents.service import scan_bytes_clamav
        from app.modules.vehicles.document_storage import validate_document_bytes

        checksum = validate_document_bytes(
            raw_bytes=raw_bytes,
            declared_mime=mime,
            max_bytes=MAX_HEALTH_DOC_BYTES,
        )
        scan_status, _scan_msg = scan_bytes_clamav(raw_bytes, get_settings())
        if scan_status == "infected":
            raise AppError(
                "MALWARE_DETECTED",
                "Uploaded document failed malware screening.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        duplicate = await self.db.scalar(
            select(HealthClaimDocument).where(
                HealthClaimDocument.claim_id == claim.id,
                HealthClaimDocument.sha256_checksum == checksum,
            )
        )
        if duplicate is not None:
            raise AppError(
                "DUPLICATE_CLAIM_DOCUMENT",
                "This exact document has already been uploaded to this claim.",
                status.HTTP_409_CONFLICT,
            )

        extracted = self._extract_medical_fields(claim, raw_bytes, original_filename)
        doc = HealthClaimDocument(
            claim_id=claim.id,
            customer_id=principal.user_id,
            document_category=document_category,
            original_filename=original_filename[:255],
            content_type=mime,
            file_size=len(raw_bytes),
            sha256_checksum=checksum,
            ocr_status="extracted_for_verification",
            extracted_fields_json=extracted,
            customer_confirmed=False,
        )
        self.db.add(doc)
        await self.db.commit()
        return HealthClaimDocumentResponse(
            id=doc.id,
            claim_id=doc.claim_id,
            document_category=doc.document_category,
            original_filename=doc.original_filename,
            content_type=doc.content_type,
            file_size=doc.file_size,
            sha256_checksum=doc.sha256_checksum,
            ocr_status=doc.ocr_status,
            extracted_fields=doc.extracted_fields_json,
            customer_confirmed=doc.customer_confirmed,
            created_at=doc.created_at,
        )

    def _extract_medical_fields(
        self, claim: HealthInsuranceClaim, raw_bytes: bytes, filename: str
    ) -> dict[str, Any]:
        # Never invent medical details; surface verifiable metadata + text hints for customer confirmation
        return {
            "patient_name_hint": claim.insured_member_name,
            "hospital_name_hint": claim.hospital_name,
            "admission_date_hint": claim.admission_date,
            "discharge_date_hint": claim.discharge_date,
            "source_filename": filename,
            "bytes_scanned": len(raw_bytes),
            "verification_notice": "OCR extraction requires customer and insurer verification; never treated as medical diagnosis or claim approval.",
        }

    async def _to_claim_response(self, claim: HealthInsuranceClaim) -> HealthClaimResponse:
        docs = (
            await self.db.scalars(
                select(HealthClaimDocument).where(HealthClaimDocument.claim_id == claim.id)
            )
        ).all()
        return HealthClaimResponse(
            id=claim.id,
            policy_id=claim.policy_id,
            claim_reference=claim.claim_reference,
            insured_member_name=claim.insured_member_name,
            claim_type=claim.claim_type,
            hospital_name=claim.hospital_name,
            hospital_location=claim.hospital_location,
            admission_date=claim.admission_date,
            discharge_date=claim.discharge_date,
            treatment_category=claim.treatment_category,
            claimed_amount_paise=claim.claimed_amount_paise,
            claim_status=claim.claim_status,
            documents=[
                HealthClaimDocumentResponse(
                    id=d.id,
                    claim_id=d.claim_id,
                    document_category=d.document_category,
                    original_filename=d.original_filename,
                    content_type=d.content_type,
                    file_size=d.file_size,
                    sha256_checksum=d.sha256_checksum,
                    ocr_status=d.ocr_status,
                    extracted_fields=d.extracted_fields_json,
                    customer_confirmed=d.customer_confirmed,
                    created_at=d.created_at,
                )
                for d in docs
            ],
            created_at=claim.created_at,
        )

    def estimate_tax_deduction(self, payload: HealthTaxEstimateRequest) -> HealthTaxEstimateResponse:
        years = max(1, payload.policy_duration_years)
        prop_self = payload.self_family_premium_inr // years
        prop_parents = payload.parents_premium_inr // years

        if payload.tax_regime == "new_regime":
            return HealthTaxEstimateResponse(
                financial_year=payload.financial_year,
                tax_regime=payload.tax_regime,
                eligible_80d_self_family_inr=0,
                eligible_80d_parents_inr=0,
                eligible_80d_total_inr=0,
                eligible_80c_inr=0,
                annual_proportional_self_premium_inr=prop_self,
                annual_proportional_parents_premium_inr=prop_parents,
                notes=[
                    "Section 80D and Section 80C deductions are generally unavailable under the New Tax Regime.",
                    "Switch to Old Tax Regime above to estimate Chapter VI-A deductions.",
                ],
                disclaimer="Informational estimate only — not professional tax advice. Verify against the applicable Finance Act.",
            )

        self_cap = 50_000 if payload.self_family_senior else 25_000
        parents_cap = 50_000 if payload.parents_senior else 25_000
        preventive_eligible = min(5_000, payload.preventive_checkup_inr)

        elig_self = min(self_cap, prop_self + preventive_eligible)
        remaining_preventive = max(0, preventive_eligible - max(0, elig_self - prop_self))
        elig_parents = min(parents_cap, prop_parents + remaining_preventive)
        elig_80c = min(150_000, payload.section_80c_investments_inr)

        return HealthTaxEstimateResponse(
            financial_year=payload.financial_year,
            tax_regime=payload.tax_regime,
            eligible_80d_self_family_inr=elig_self,
            eligible_80d_parents_inr=elig_parents,
            eligible_80d_total_inr=elig_self + elig_parents,
            eligible_80c_inr=elig_80c,
            annual_proportional_self_premium_inr=prop_self,
            annual_proportional_parents_premium_inr=prop_parents,
            notes=[
                f"Multi-year premiums divided proportionally across {years} financial year(s).",
                "Preventive health check-up sub-limit capped at ₹5,000 within overall 80D limits.",
                "Deductions reduce taxable income (not direct tax credits) under Old Tax Regime.",
            ],
            disclaimer="Informational estimate only — not professional tax advice. Consult a qualified tax adviser.",
        )

    def chat_health_assistant(self, message: str, language: str = "auto") -> HealthAssistantChatResponse:
        lower = message.lower()
        has_tamil_script = any("\u0b80" <= ch <= "\u0bff" for ch in message)
        is_tanglish = any(w in lower for w in ("evlo", "pannalam", "epdi", "enna", "irukku"))
        detected = (
            "ta"
            if language == "ta" or has_tamil_script or is_tanglish
            else "en"
        )

        emergency_or_dispute = any(
            k in lower for k in ("emergency", "icu now", "chest pain", "dispute", "rejected", "official decision")
        )

        for entry in HEALTH_KB_ENTRIES:
            if any(kw in lower for kw in entry["keywords"]):
                return HealthAssistantChatResponse(
                    reply=str(entry["ta"] if detected == "ta" else entry["en"]),
                    detected_language=detected,
                    source_document=str(entry["source"]),
                    last_verified_date="2026-12-01",
                    human_handover_recommended=emergency_or_dispute,
                    disclaimer="InsureMate AI is informational only — not a doctor, insurer, or claims authority.",
                )

        fallback = (
            "தற்போது உங்கள் கேள்விக்கான துல்லியமான பாலிசி விவரம் கிடைக்கவில்லை. மனித ஆதரவுக் குழுவைத் தொடர்பு கொள்ளவும்."
            if detected == "ta"
            else "I could not find a verified policy clause matching that exact question. Please escalate to human support or review the issuing insurer's policy wording."
        )
        return HealthAssistantChatResponse(
            reply=fallback,
            detected_language=detected,
            source_document="AutoInsure AI Verified Health Knowledge Base",
            last_verified_date="2026-12-01",
            human_handover_recommended=True,
            disclaimer="InsureMate AI is informational only — not a doctor, insurer, or claims authority.",
        )

    async def admin_upsert_product(
        self,
        principal: CurrentPrincipal,
        payload: AdminHealthProductUpsertRequest,
        product_id: UUID | None = None,
    ) -> HealthProductResponse:
        if product_id:
            product = await self.db.scalar(
                select(HealthInsuranceProduct).where(HealthInsuranceProduct.id == product_id)
            )
            if product is None:
                raise AppError("HEALTH_PRODUCT_NOT_FOUND", "Health product not found.", status.HTTP_404_NOT_FOUND)
            for k, v in payload.model_dump().items():
                setattr(product, k, v)
        else:
            product = HealthInsuranceProduct(**payload.model_dump(), is_reference_only=False, is_active=True)
            self.db.add(product)
        self.db.add(
            HealthAuditLog(
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="admin_upsert_health_product",
                resource_type="health_product",
                resource_id=payload.code,
                details_json={"product_type": payload.product_type},
            )
        )
        await self.db.commit()
        return _to_product_response(product)

    async def admin_list_claims(self) -> list[dict[str, Any]]:
        claims = (
            await self.db.scalars(
                select(HealthInsuranceClaim).order_by(HealthInsuranceClaim.created_at.desc()).limit(100)
            )
        ).all()
        # Omit sensitive medical disclosure text from general admin list
        return [
            {
                "id": str(c.id),
                "claim_reference": c.claim_reference,
                "claim_type": c.claim_type,
                "hospital_name": c.hospital_name,
                "admission_date": c.admission_date,
                "claimed_amount_paise": c.claimed_amount_paise,
                "claim_status": c.claim_status,
                "created_at": c.created_at.isoformat(),
            }
            for c in claims
        ]

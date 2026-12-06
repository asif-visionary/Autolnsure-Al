"""Service layer for Life Insurance products, calculators, applications, nominees, claims, tax, and AI."""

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
from app.modules.life.models import (
    LifeAuditLog,
    LifeClaimDocument,
    LifeInsuranceApplication,
    LifeInsuranceClaim,
    LifeInsuranceNominee,
    LifeInsurancePolicy,
    LifeInsuranceProduct,
)
from app.modules.life.schemas import (
    AdminLifeProductUpsertRequest,
    LifeApplicationCreateRequest,
    LifeAssistantChatResponse,
    LifeClaimCreateRequest,
    LifeClaimDocumentResponse,
    LifeClaimResponse,
    LifeCoverCalcRequest,
    LifeCoverCalcResponse,
    LifeNomineeInput,
    LifeNomineeResponse,
    LifePolicyResponse,
    LifeProductResponse,
    LifeRiderInfo,
    LifeTaxEstimateRequest,
    LifeTaxEstimateResponse,
    TermPremiumCalcRequest,
    TermPremiumCalcResponse,
)

STANDARD_RIDERS = [
    {
        "code": "ADB",
        "name": "Accidental Death Benefit Rider",
        "description": "Pays an additional lump sum on qualifying accidental death during rider term, subject to rider wording.",
        "waiting_period_days": 0,
        "limitations": "Excludes self-inflicted injuries, intoxication, and hazardous adventure exclusions.",
        "additional_rate_bps": 10,
    },
    {
        "code": "CI",
        "name": "Critical Illness Rider",
        "description": "Pays a lump sum on first diagnosis of specified listed critical illnesses meeting severity definitions.",
        "waiting_period_days": 90,
        "limitations": "90-day initial waiting period and survival clause typically apply.",
        "additional_rate_bps": 25,
    },
    {
        "code": "ATPD",
        "name": "Accidental Total & Permanent Disability",
        "description": "Provides benefit when qualifying accidental disability meets contractual permanence criteria.",
        "waiting_period_days": 0,
        "limitations": "Requires medical certification of total and permanent disability as defined in rider.",
        "additional_rate_bps": 8,
    },
    {
        "code": "WOP",
        "name": "Waiver of Premium Rider",
        "description": "Waives qualifying future base premiums upon covered disability or critical illness event.",
        "waiting_period_days": 90,
        "limitations": "Subject to rider-specific waiting period and continuous policy status.",
        "additional_rate_bps": 6,
    },
]

REFERENCE_LIFE_PRODUCTS: list[dict[str, Any]] = [
    {
        "code": "LIFE-TERM-REF-01",
        "name": "AutoInsure Reference Pure Term Plan",
        "insurer_name": "Reference Schedule (Demo)",
        "product_category": "term_life",
        "orientation": "protection",
        "min_sum_assured_paise": 250_000_000,  # ₹25L
        "max_sum_assured_paise": 10_000_000_000,  # ₹10 Cr
        "min_entry_age": 18,
        "max_entry_age": 65,
        "min_policy_term_years": 5,
        "max_policy_term_years": 40,
        "payment_modes_json": ["regular_pay", "limited_pay"],
        "death_benefit_summary": "100% Sum Assured paid to eligible nominee on death during policy term.",
        "maturity_benefit_summary": "None — pure protection term plan pays no maturity benefit on survival.",
        "return_of_premium_available": False,
        "flexible_cover_supported": False,
        "riders_json": STANDARD_RIDERS,
        "medical_underwriting_summary": "Tele-medical or physical medical check-up based on age, sum assured, and disclosures.",
        "exclusions_json": ["Suicide clause within 12 months of commencement/revival (as per IRDAI standard terms)"],
        "grace_period_days": 30,
        "revival_window_years": 5,
        "free_look_days": 30,
        "base_rate_per_lakh_paise": 9_000,
        "source_reference": "AutoInsure AI Reference Term Schedule",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "LIFE-FLEX-REF-01",
        "name": "AutoInsure Reference Flexible Term Plan",
        "insurer_name": "Reference Schedule (Demo)",
        "product_category": "flexible_term",
        "orientation": "protection",
        "min_sum_assured_paise": 250_000_000,
        "max_sum_assured_paise": 10_000_000_000,
        "min_entry_age": 18,
        "max_entry_age": 60,
        "min_policy_term_years": 10,
        "max_policy_term_years": 40,
        "payment_modes_json": ["regular_pay", "limited_pay"],
        "death_benefit_summary": "Active adjusted Sum Assured paid to nominee subject to flexibility endorsements.",
        "maturity_benefit_summary": "None unless ROP variant is explicitly selected where offered.",
        "return_of_premium_available": False,
        "flexible_cover_supported": True,
        "riders_json": STANDARD_RIDERS,
        "medical_underwriting_summary": "Coverage increases at life events may require updated financial/medical underwriting.",
        "exclusions_json": ["Suicide exclusion within first 12 months", "Unapproved cover modifications"],
        "grace_period_days": 30,
        "revival_window_years": 5,
        "free_look_days": 30,
        "base_rate_per_lakh_paise": 10_200,
        "source_reference": "AutoInsure AI Reference Flexible Term Schedule",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "LIFE-TROP-REF-01",
        "name": "AutoInsure Reference Term with Return of Premium (TROP)",
        "insurer_name": "Reference Schedule (Demo)",
        "product_category": "trop",
        "orientation": "protection",
        "min_sum_assured_paise": 250_000_000,
        "max_sum_assured_paise": 5_000_000_000,
        "min_entry_age": 18,
        "max_entry_age": 60,
        "min_policy_term_years": 10,
        "max_policy_term_years": 35,
        "payment_modes_json": ["regular_pay", "limited_pay"],
        "death_benefit_summary": "Sum Assured paid to nominee if death occurs during the policy term.",
        "maturity_benefit_summary": "Eligible base premiums paid (excluding taxes/rider charges) returned on survival.",
        "return_of_premium_available": True,
        "flexible_cover_supported": False,
        "riders_json": STANDARD_RIDERS[:2],
        "medical_underwriting_summary": "Standard medical and income underwriting applies.",
        "exclusions_json": ["GST and rider premiums are excluded from return-of-premium payout"],
        "grace_period_days": 30,
        "revival_window_years": 5,
        "free_look_days": 30,
        "base_rate_per_lakh_paise": 19_500,
        "source_reference": "AutoInsure AI Reference TROP Schedule",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "LIFE-WHOLE-REF-01",
        "name": "AutoInsure Reference Whole Life Plan",
        "insurer_name": "Reference Schedule (Demo)",
        "product_category": "whole_life",
        "orientation": "protection",
        "min_sum_assured_paise": 250_000_000,
        "max_sum_assured_paise": 5_000_000_000,
        "min_entry_age": 18,
        "max_entry_age": 65,
        "min_policy_term_years": 20,
        "max_policy_term_years": 60,
        "payment_modes_json": ["regular_pay", "limited_pay"],
        "death_benefit_summary": "Long-duration life protection up to age 85/99/100 depending on insurer contract.",
        "maturity_benefit_summary": "As per contractual survival terms at advanced age.",
        "return_of_premium_available": False,
        "flexible_cover_supported": False,
        "riders_json": STANDARD_RIDERS[:2],
        "medical_underwriting_summary": "Full medical underwriting based on age and cover.",
        "exclusions_json": ["Suicide exclusion within first 12 months"],
        "grace_period_days": 30,
        "revival_window_years": 5,
        "free_look_days": 30,
        "base_rate_per_lakh_paise": 24_000,
        "source_reference": "AutoInsure AI Reference Whole Life Schedule",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "LIFE-ULIP-REF-01",
        "name": "AutoInsure Educational ULIP Reference",
        "insurer_name": "Educational Reference (Non-Guaranteed)",
        "product_category": "ulip",
        "orientation": "market_linked",
        "min_sum_assured_paise": 100_000_000,
        "max_sum_assured_paise": 2_000_000_000,
        "min_entry_age": 18,
        "max_entry_age": 60,
        "min_policy_term_years": 10,
        "max_policy_term_years": 30,
        "payment_modes_json": ["regular_pay", "limited_pay", "single_pay"],
        "death_benefit_summary": "Higher of Sum Assured or Fund Value (subject to 105% of premiums paid rule).",
        "maturity_benefit_summary": "Market-linked Fund Value at maturity — returns are NOT guaranteed and carry investment risk.",
        "return_of_premium_available": False,
        "flexible_cover_supported": False,
        "riders_json": [],
        "medical_underwriting_summary": "5-year statutory lock-in period; mortality & fund management charges apply.",
        "exclusions_json": ["Investment risk borne entirely by policyholder; returns are never guaranteed"],
        "grace_period_days": 30,
        "revival_window_years": 3,
        "free_look_days": 30,
        "base_rate_per_lakh_paise": 50_000,
        "source_reference": "IRDAI ULIP Product Regulations Reference",
        "last_verified_date": "2026-12-01",
    },
    {
        "code": "LIFE-PEN-REF-01",
        "name": "AutoInsure Educational Annuity / Pension Reference",
        "insurer_name": "Educational Reference",
        "product_category": "pension_annuity",
        "orientation": "retirement",
        "min_sum_assured_paise": 100_000_000,
        "max_sum_assured_paise": 5_000_000_000,
        "min_entry_age": 30,
        "max_entry_age": 75,
        "min_policy_term_years": 5,
        "max_policy_term_years": 35,
        "payment_modes_json": ["regular_pay", "single_pay"],
        "death_benefit_summary": "Return of purchase price / corpus to nominee depending on chosen annuity option.",
        "maturity_benefit_summary": "Provides deferred or immediate regular pension annuity payouts per contract.",
        "return_of_premium_available": False,
        "flexible_cover_supported": False,
        "riders_json": [],
        "medical_underwriting_summary": "Simplified underwriting for annuity plans.",
        "exclusions_json": ["Payout terms locked at annuity vesting"],
        "grace_period_days": 30,
        "revival_window_years": 5,
        "free_look_days": 30,
        "base_rate_per_lakh_paise": 40_000,
        "source_reference": "IRDAI Annuity & Pension Reference",
        "last_verified_date": "2026-12-01",
    },
]

LIFE_KB_ENTRIES: list[dict[str, Any]] = [
    {
        "keywords": ("maturity", "survive", "kidaikkuma", "return of premium", "trop"),
        "en": "A standard pure Term Life Insurance plan does NOT pay a maturity benefit if you survive the policy term. Only a Term Plan with Return of Premium (TROP) or savings-oriented plans return eligible premiums/benefits per contract.",
        "ta": "சாதாரண தூய டேர்ம் இன்சூரன்ஸ் (Pure Term Plan) திட்டத்தில் பாலிசி காலம் முடிந்து உயிருடன் இருந்தால் முதிர்வுத் தொகை (Maturity Amount) கிடைக்காது. Return of Premium (TROP) திட்டத்தில் மட்டுமே செலுத்திய பிரீமியம் விதிகளுக்கு உட்பட்டு திரும்பக் கிடைக்கும்.",
        "source": "AutoInsure AI Term vs TROP Guide",
    },
    {
        "keywords": ("evlo", "cover", "how much", "calculate", "venum"),
        "en": "Life cover should be estimated from your family's future living expenses (present value), outstanding loans, future goals (like children's education), minus existing savings and current life cover. An educational benchmark of 10–20x annual income is only a rough starting point, not personal financial advice.",
        "ta": "உங்கள் குடும்பத்தின் எதிர்கால செலவுகள், கடன்கள், கல்வி இலக்குகள் ஆகியவற்றிலிருந்து தற்போதைய சேமிப்பு மற்றும் பழைய காப்பீட்டைக் கழித்துத் தேவையான டேர்ம் காப்பீட்டுத் தொகையைக் கணக்கிடலாம்.",
        "source": "AutoInsure AI Life Cover Requirement Model",
    },
    {
        "keywords": ("nominee", "claim", "death", "epdi"),
        "en": "To initiate a death claim, the nominee or authorised claimant notifies the insurer with the policy number, death certificate, nominee KYC, bank details, and supporting medical/police records where applicable. Only the authorised insurer can review and settle claims.",
        "ta": "பாலிசிதாரர் மரணமடைந்தால், நாமினி இறப்புச் சான்றிதழ், அடையாளச் சான்று, வங்கி விவரங்கள் மற்றும் பாலிசி நகலுடன் காப்பீட்டு நிறுவனத்திடம் கோரிக்கை (Claim) சமர்ப்பிக்க வேண்டும்.",
        "source": "AutoInsure AI Life Death Claim Procedure",
    },
    {
        "keywords": ("miss", "grace", "lapse", "revival", "மறந்தால்"),
        "en": "If you miss a premium due date, life policies provide a statutory Grace Period (typically 15–30 days). Paying after the grace period lapses the policy, which may later be revived within the revival window subject to unpaid premiums, interest, and underwriting.",
        "ta": "பிரீமியம் செலுத்த மறந்தால், பொதுவாக 15 முதல் 30 நாட்கள் வரை சலுகை காலம் (Grace Period) வழங்கப்படும். அதன்பிறகும் கட்டாவிட்டால் பாலிசி காலாவதியாகும் (Lapse); பின்னர் விதிகளுக்கு உட்பட்டு புதுப்பிக்கலாம்.",
        "source": "IRDAI Policy Servicing & Revival Rules",
    },
    {
        "keywords": ("80c", "10(10d)", "10d", "tax", "ulip"),
        "en": "Life insurance premiums may qualify for deduction under Section 80C (Old Tax Regime, up to ₹1,50,000 overall limit, subject to 10% sum-assured condition) — NOT Section 80D. Maturity proceeds under Section 10(10D) depend on issue date, 10% sum-assured ratio, and ₹5L/₹2.5L aggregate premium thresholds; death benefits are generally exempt.",
        "ta": "ஆயுள் காப்பீட்டு பிரீமியத்திற்கு பிரிவு 80C கீழ் (பழைய வரி முறையில் ₹1,50,000 வரம்புக்குள்) வரி விலக்கு பெறலாம்; இது பிரிவு 80D அல்ல. Section 10(10D) விதிகள் பாலிசி வெளியீட்டுத் தேதி மற்றும் பிரீமியம் வரம்புகளைப் பொறுத்தது.",
        "source": "Income Tax Act Section 80C & 10(10D) Guide",
    },
]

ALLOWED_DOC_MIME_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}
MAX_DOC_BYTES = 10 * 1024 * 1024


def _to_product_response(p: LifeInsuranceProduct) -> LifeProductResponse:
    return LifeProductResponse(
        id=p.id,
        code=p.code,
        name=p.name,
        insurer_name=p.insurer_name,
        product_category=p.product_category,
        orientation=p.orientation,
        min_sum_assured_paise=p.min_sum_assured_paise,
        max_sum_assured_paise=p.max_sum_assured_paise,
        min_entry_age=p.min_entry_age,
        max_entry_age=p.max_entry_age,
        min_policy_term_years=p.min_policy_term_years,
        max_policy_term_years=p.max_policy_term_years,
        payment_modes=list(p.payment_modes_json or []),
        death_benefit_summary=p.death_benefit_summary,
        maturity_benefit_summary=p.maturity_benefit_summary,
        return_of_premium_available=p.return_of_premium_available,
        flexible_cover_supported=p.flexible_cover_supported,
        riders=[LifeRiderInfo(**r) for r in (p.riders_json or [])],
        medical_underwriting_summary=p.medical_underwriting_summary,
        exclusions=list(p.exclusions_json or []),
        grace_period_days=p.grace_period_days,
        revival_window_years=p.revival_window_years,
        free_look_days=p.free_look_days,
        base_rate_per_lakh_paise=p.base_rate_per_lakh_paise,
        source_reference=p.source_reference,
        last_verified_date=p.last_verified_date,
        is_reference_only=p.is_reference_only,
    )


class LifeInsuranceService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def ensure_reference_catalogue(self) -> None:
        existing = await self.db.scalar(select(LifeInsuranceProduct.id).limit(1))
        if existing is not None:
            return
        for item in REFERENCE_LIFE_PRODUCTS:
            self.db.add(LifeInsuranceProduct(**item, is_reference_only=True, is_active=True))
        await self.db.commit()

    async def list_products(self, product_category: str | None = None) -> list[LifeProductResponse]:
        await self.ensure_reference_catalogue()
        stmt = select(LifeInsuranceProduct).where(LifeInsuranceProduct.is_active.is_(True))
        if product_category:
            stmt = stmt.where(LifeInsuranceProduct.product_category == product_category)
        items = (await self.db.scalars(stmt.order_by(LifeInsuranceProduct.created_at.asc()))).all()
        return [_to_product_response(p) for p in items]

    async def get_product(self, product_id: UUID) -> LifeProductResponse:
        await self.ensure_reference_catalogue()
        product = await self.db.scalar(
            select(LifeInsuranceProduct).where(LifeInsuranceProduct.id == product_id)
        )
        if product is None:
            raise AppError("LIFE_PRODUCT_NOT_FOUND", "Life insurance product not found.", status.HTTP_404_NOT_FOUND)
        return _to_product_response(product)

    def _compute_premium_paise(
        self,
        product: LifeInsuranceProduct,
        *,
        age: int,
        sum_assured_paise: int,
        policy_term_years: int,
        tobacco_user: bool,
        selected_riders: list[str],
    ) -> tuple[int, int, int, int]:
        lakhs = sum_assured_paise / 10_000_000.0
        age_mult = 1.0 if age <= 30 else 1.35 if age <= 40 else 1.95 if age <= 50 else 2.9
        term_mult = 1.0 + max(0, policy_term_years - 15) * 0.015
        tobacco_mult = 1.45 if tobacco_user else 1.0
        annual_base = int(lakhs * product.base_rate_per_lakh_paise * age_mult * term_mult * tobacco_mult)

        rider_bps = 0
        for r in (product.riders_json or []):
            if r.get("code") in selected_riders:
                rider_bps += int(r.get("additional_rate_bps", 0))
        rider_paise = int(sum_assured_paise * (rider_bps / 10_000.0))

        subtotal = annual_base + rider_paise
        gst = int(round(subtotal * 0.18))
        return annual_base, rider_paise, gst, subtotal + gst

    async def calculate_term_premium(self, payload: TermPremiumCalcRequest) -> TermPremiumCalcResponse:
        await self.ensure_reference_catalogue()
        if payload.product_id:
            product = await self.db.scalar(
                select(LifeInsuranceProduct).where(LifeInsuranceProduct.id == payload.product_id)
            )
            if product is None:
                raise AppError("LIFE_PRODUCT_NOT_FOUND", "Selected life product not found.", status.HTTP_404_NOT_FOUND)
        else:
            product = await self.db.scalar(
                select(LifeInsuranceProduct).where(LifeInsuranceProduct.product_category == "term_life")
            )
            if product is None:
                raise AppError("LIFE_PRODUCT_NOT_FOUND", "Default term life product not found.", status.HTTP_404_NOT_FOUND)

        if payload.age < product.min_entry_age or payload.age > product.max_entry_age:
            raise AppError("AGE_NOT_ELIGIBLE", "Applicant age is outside product entry age bounds.", status.HTTP_422_UNPROCESSABLE_CONTENT)
        if (
            payload.policy_term_years < product.min_policy_term_years
            or payload.policy_term_years > product.max_policy_term_years
        ):
            raise AppError("TERM_NOT_ELIGIBLE", "Policy term is outside product term bounds.", status.HTTP_422_UNPROCESSABLE_CONTENT)

        annual_base, rider_p, gst_p, total_annual = self._compute_premium_paise(
            product,
            age=payload.age,
            sum_assured_paise=payload.sum_assured_paise,
            policy_term_years=payload.policy_term_years,
            tobacco_user=payload.tobacco_user,
            selected_riders=payload.selected_riders,
        )
        return TermPremiumCalcResponse(
            product_name=product.name,
            sum_assured_paise=payload.sum_assured_paise,
            policy_term_years=payload.policy_term_years,
            payment_frequency=payload.payment_frequency,
            annual_base_premium_paise=annual_base,
            rider_premium_paise=rider_p,
            gst_paise=gst_p,
            total_annual_premium_paise=total_annual,
            monthly_equivalent_paise=int(round(total_annual / 12)),
            total_outlay_over_term_paise=total_annual * payload.policy_term_years,
            selected_riders=payload.selected_riders,
            factors=[
                f"Entry age: {payload.age} years",
                f"Sum assured: ₹{payload.sum_assured_paise // 100:,}",
                f"Policy term: {payload.policy_term_years} years",
                f"Tobacco declaration: {'Yes (higher mortality loading)' if payload.tobacco_user else 'No'}",
            ],
            underwriting_note=product.medical_underwriting_summary,
            is_demonstration=True,
            disclaimer="Indicative demonstration estimate — not a binding insurer quotation. Final acceptance depends on underwriting.",
            calculated_at=datetime.now(UTC),
        )

    def calculate_life_cover(self, payload: LifeCoverCalcRequest) -> LifeCoverCalcResponse:
        annual_expense = payload.monthly_household_expenses_inr * 12
        inf = payload.inflation_rate_percent / 100.0
        ret = payload.investment_return_percent / 100.0

        pv_needs = 0.0
        for yr in range(1, payload.support_years + 1):
            inflated = annual_expense * ((1.0 + inf) ** (yr - 1))
            pv_needs += inflated / ((1.0 + ret) ** yr)

        pv_int = int(round(pv_needs))
        existing_res = payload.existing_assets_inr + payload.existing_life_cover_inr
        net_cover = max(0, pv_int + payload.total_liabilities_inr + payload.future_goals_inr - existing_res)

        return LifeCoverCalcResponse(
            pv_family_needs_inr=pv_int,
            total_liabilities_inr=payload.total_liabilities_inr,
            future_goals_inr=payload.future_goals_inr,
            existing_resources_inr=existing_res,
            recommended_life_cover_inr=net_cover,
            educational_benchmark_range_inr=(
                payload.annual_income_inr * 10,
                payload.annual_income_inr * 20,
            ),
            assumptions_summary=(
                f"{payload.support_years} years support, {payload.inflation_rate_percent}% inflation, "
                f"{payload.investment_return_percent}% investment return"
            ),
            disclaimer="Informational estimate only — not personalised regulated financial advice.",
        )

    async def compare_plans(self, product_ids: list[UUID]) -> list[LifeProductResponse]:
        await self.ensure_reference_catalogue()
        products = (
            await self.db.scalars(
                select(LifeInsuranceProduct).where(LifeInsuranceProduct.id.in_(product_ids))
            )
        ).all()
        return [_to_product_response(p) for p in products]

    async def submit_application(
        self,
        principal: CurrentPrincipal,
        payload: LifeApplicationCreateRequest,
        *,
        idempotency_key: str,
    ) -> LifePolicyResponse:
        if not payload.consent_accepted:
            raise AppError(
                "CONSENT_REQUIRED",
                "Explicit consent is required to process medical and financial disclosures.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        existing_app = await self.db.scalar(
            select(LifeInsuranceApplication).where(
                LifeInsuranceApplication.customer_id == principal.user_id,
                LifeInsuranceApplication.idempotency_key == idempotency_key,
            )
        )
        if existing_app is not None:
            existing_pol = await self.db.scalar(
                select(LifeInsurancePolicy).where(LifeInsurancePolicy.application_id == existing_app.id)
            )
            if existing_pol is not None:
                return await self._to_policy_response(existing_pol)

        product = await self.db.scalar(
            select(LifeInsuranceProduct).where(LifeInsuranceProduct.id == payload.product_id)
        )
        if product is None:
            raise AppError("LIFE_PRODUCT_NOT_FOUND", "Selected life product not found.", status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        app_rec = LifeInsuranceApplication(
            customer_id=principal.user_id,
            product_id=product.id,
            application_reference=f"LAPP-{now.year}-{uuid4().hex[:8].upper()}",
            applicant_name=payload.applicant_name,
            applicant_age=payload.applicant_age,
            tobacco_user=payload.tobacco_user,
            occupation=payload.occupation,
            annual_income_paise=payload.annual_income_paise,
            sum_assured_paise=payload.sum_assured_paise,
            policy_term_years=payload.policy_term_years,
            payment_frequency=payload.payment_frequency,
            selected_riders_json=payload.selected_riders,
            medical_disclosures=payload.medical_disclosures,
            consent_accepted=True,
            application_status="submitted",
            idempotency_key=idempotency_key,
        )
        self.db.add(app_rec)
        await self.db.flush()

        annual_base, rider_p, gst_p, total_annual = self._compute_premium_paise(
            product,
            age=payload.applicant_age,
            sum_assured_paise=payload.sum_assured_paise,
            policy_term_years=payload.policy_term_years,
            tobacco_user=payload.tobacco_user,
            selected_riders=payload.selected_riders,
        )

        policy = LifeInsurancePolicy(
            customer_id=principal.user_id,
            product_id=product.id,
            application_id=app_rec.id,
            policy_reference=f"LIFE-DEMO-{now.year}-{uuid4().hex[:8].upper()}",
            insurer_name=product.insurer_name,
            plan_name=product.name,
            life_assured_name=payload.applicant_name,
            sum_assured_paise=payload.sum_assured_paise,
            policy_term_years=payload.policy_term_years,
            annual_premium_paise=annual_base + rider_p,
            gst_paise=gst_p,
            total_premium_paise=total_annual,
            payment_frequency=payload.payment_frequency,
            policy_status="demo_issued",
            is_demonstration=True,
            commencement_date=now,
            next_due_date=now + timedelta(days=365),
        )
        self.db.add(policy)
        await self.db.flush()

        self.db.add(
            LifeInsuranceNominee(
                policy_id=policy.id,
                customer_id=principal.user_id,
                full_name=payload.nominee.full_name,
                relationship=payload.nominee.relationship,
                date_of_birth=payload.nominee.date_of_birth,
                share_percent=payload.nominee.share_percent,
                appointee_name=payload.nominee.appointee_name,
            )
        )
        self.db.add(
            LifeAuditLog(
                customer_id=principal.user_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="life_application_submitted_demo",
                resource_type="life_policy",
                resource_id=str(policy.id),
                details_json={"is_demonstration": True},
            )
        )
        await self.db.commit()
        return await self._to_policy_response(policy)

    async def list_policies(self, principal: CurrentPrincipal) -> list[LifePolicyResponse]:
        policies = (
            await self.db.scalars(
                select(LifeInsurancePolicy)
                .where(LifeInsurancePolicy.customer_id == principal.user_id)
                .order_by(LifeInsurancePolicy.created_at.desc())
            )
        ).all()
        return [await self._to_policy_response(p) for p in policies]

    async def get_policy(self, principal: CurrentPrincipal, policy_id: UUID) -> LifePolicyResponse:
        policy = await self.db.scalar(
            select(LifeInsurancePolicy).where(
                LifeInsurancePolicy.id == policy_id,
                LifeInsurancePolicy.customer_id == principal.user_id,
            )
        )
        if policy is None:
            raise AppError("LIFE_POLICY_NOT_FOUND", "Life insurance policy not found.", status.HTTP_404_NOT_FOUND)
        return await self._to_policy_response(policy)

    async def add_or_update_nominee(
        self,
        principal: CurrentPrincipal,
        policy_id: UUID,
        payload: LifeNomineeInput,
        nominee_id: UUID | None = None,
    ) -> LifeNomineeResponse:
        policy = await self.db.scalar(
            select(LifeInsurancePolicy).where(
                LifeInsurancePolicy.id == policy_id,
                LifeInsurancePolicy.customer_id == principal.user_id,
            )
        )
        if policy is None:
            raise AppError("LIFE_POLICY_NOT_FOUND", "Life insurance policy not found.", status.HTTP_404_NOT_FOUND)

        if nominee_id:
            nominee = await self.db.scalar(
                select(LifeInsuranceNominee).where(
                    LifeInsuranceNominee.id == nominee_id,
                    LifeInsuranceNominee.policy_id == policy.id,
                    LifeInsuranceNominee.customer_id == principal.user_id,
                )
            )
            if nominee is None:
                raise AppError("NOMINEE_NOT_FOUND", "Nominee record not found.", status.HTTP_404_NOT_FOUND)
            nominee.full_name = payload.full_name
            nominee.relationship = payload.relationship
            nominee.date_of_birth = payload.date_of_birth
            nominee.share_percent = payload.share_percent
            nominee.appointee_name = payload.appointee_name
        else:
            nominee = LifeInsuranceNominee(
                policy_id=policy.id,
                customer_id=principal.user_id,
                full_name=payload.full_name,
                relationship=payload.relationship,
                date_of_birth=payload.date_of_birth,
                share_percent=payload.share_percent,
                appointee_name=payload.appointee_name,
            )
            self.db.add(nominee)

        await self.db.commit()
        return LifeNomineeResponse(
            id=nominee.id,
            policy_id=nominee.policy_id,
            full_name=nominee.full_name,
            relationship=nominee.relationship,
            date_of_birth=nominee.date_of_birth,
            share_percent=nominee.share_percent,
            appointee_name=nominee.appointee_name,
        )

    async def _to_policy_response(self, policy: LifeInsurancePolicy) -> LifePolicyResponse:
        nominees = (
            await self.db.scalars(
                select(LifeInsuranceNominee).where(LifeInsuranceNominee.policy_id == policy.id)
            )
        ).all()
        return LifePolicyResponse(
            id=policy.id,
            policy_reference=policy.policy_reference,
            application_id=policy.application_id,
            insurer_name=policy.insurer_name,
            plan_name=policy.plan_name,
            life_assured_name=policy.life_assured_name,
            sum_assured_paise=policy.sum_assured_paise,
            policy_term_years=policy.policy_term_years,
            annual_premium_paise=policy.annual_premium_paise,
            gst_paise=policy.gst_paise,
            total_premium_paise=policy.total_premium_paise,
            payment_frequency=policy.payment_frequency,
            policy_status=policy.policy_status,
            is_demonstration=policy.is_demonstration,
            nominees=[
                LifeNomineeResponse(
                    id=n.id,
                    policy_id=n.policy_id,
                    full_name=n.full_name,
                    relationship=n.relationship,
                    date_of_birth=n.date_of_birth,
                    share_percent=n.share_percent,
                    appointee_name=n.appointee_name,
                )
                for n in nominees
            ],
            commencement_date=policy.commencement_date,
            next_due_date=policy.next_due_date,
        )

    async def submit_death_claim(
        self, principal: CurrentPrincipal, payload: LifeClaimCreateRequest
    ) -> LifeClaimResponse:
        policy = await self.db.scalar(
            select(LifeInsurancePolicy).where(
                LifeInsurancePolicy.id == payload.policy_id,
                LifeInsurancePolicy.customer_id == principal.user_id,
            )
        )
        if policy is None:
            raise AppError("LIFE_POLICY_NOT_FOUND", "Life insurance policy not found.", status.HTTP_404_NOT_FOUND)

        claim = LifeInsuranceClaim(
            customer_id=principal.user_id,
            policy_id=policy.id,
            claim_reference=f"LCLM-{datetime.now(UTC).year}-{uuid4().hex[:8].upper()}",
            life_assured_name=payload.life_assured_name,
            date_of_death=payload.date_of_death,
            cause_of_death=payload.cause_of_death,
            claimant_name=payload.claimant_name,
            claimant_relationship=payload.claimant_relationship,
            claim_status="submitted",
        )
        self.db.add(claim)
        await self.db.commit()
        return await self._to_claim_response(claim)

    async def list_claims(self, principal: CurrentPrincipal) -> list[LifeClaimResponse]:
        claims = (
            await self.db.scalars(
                select(LifeInsuranceClaim)
                .where(LifeInsuranceClaim.customer_id == principal.user_id)
                .order_by(LifeInsuranceClaim.created_at.desc())
            )
        ).all()
        return [await self._to_claim_response(c) for c in claims]

    async def upload_claim_document(
        self,
        principal: CurrentPrincipal,
        claim_id: UUID,
        *,
        document_category: str,
        original_filename: str,
        content_type: str,
        file_base64: str,
    ) -> LifeClaimDocumentResponse:
        claim = await self.db.scalar(
            select(LifeInsuranceClaim).where(
                LifeInsuranceClaim.id == claim_id,
                LifeInsuranceClaim.customer_id == principal.user_id,
            )
        )
        if claim is None:
            raise AppError("LIFE_CLAIM_NOT_FOUND", "Life claim not found.", status.HTTP_404_NOT_FOUND)

        mime = content_type.lower()
        if mime not in ALLOWED_DOC_MIME_TYPES:
            raise AppError("UNSUPPORTED_MEDIA_TYPE", "Upload PDF, JPEG, PNG, or WebP documents.", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)

        try:
            raw = base64.b64decode(file_base64, validate=True)
        except Exception as exc:
            raise AppError("INVALID_FILE_ENCODING", "Invalid base64 file encoding.", status.HTTP_422_UNPROCESSABLE_CONTENT) from exc

        if len(raw) == 0 or len(raw) > MAX_DOC_BYTES:
            raise AppError("INVALID_FILE_SIZE", "File size must be between 1 byte and 10 MB.", status.HTTP_422_UNPROCESSABLE_CONTENT)

        from app.core.config import get_settings
        from app.modules.documents.service import scan_bytes_clamav
        from app.modules.vehicles.document_storage import validate_document_bytes

        checksum = validate_document_bytes(
            raw_bytes=raw,
            declared_mime=mime,
            max_bytes=MAX_DOC_BYTES,
        )
        scan_status, _scan_msg = scan_bytes_clamav(raw, get_settings())
        if scan_status == "infected":
            raise AppError(
                "MALWARE_DETECTED",
                "Uploaded document failed malware screening.",
                status.HTTP_422_UNPROCESSABLE_CONTENT,
            )
        dup = await self.db.scalar(
            select(LifeClaimDocument).where(
                LifeClaimDocument.claim_id == claim.id,
                LifeClaimDocument.sha256_checksum == checksum,
            )
        )
        if dup is not None:
            raise AppError("DUPLICATE_CLAIM_DOCUMENT", "This exact document was already uploaded.", status.HTTP_409_CONFLICT)

        doc = LifeClaimDocument(
            claim_id=claim.id,
            customer_id=principal.user_id,
            document_category=document_category,
            original_filename=original_filename[:255],
            content_type=mime,
            file_size=len(raw),
            sha256_checksum=checksum,
            ocr_status="extracted_for_verification",
            extracted_fields_json={
                "life_assured_name_hint": claim.life_assured_name,
                "date_of_death_hint": claim.date_of_death,
                "source_filename": original_filename,
                "bytes_scanned": len(raw),
                "verification_notice": "OCR extraction requires nominee and insurer verification; never auto-approves claims.",
            },
        )
        self.db.add(doc)
        await self.db.commit()
        return LifeClaimDocumentResponse(
            id=doc.id,
            claim_id=doc.claim_id,
            document_category=doc.document_category,
            original_filename=doc.original_filename,
            sha256_checksum=doc.sha256_checksum,
            ocr_status=doc.ocr_status,
            extracted_fields=doc.extracted_fields_json,
            created_at=doc.created_at,
        )

    async def _to_claim_response(self, claim: LifeInsuranceClaim) -> LifeClaimResponse:
        docs = (
            await self.db.scalars(
                select(LifeClaimDocument).where(LifeClaimDocument.claim_id == claim.id)
            )
        ).all()
        return LifeClaimResponse(
            id=claim.id,
            policy_id=claim.policy_id,
            claim_reference=claim.claim_reference,
            life_assured_name=claim.life_assured_name,
            date_of_death=claim.date_of_death,
            claimant_name=claim.claimant_name,
            claimant_relationship=claim.claimant_relationship,
            claim_status=claim.claim_status,
            documents=[
                LifeClaimDocumentResponse(
                    id=d.id,
                    claim_id=d.claim_id,
                    document_category=d.document_category,
                    original_filename=d.original_filename,
                    sha256_checksum=d.sha256_checksum,
                    ocr_status=d.ocr_status,
                    extracted_fields=d.extracted_fields_json,
                    created_at=d.created_at,
                )
                for d in docs
            ],
            created_at=claim.created_at,
        )

    def estimate_life_tax(self, payload: LifeTaxEstimateRequest) -> LifeTaxEstimateResponse:
        ten_percent_cap = int(payload.sum_assured_inr * 0.10)
        qualifies_10pct = payload.annual_life_premium_inr <= ten_percent_cap

        if payload.tax_regime == "new_regime":
            elig_80c_life = 0
            elig_80c_total = 0
        else:
            elig_80c_life = min(150_000, payload.annual_life_premium_inr, ten_percent_cap)
            elig_80c_total = min(150_000, elig_80c_life + payload.other_80c_investments_inr)

        if payload.policy_type == "ulip" and payload.issued_on_or_after_apr_2023 and payload.annual_life_premium_inr > 250_000:
            s10_status = "Potentially Taxable Maturity (ULIP aggregate annual premium > ₹2,50,000)"
        elif payload.policy_type != "ulip" and payload.issued_on_or_after_apr_2023 and payload.annual_life_premium_inr > 500_000:
            s10_status = "Potentially Taxable Maturity (Non-ULIP aggregate annual premium > ₹5,00,000 post-Apr 2023)"
        elif not qualifies_10pct:
            s10_status = "Not Exempt on Maturity (Annual premium exceeds 10% of Sum Assured)"
        else:
            s10_status = "Potentially Exempt under Section 10(10D) subject to aggregate premium & policy conditions"

        return LifeTaxEstimateResponse(
            financial_year=payload.financial_year,
            tax_regime=payload.tax_regime,
            eligible_80c_life_premium_inr=elig_80c_life,
            eligible_80c_total_inr=elig_80c_total,
            section_10_10d_maturity_status=s10_status,
            section_10_10d_death_benefit_note=(
                "Death benefit received by nominees is generally exempt under Section 10(10D), "
                "subject to statutory conditions."
            ),
            conditions=[
                "Ordinary life insurance premiums fall under Section 80C (Old Tax Regime), NOT Section 80D.",
                "Section 80C deduction is capped at ₹1,50,000 overall and requires annual premium ≤ 10% of Sum Assured.",
                "Section 10(10D) maturity exemption depends on issue date, 10% ratio, and ₹5L/₹2.5L aggregate premium limits.",
            ],
            disclaimer="Informational estimate only — not professional tax advice.",
        )

    def chat_life_assistant(self, message: str, language: str = "auto") -> LifeAssistantChatResponse:
        lower = message.lower()
        has_tamil = any("\u0b80" <= ch <= "\u0bff" for ch in message)
        is_tanglish = any(w in lower for w in ("evlo", "kidaikkuma", "epdi", "venum", "panrathu"))
        detected = "ta" if language == "ta" or has_tamil or is_tanglish else "en"
        escalate = any(k in lower for k in ("dispute", "rejected", "suicide", "legal", "lawyer"))

        for entry in LIFE_KB_ENTRIES:
            if any(kw in lower for kw in entry["keywords"]):
                return LifeAssistantChatResponse(
                    reply=str(entry["ta"] if detected == "ta" else entry["en"]),
                    detected_language=detected,
                    source_document=str(entry["source"]),
                    last_verified_date="2026-12-01",
                    human_handover_recommended=escalate,
                    disclaimer="InsureMate AI is informational only — not a licensed financial adviser, insurer, or claims authority.",
                )

        fallback = (
            "உங்கள் கேள்விக்கான துல்லியமான பாலிசி விவரம் இப்போது கிடைக்கவில்லை. மனித ஆதரவுக் குழுவைத் தொடர்பு கொள்ளவும்."
            if detected == "ta"
            else "I could not find a verified policy clause for that exact question. Please escalate to human support or review the insurer's policy wording."
        )
        return LifeAssistantChatResponse(
            reply=fallback,
            detected_language=detected,
            source_document="AutoInsure AI Verified Life Knowledge Base",
            last_verified_date="2026-12-01",
            human_handover_recommended=True,
            disclaimer="InsureMate AI is informational only — not a licensed financial adviser, insurer, or claims authority.",
        )

    async def admin_upsert_product(
        self,
        principal: CurrentPrincipal,
        payload: AdminLifeProductUpsertRequest,
        product_id: UUID | None = None,
    ) -> LifeProductResponse:
        if product_id:
            product = await self.db.scalar(
                select(LifeInsuranceProduct).where(LifeInsuranceProduct.id == product_id)
            )
            if product is None:
                raise AppError("LIFE_PRODUCT_NOT_FOUND", "Life product not found.", status.HTTP_404_NOT_FOUND)
            for k, v in payload.model_dump().items():
                setattr(product, k, v)
        else:
            product = LifeInsuranceProduct(
                **payload.model_dump(),
                payment_modes_json=["regular_pay"],
                riders_json=STANDARD_RIDERS[:2],
                exclusions_json=[],
                is_reference_only=False,
                is_active=True,
            )
            self.db.add(product)
        self.db.add(
            LifeAuditLog(
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="admin_upsert_life_product",
                resource_type="life_product",
                resource_id=payload.code,
                details_json={"product_category": payload.product_category},
            )
        )
        await self.db.commit()
        return _to_product_response(product)

    async def admin_list_claims(self) -> list[dict[str, Any]]:
        claims = (
            await self.db.scalars(
                select(LifeInsuranceClaim).order_by(LifeInsuranceClaim.created_at.desc()).limit(100)
            )
        ).all()
        return [
            {
                "id": str(c.id),
                "claim_reference": c.claim_reference,
                "date_of_death": c.date_of_death,
                "claim_status": c.claim_status,
                "created_at": c.created_at.isoformat(),
            }
            for c in claims
        ]

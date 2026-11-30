"""Insurance Education Service: Bilingual Glossary (EN/TA), Accident Guidance & Policy Comparison."""

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import Policy
from app.modules.phase9.schemas import (
    AccidentGuidanceStepResponse,
    GlossaryEntryResponse,
    PolicyComparisonItemResponse,
    PolicyComparisonRequest,
    PolicyComparisonResponse,
)

GLOSSARY_ENTRIES: list[GlossaryEntryResponse] = [
    GlossaryEntryResponse(
        slug="idv",
        term="IDV (Insured Declared Value)",
        term_ta="IDV (காப்பீடு செய்யப்பட்ட அறிவிக்கப்பட்ட மதிப்பு)",
        category="coverage",
        plain_english_summary="The maximum sum insured payable in case of total loss or theft of your vehicle, based on manufacturer price minus age-based depreciation.",
        plain_tamil_summary="வாகனம் முற்றிலும் சேதமடைந்தாலோ அல்லது திருடப்பட்டாலோ வழங்கப்படும் அதிகபட்ச காப்பீட்டுத் தொகை.",
        example="If your car's IDV is ₹6,50,000, that is the ceiling for a total-loss claim before deductible.",
        source_note="IRDAI Standard Motor Package Policy terminology (educational summary).",
    ),
    GlossaryEntryResponse(
        slug="zero-depreciation",
        term="Zero Depreciation (Bumper-to-Bumper) Add-on",
        term_ta="பூஜ்ஜிய தேய்மானம் (Zero Depreciation) கூடுதல் காப்பீடு",
        category="add_ons",
        plain_english_summary="Covers full replacement cost of rubber, plastic, nylon, and metal parts without deducting standard depreciation during partial-loss repairs.",
        plain_tamil_summary="பழுதுபார்ப்பின் போது பிளாஸ்டிக், ரப்பர் மற்றும் உலோக பாகங்களுக்கான தேய்மானக் கழிவு இல்லாமல் முழு தொகையைப் பெற உதவும்.",
        example="Standard policies deduct 50% on plastic parts; Zero Dep removes that deduction subject to policy terms.",
        source_note="Motor Own-Damage Add-on educational guide.",
    ),
    GlossaryEntryResponse(
        slug="ncb",
        term="NCB (No Claim Bonus)",
        term_ta="உரிமைகோரல் இல்லா போனஸ் (NCB)",
        category="renewals",
        plain_english_summary="A discount (20% to 50%) earned on your Own-Damage renewal premium for every claim-free policy year.",
        plain_tamil_summary="காப்பீட்டு ஆண்டில் எந்த உரிமைகோரலும் செய்யாததற்குப் புதுப்பித்தல் கட்டணத்தில் கிடைக்கும் தள்ளுபடி (20% முதல் 50%).",
        example="Five consecutive claim-free years generally qualify for a 50% NCB discount on Own-Damage premium.",
        source_note="India Motor Tariff NCB slab educational reference.",
    ),
    GlossaryEntryResponse(
        slug="deductible",
        term="Compulsory & Voluntary Deductible",
        term_ta="கட்டாய மற்றும் விருப்பக் கழிவுத் தொகை",
        category="claims",
        plain_english_summary="The fixed portion of every Own-Damage claim you pay out of pocket before the insurer pays the approved balance.",
        plain_tamil_summary="ஒவ்வொரு உரிமைகோரலிலும் காப்பீட்டு நிறுவனம் செலுத்துவதற்கு முன் நீங்கள் ஏற்க வேண்டிய நிலையான தொகை.",
        example="For private cars up to 1500cc, the standard compulsory deductible is ₹1,000.",
        source_note="Standard Motor Policy deductible structure.",
    ),
    GlossaryEntryResponse(
        slug="third-party-liability",
        term="Third-Party Liability Cover",
        term_ta="மூன்றாம் தரப்பு பொறுப்புக் காப்பீடு",
        category="coverage",
        plain_english_summary="Mandatory legal cover under the Motor Vehicles Act for injury, death, or property damage caused to another person by your vehicle.",
        plain_tamil_summary="உங்கள் வாகனத்தால் மற்றவர்களுக்கு ஏற்படும் காயம், உயிரிழப்பு அல்லது சொத்து சேதத்திற்கான சட்டப்பூர்வ கட்டாயக் காப்பீடு.",
        example="Does not cover damage to your own vehicle; Own-Damage or Comprehensive cover is needed for that.",
        source_note="Motor Vehicles Act mandatory requirement summary.",
    ),
    GlossaryEntryResponse(
        slug="cashless-garage",
        term="Cashless Network Garage",
        term_ta="பணமில்லா இணைப்புப் பணிமனை",
        category="repairs",
        plain_english_summary="An insurer-affiliated workshop where approved repair costs are settled directly with the insurer, leaving you to pay only deductibles and non-covered parts.",
        plain_tamil_summary="அங்கீகரிக்கப்பட்ட பழுதுபார்ப்பு செலவை காப்பீட்டு நிறுவனம் நேரடியாக பணிமனைக்குச் செலுத்தும் வசதி.",
        example="Verify cashless affiliation with your insurer before authorizing repairs.",
        source_note="AutoInsure AI Garage Network guidance.",
    ),
    GlossaryEntryResponse(
        slug="bima-bharosa",
        term="Bima Bharosa & Insurance Ombudsman",
        term_ta="பீமா பரோசா மற்றும் காப்பீட்டு குறைதீர்ப்பாளர்",
        category="grievances",
        plain_english_summary="IRDAI's official Bima Bharosa portal and the Council for Insurance Ombudsmen provide independent escalation if an insurer does not resolve your grievance satisfactorily.",
        plain_tamil_summary="காப்பீட்டு நிறுவனம் உங்கள் புகாரை தீர்க்காத பட்சத்தில் IRDAI-யின் பீமா பரோசா மற்றும் காப்பீட்டு குறைதீர்ப்பாளரிடம் மேல்முறையீடு செய்யலாம்.",
        example="Always keep your AutoInsure AI / insurer grievance reference number before escalating externally.",
        source_note="IRDAI policyholder protection framework.",
    ),
]

ACCIDENT_GUIDANCE_STEPS: list[AccidentGuidanceStepResponse] = [
    AccidentGuidanceStepResponse(
        step_number=1,
        title="Ensure Personal Safety & Emergency Care",
        title_ta="முதலில் பாதுகாப்பை உறுதிசெய்து அவசர உதவி பெறுங்கள்",
        checklist=[
            "Move yourself and passengers to a safe spot away from moving traffic and switch on hazard lights.",
            "Call emergency services (112 / Ambulance 108) immediately if anyone is injured.",
            "Do not argue or admit fault at the roadside; exchange basic contact and vehicle registration details calmly.",
        ],
        checklist_ta=[
            "பாதுகாப்பான இடத்திற்குச் சென்று அபாய விளக்குகளை (Hazard Lights) ஒளிர விடுங்கள்.",
            "காயம் ஏற்பட்டால் உடனடியாக அவசர எண் 112 அல்லது ஆம்புலன்ஸ் 108-ஐ அழைக்கவும்.",
            "மற்ற வாகன ஓட்டியின் பெயர், தொலைபேசி எண் மற்றும் வாகனப் பதிவு எண்ணைக் குறிக்கவும்.",
        ],
        safety_note="Life and medical safety always come before photos or paperwork.",
    ),
    AccidentGuidanceStepResponse(
        step_number=2,
        title="Document the Scene & Police Reporting",
        title_ta="சம்பவ இடத்தைப் பதிவு செய்து காவல்துறைக்குத் தெரிவிக்கவும்",
        checklist=[
            "Take clear photos of vehicle damage, number plates, road conditions, and surrounding landmarks if safe.",
            "File an FIR / CSR at the nearest police station for third-party injury, theft, major collision, or hit-and-run.",
            "Request Roadside Assistance in AutoInsure AI if your vehicle is immobile.",
        ],
        checklist_ta=[
            "பாதுகாப்பாக இருந்தால் வாகன சேதம், எண் பலகை மற்றும் சாலை நிலையை புகைப்படம் எடுக்கவும்.",
            "திருட்டு, மூன்றாம் தரப்பு காயம் அல்லது பெரிய விபத்து எனில் காவல் நிலையத்தில் FIR / CSR பதிவு செய்யவும்.",
            "வாகனம் நகர முடியாவிட்டால் AutoInsure AI மூலம் சாலை உதவி (Roadside Assistance) கோரவும்.",
        ],
        safety_note="Never stand in active traffic lanes to capture photos.",
    ),
    AccidentGuidanceStepResponse(
        step_number=3,
        title="Submit Claim & Wait for Surveyor Inspection",
        title_ta="உரிமைகோரல் சமர்ப்பித்து மதிப்பீட்டாளர் ஆய்வுக்குக் காத்திருக்கவும்",
        checklist=[
            "Submit your claim in AutoInsure AI with accurate incident details, RC, Driving Licence, and photos.",
            "Wait for surveyor assignment/inspection before authorizing major dismantling unless instructed by your insurer.",
            "Use verified network garages for cashless convenience where affiliated with your policy.",
        ],
        checklist_ta=[
            "AutoInsure AI-ல் துல்லியமான விபத்து விவரங்கள், RC மற்றும் ஓட்டுநர் உரிமத்துடன் உரிமைகோரல் சமர்ப்பிக்கவும்.",
            "காப்பீட்டு மதிப்பீட்டாளர் ஆய்வு முடிந்த பிறகே பெரிய பழுதுபார்ப்புகளுக்கு அனுமதி அளிக்கவும்.",
            "உங்கள் காப்பீட்டு நிறுவனத்துடன் இணைந்த பணமில்லா பணிமனைகளைத் தேர்ந்தெடுக்கவும்.",
        ],
        safety_note="Educational guidance only; final claim admissibility follows your policy contract.",
    ),
]


class EducationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    def list_glossary(
        self, *, query: str | None = None, category: str | None = None
    ) -> list[GlossaryEntryResponse]:
        entries = GLOSSARY_ENTRIES
        if category:
            entries = [e for e in entries if e.category == category]
        if query:
            q = query.strip().lower()
            entries = [
                e
                for e in entries
                if q in e.term.lower()
                or q in e.term_ta.lower()
                or q in e.plain_english_summary.lower()
                or q in e.plain_tamil_summary.lower()
            ]
        return entries

    def get_accident_guidance(self) -> list[AccidentGuidanceStepResponse]:
        return ACCIDENT_GUIDANCE_STEPS

    async def compare_policies(
        self, principal: CurrentPrincipal, payload: PolicyComparisonRequest
    ) -> PolicyComparisonResponse:
        res = await self.db.execute(
            select(Policy).where(
                Policy.customer_id == principal.user_id,
                Policy.id.in_(payload.policy_ids),
            )
        )
        policies = list(res.scalars().all())
        if len(policies) != len(payload.policy_ids):
            raise AppError(
                "POLICY_NOT_FOUND",
                "One or more selected policies were not found in your account.",
                status.HTTP_404_NOT_FOUND,
            )

        by_id = {p.id: p for p in policies}
        items: list[PolicyComparisonItemResponse] = []
        for pid in payload.policy_ids:
            p = by_id[pid]
            details = p.coverage_summary_json or {}
            add_ons_raw = details.get("add_ons") or details.get("addons") or []
            add_ons = [str(a) for a in add_ons_raw] if isinstance(add_ons_raw, list) else []
            deductible_total = int(p.compulsory_deductible_paise or 0) + int(p.voluntary_deductible_paise or 0)
            items.append(
                PolicyComparisonItemResponse(
                    policy_id=p.id,
                    policy_number=p.policy_number,
                    insurer_name=p.insurer_name,
                    policy_type=p.policy_type,
                    status=p.status,
                    idv_paise=int(p.idv_paise or 0),
                    premium_paise=int(p.total_premium_paise or p.premium_amount_paise or 0),
                    deductible_paise=deductible_total if deductible_total > 0 else None,
                    ncb_percent=int(p.ncb_percentage) if p.ncb_percentage is not None else None,
                    add_ons=add_ons,
                    start_date=p.effective_from.date().isoformat() if p.effective_from else None,
                    end_date=p.effective_to.date().isoformat() if p.effective_to else None,
                    provenance_note="Values read directly from your verified AutoInsure AI policy records.",
                )
            )

        return PolicyComparisonResponse(
            items=items,
            disclaimer="Comparison reflects fields stored on your policies; refer to your official policy schedule PDF for complete exclusions.",
        )

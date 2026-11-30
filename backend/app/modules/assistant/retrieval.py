"""Approved insurance knowledge base & bilingual glossary retrieval (RAG)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.models import KnowledgeArticle, KnowledgeChunk
from app.modules.assistant.schemas import SourceReferenceResponse, SupportedLanguage


@dataclass(frozen=True)
class RetrievedKnowledgeChunk:
    source: SourceReferenceResponse
    content: str
    score: int


# Verified baseline approved knowledge (used when DB KB has not been seeded yet)
_APPROVED_BASELINE_KB: tuple[dict[str, object], ...] = (
    {
        "slug": "motor-coverage-types",
        "title": "Comprehensive vs Third-Party Motor Insurance",
        "section": "Coverage Overview",
        "language": "en",
        "version": "1.0",
        "route_url": "/policies",
        "keywords": ("comprehensive", "third party", "third-party", "own damage", "idv", "cover"),
        "content": (
            "Third-party liability insurance covers legal liability for injury/death or property damage "
            "caused to third parties, as mandated by the Motor Vehicles Act. Comprehensive motor insurance "
            "includes third-party liability plus Own Damage cover for your insured vehicle (subject to IDV, "
            "compulsory/voluntary deductibles, exclusions, and add-ons such as Zero Depreciation or Roadside Assistance)."
        ),
    },
    {
        "slug": "motor-coverage-types-ta",
        "title": "Comprehensive மற்றும் Third-Party காப்பீடு விளக்கம்",
        "section": "காப்பீட்டு விவரம் (Coverage Glossary)",
        "language": "ta",
        "version": "1.0",
        "route_url": "/policies",
        "keywords": ("comprehensive", "third party", "காப்பீடு", "cover", "idv", "பாலிசி"),
        "content": (
            "Third-Party காப்பீடு மூன்றாம் தரப்பினருக்கு ஏற்படும் சேதங்களுக்கு மட்டுமே பாதுகாப்பு தரும். "
            "Comprehensive காப்பீடு மூன்றாம் தரப்பு பாதுகாப்போடு உங்கள் வாகனத்தின் Own Damage சேதங்களுக்கும் "
            "(IDV, deductible மற்றும் விதிவிலக்குகளுக்கு உட்பட்டு) பாதுகாப்பு வழங்கும். துல்லியமான விதிமுறைகளுக்கு உங்கள் பாலிசி ஆவணத்தைப் பார்க்கவும்."
        ),
    },
    {
        "slug": "claims-process-guide",
        "title": "Motor Claim Steps & Registration Distinction",
        "section": "Claim Submission & Assessment",
        "language": "en",
        "version": "1.0",
        "route_url": "/claims",
        "keywords": ("claim", "status", "surveyor", "settlement", "repair", "approve", "next step"),
        "content": (
            "Submitting a claim on AutoInsure AI assigns a platform reference (CLM-YYYY-XXXXXXXX) and queues "
            "registration with your insurer. Claim approval, surveyor assessment, and settlement amounts are "
            "authorized strictly by your insurer/surveyor — never by AI predictions."
        ),
    },
    {
        "slug": "claims-process-guide-ta",
        "title": "Claim நிலை மற்றும் செயல்முறை வழிகாட்டி",
        "section": "Claim வழிகாட்டி",
        "language": "ta",
        "version": "1.0",
        "route_url": "/claims",
        "keywords": ("claim", "நிலை", "தாவா", "surveyor", "ஆவணம்"),
        "content": (
            "AutoInsure AI-ல் claim சமர்ப்பித்தவுடன் CLM-YYYY-XXXXXXXX எண் வழங்கப்படும். "
            "உண்மையான claim ஒப்புதல் மற்றும் settlement தொகை காப்பீட்டு நிறுவனம் மற்றும் surveyor ஆய்வின் மூலமே உறுதி செய்யப்படும்."
        ),
    },
    {
        "slug": "document-verification-guide",
        "title": "Claim & Vehicle Document Requirements",
        "section": "Upload & Verification Rules",
        "language": "en",
        "version": "1.0",
        "route_url": "/documents",
        "keywords": ("document", "documents", "missing", "upload", "rc", "licence", "ocr", "fir", "estimate"),
        "content": (
            "Required claim documents depend on your claim type (typically RC Book, Driving Licence, Policy Copy, "
            "accident photos, and repair estimate; FIR copy is conditional on theft, fire, or third-party involvement). "
            "Uploading a file or completing OCR extraction does not mark it verified until authorized review passes."
        ),
    },
    {
        "slug": "renewal-and-payment-guide",
        "title": "Policy Renewal & Payment Confirmation Rules",
        "section": "Renewal Workflow",
        "language": "en",
        "version": "1.0",
        "route_url": "/payments",
        "keywords": ("renew", "renewal", "expire", "expiry", "payment", "premium", "ncb"),
        "content": (
            "Check your policy expiry date and No Claim Bonus (NCB) before renewing. Completing a premium payment "
            "moves a renewal request to issuance_pending; actual renewal takes effect only once the insurer issues "
            "the renewed policy document."
        ),
    },
    {
        "slug": "protection-addons-guide",
        "title": "Vehicle Protection Add-ons & Limitations",
        "section": "Add-on Categories",
        "language": "en",
        "version": "1.0",
        "route_url": "/policies/quotes",
        "keywords": ("protect", "protection", "zero dep", "depreciation", "roadside", "engine", "rti", "consumables", "addon"),
        "content": (
            "Common motor protection add-ons include Zero Depreciation, Engine Protection, Roadside Assistance, "
            "Return-to-Invoice (RTI), Consumables Cover, and Personal Accident cover. Eligibility, vehicle age limits, "
            "and pricing depend on your insurer's underwriting rules and live quote availability."
        ),
    },
)


async def retrieve_approved_knowledge(
    db: AsyncSession,
    *,
    query: str,
    language: SupportedLanguage,
    max_chunks: int = 3,
) -> list[RetrievedKnowledgeChunk]:
    """Search approved DB knowledge chunks (active only), falling back to approved baseline KB."""
    tokens = {
        tok
        for tok in "".join(ch.lower() if ch.isalnum() or "\u0b80" <= ch <= "\u0bff" else " " for ch in query).split()
        if len(tok) >= 2
    }
    results: list[RetrievedKnowledgeChunk] = []
    seen_texts: set[str] = set()

    stmt = (
        select(KnowledgeArticle, KnowledgeChunk)
        .join(KnowledgeChunk, KnowledgeChunk.article_id == KnowledgeArticle.id)
        .where(KnowledgeArticle.is_active.is_(True), KnowledgeChunk.is_active.is_(True))
    )
    rows = (await db.execute(stmt)).all()
    for idx, (art, chunk) in enumerate(rows, start=1):
        haystack = f"{art.title} {chunk.section} {chunk.keywords_text} {chunk.content}".lower()
        score = sum(2 for tok in tokens if tok in haystack)
        if art.language == language:
            score += 1
        if score <= 1 and tokens:
            continue
        norm = chunk.content.strip().lower()[:160]
        if norm in seen_texts:
            continue
        seen_texts.add(norm)
        results.append(
            RetrievedKnowledgeChunk(
                source=SourceReferenceResponse(
                    source_id=f"kb_{idx}",
                    source_type="knowledge_article",
                    source_reference=art.slug,
                    title=art.title,
                    document_version=art.version,
                    section=chunk.section,
                    page_number=chunk.page_number,
                    route_url=None,
                ),
                content=chunk.content,
                score=score,
            )
        )

    # Supplement from approved baseline KB when DB has no matching custom articles
    if not results:
        for idx, item in enumerate(_APPROVED_BASELINE_KB, start=1):
            kws = item["keywords"]
            text = str(item["content"])
            title = str(item["title"])
            haystack = f"{title} {text} {' '.join(str(k) for k in kws)}".lower()  # type: ignore[attr-defined]
            score = sum(2 for tok in tokens if tok in haystack)
            if item["language"] == language:
                score += 2
            if score < 2 and tokens:
                continue
            norm = text.strip().lower()[:160]
            if norm in seen_texts:
                continue
            seen_texts.add(norm)
            results.append(
                RetrievedKnowledgeChunk(
                    source=SourceReferenceResponse(
                        source_id=f"kb_base_{idx}",
                        source_type="knowledge_article",
                        source_reference=str(item["slug"]),
                        title=title,
                        document_version=str(item["version"]),
                        section=str(item["section"]),
                        page_number=None,
                        route_url=str(item["route_url"]),
                    ),
                    content=text,
                    score=score,
                )
            )

    results.sort(key=lambda r: r.score, reverse=True)
    return results[:max_chunks]

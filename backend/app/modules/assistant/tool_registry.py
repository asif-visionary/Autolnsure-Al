"""Fixed, Pydantic-validated read-only tool registry strictly scoped to authenticated customer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentPrincipal
from app.modules.dashboard.models import Claim, Policy, Vehicle
from app.modules.documents.models import ClaimDocumentRequirement, Document
from app.modules.insurance.models import RenewalRequest
from app.modules.insurance.state_machines import mask_identifier
from app.modules.payments.models import Payment, PremiumObligation
from app.modules.services.models import RepairJob


class EmptyToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClaimIdToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID | None = None


ALLOWED_TOOLS: dict[str, type[BaseModel]] = {
    "get_my_policies": EmptyToolArgs,
    "get_my_claims": EmptyToolArgs,
    "get_my_claim_documents": ClaimIdToolArgs,
    "get_my_vehicles": EmptyToolArgs,
    "get_my_renewals": EmptyToolArgs,
    "get_my_repairs": EmptyToolArgs,
    "get_approved_protection_catalog": EmptyToolArgs,
}


@dataclass(frozen=True)
class ToolExecutionResult:
    tool_name: str
    data: dict[str, Any]
    sources: list[dict[str, Any]]


async def execute_allowed_tool(
    db: AsyncSession,
    *,
    principal: CurrentPrincipal,
    tool_name: str,
    raw_args: dict[str, Any] | None = None,
) -> ToolExecutionResult:
    """Execute a strictly allowlisted read-only tool bound to principal.user_id.

    Model-supplied customer_id arguments are rejected (`extra='forbid'`).
    """
    schema_cls = ALLOWED_TOOLS.get(tool_name)
    if schema_cls is None:
        raise ValueError(f"Tool '{tool_name}' is not in the allowlist.")
    parsed_args = schema_cls.model_validate(raw_args or {})
    customer_id = principal.user_id

    if tool_name == "get_my_policies":
        pol_stmt = (
            select(Policy)
            .where(Policy.customer_id == customer_id)
            .order_by(desc(Policy.created_at))
            .limit(10)
        )
        pol_rows = (await db.execute(pol_stmt)).scalars().all()
        items = [
            {
                "id": str(p.id),
                "policy_number_masked": p.policy_number_masked or mask_identifier(p.policy_number),
                "insurer_name": p.insurer_name,
                "policy_type": p.policy_type,
                "product_name": p.product_name,
                "status": p.status,
                "verification_status": p.verification_status,
                "idv_paise": p.idv_paise,
                "total_premium_paise": p.total_premium_paise,
                "compulsory_deductible_paise": p.compulsory_deductible_paise,
                "voluntary_deductible_paise": p.voluntary_deductible_paise,
                "ncb_percentage": p.ncb_percentage,
                "coverage_summary": p.coverage_summary_json or {},
                "effective_from": p.effective_from.isoformat(),
                "effective_to": p.effective_to.isoformat() if p.effective_to else None,
            }
            for p in pol_rows
        ]
        sources = [
            {
                "source_id": f"pol_{idx}",
                "source_type": "policy_record",
                "source_reference": item["policy_number_masked"],
                "title": f"{item['insurer_name']} ({item['policy_type']})",
                "route_url": f"/policies/{item['id']}",
            }
            for idx, item in enumerate(items, start=1)
        ]
        return ToolExecutionResult(tool_name=tool_name, data={"policies": items}, sources=sources)

    if tool_name == "get_my_claims":
        clm_stmt = (
            select(Claim)
            .where(Claim.customer_id == customer_id)
            .order_by(desc(Claim.created_at))
            .limit(10)
        )
        clm_rows = (await db.execute(clm_stmt)).scalars().all()
        # STRICTLY customer_status only — never internal_status or fraud_review_flagged
        clm_items = [
            {
                "id": str(c.id),
                "claim_number": c.claim_number,
                "claim_type": c.claim_type,
                "customer_status": c.customer_status,
                "insurer_registration_status": c.insurer_registration_status,
                "accident_at": c.accident_at.isoformat(),
                "created_at": c.created_at.isoformat(),
            }
            for c in clm_rows
        ]
        clm_sources = [
            {
                "source_id": f"clm_{idx}",
                "source_type": "claim_record",
                "source_reference": item["claim_number"],
                "title": f"Claim {item['claim_number']} ({item['customer_status']})",
                "route_url": f"/claims/{item['id']}",
            }
            for idx, item in enumerate(clm_items, start=1)
        ]
        return ToolExecutionResult(tool_name=tool_name, data={"claims": clm_items}, sources=clm_sources)

    if tool_name == "get_my_claim_documents":
        if not isinstance(parsed_args, ClaimIdToolArgs):
            raise ValueError("Invalid tool arguments for get_my_claim_documents")
        doc_stmt = (
            select(Document)
            .where(Document.customer_id == customer_id, Document.deleted_at.is_(None))
            .order_by(desc(Document.created_at))
            .limit(15)
        )
        docs = (await db.execute(doc_stmt)).scalars().all()
        req_stmt = select(ClaimDocumentRequirement).where(
            ClaimDocumentRequirement.customer_id == customer_id
        )
        if parsed_args.claim_id is not None:
            req_stmt = req_stmt.where(ClaimDocumentRequirement.claim_id == parsed_args.claim_id)
        reqs = (await db.execute(req_stmt)).scalars().all()
        return ToolExecutionResult(
            tool_name=tool_name,
            data={
                "documents": [
                    {
                        "id": str(d.id),
                        "document_type": d.document_type,
                        "original_filename": d.original_filename,
                        "upload_status": d.upload_status,
                        "processing_status": d.processing_status,
                        "verification_status": d.verification_status,
                    }
                    for d in docs
                ],
                "checklist": [
                    {
                        "claim_id": str(r.claim_id),
                        "requirement_type": r.requirement_type,
                        "status": r.status,
                    }
                    for r in reqs
                ],
            },
            sources=[
                {
                    "source_id": "doc_vault",
                    "source_type": "document_checklist",
                    "source_reference": "customer_documents",
                    "title": "Your Document Vault & Checklist",
                    "route_url": "/documents",
                }
            ],
        )

    if tool_name == "get_my_vehicles":
        veh_stmt = (
            select(Vehicle)
            .where(Vehicle.customer_id == customer_id, Vehicle.deleted_at.is_(None))
            .order_by(desc(Vehicle.created_at))
            .limit(10)
        )
        veh_rows = (await db.execute(veh_stmt)).scalars().all()
        veh_items = [
            {
                "id": str(v.id),
                "registration_number": (
                    f"{v.registration_number[:4]}****{v.registration_number[-4:]}"
                    if len(v.registration_number) > 8
                    else f"****{v.registration_number[-4:]}"
                ),
                "make": v.make,
                "model": v.model,
                "manufacturing_year": v.manufacturing_year,
                "verification_status": v.verification_status,
            }
            for v in veh_rows
        ]
        return ToolExecutionResult(
            tool_name=tool_name,
            data={"vehicles": veh_items},
            sources=[
                {
                    "source_id": "veh_list",
                    "source_type": "vehicle_record",
                    "source_reference": "customer_vehicles",
                    "title": "Your Registered Vehicles",
                    "route_url": "/vehicles",
                }
            ],
        )

    if tool_name == "get_my_renewals":
        ren_stmt = (
            select(RenewalRequest)
            .where(RenewalRequest.customer_id == customer_id)
            .order_by(desc(RenewalRequest.requested_at))
            .limit(10)
        )
        ob_stmt = (
            select(PremiumObligation)
            .where(PremiumObligation.customer_id == customer_id)
            .order_by(desc(PremiumObligation.created_at))
            .limit(10)
        )
        pay_stmt = (
            select(Payment)
            .where(Payment.customer_id == customer_id)
            .order_by(desc(Payment.created_at))
            .limit(5)
        )
        renewals = (await db.execute(ren_stmt)).scalars().all()
        obs = (await db.execute(ob_stmt)).scalars().all()
        pays = (await db.execute(pay_stmt)).scalars().all()
        return ToolExecutionResult(
            tool_name=tool_name,
            data={
                "renewals": [
                    {
                        "id": str(r.id),
                        "policy_id": str(r.policy_id),
                        "request_status": r.request_status,
                        "requested_at": r.requested_at.isoformat(),
                    }
                    for r in renewals
                ],
                "obligations": [
                    {
                        "id": str(o.id),
                        "policy_id": str(o.policy_id) if o.policy_id else None,
                        "amount_paise": o.amount_paise,
                        "status": o.status,
                    }
                    for o in obs
                ],
                "recent_payments": [
                    {
                        "id": str(p.id),
                        "amount_paise": p.amount_paise,
                        "payment_status": p.payment_status,
                    }
                    for p in pays
                ],
            },
            sources=[
                {
                    "source_id": "ren_pay",
                    "source_type": "renewal_and_payment",
                    "source_reference": "customer_payments",
                    "title": "Your Renewals & Premium Obligations",
                    "route_url": "/payments",
                }
            ],
        )

    if tool_name == "get_my_repairs":
        rep_stmt = (
            select(RepairJob)
            .where(RepairJob.customer_id == customer_id)
            .order_by(desc(RepairJob.updated_at))
            .limit(10)
        )
        rep_rows = (await db.execute(rep_stmt)).scalars().all()
        return ToolExecutionResult(
            tool_name=tool_name,
            data={
                "repairs": [
                    {
                        "id": str(r.id),
                        "repair_reference": r.repair_reference,
                        "repair_status": r.repair_status,
                        "delay_reason_customer": r.delay_reason_customer,
                    }
                    for r in rep_rows
                ]
            },
            sources=[
                {
                    "source_id": "rep_list",
                    "source_type": "repair_record",
                    "source_reference": "customer_repairs",
                    "title": "Your Repair Tracking Records",
                    "route_url": "/repairs",
                }
            ],
        )

    # get_approved_protection_catalog
    return ToolExecutionResult(
        tool_name=tool_name,
        data={
            "protection_categories": [
                {"code": "own_damage", "name": "Own-Damage Protection", "note": "Covers accidental damage/theft subject to IDV & deductibles."},
                {"code": "third_party", "name": "Third-Party Liability", "note": "Mandatory Motor Vehicles Act liability cover."},
                {"code": "zero_dep", "name": "Zero-Depreciation Add-on", "note": "Subject to vehicle age and insurer eligibility."},
                {"code": "roadside_assist", "name": "Roadside Assistance", "note": "Towing/battery/minor roadside help subject to policy add-on terms."},
                {"code": "engine_protect", "name": "Engine Protection", "note": "Covers hydrostatic lock / oil leakage subject to insurer wording."},
                {"code": "rti", "name": "Return-to-Invoice (RTI)", "note": "Invoice-value protection in total-loss/theft cases where eligible."},
                {"code": "consumables", "name": "Consumables Cover", "note": "Covers nuts, bolts, engine oil, and coolant during covered repairs."},
                {"code": "personal_accident", "name": "Personal Accident Cover", "note": "Owner-driver accidental disability/death cover."},
            ]
        },
        sources=[
            {
                "source_id": "cat_prot",
                "source_type": "approved_catalog",
                "source_reference": "motor_protection_catalog",
                "title": "Approved Motor Protection Categories",
                "route_url": "/policies/quotes",
            }
        ],
    )

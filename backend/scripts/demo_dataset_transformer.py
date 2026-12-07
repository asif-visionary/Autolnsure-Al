"""Dataset-to-demo transformation layer for AutoInsure AI synthetic demo accounts.

Reads benchmark distributions from dataset/fraud_oracle.csv and dataset/insurance_claims.csv
(and aggregate CAS summaries from ppauto_pos.csv / comauto_pos.csv) without modifying raw
files, without copying direct identifiers or leakage columns, and without exposing PII.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

EXCLUDED_GOVERNANCE_FILES: frozenset[str] = frozenset(
    {
        "Research_DUAs_Report_Q3_2026.xlsx",
        "LDS_REQUEST_WORKSHEET_2026_11_12.xlsx",
    }
)
EXCLUDED_LEAKAGE_COLUMNS: frozenset[str] = frozenset(
    {
        "PolicyNumber",
        "policy_number",
        "injury_claim",
        "property_claim",
        "vehicle_claim",
        "IPAnnualReimbursementAmt",
        "OPAnnualReimbursementAmt",
    }
)


@dataclass(frozen=True)
class BenchmarkDistributions:
    fraud_oracle_rows: int
    fraud_oracle_positive_rate: float
    insurance_claims_rows: int
    insurance_claims_avg_total: float
    cas_ppauto_rows: int
    excluded_files: tuple[str, ...]
    excluded_leakage_columns: tuple[str, ...]


@dataclass(frozen=True)
class CustomerDemoBundle:
    index: int
    code: str
    customer_id: UUID
    vehicle_id: UUID
    policy_id: UUID
    coverage_id: UUID
    addon_id: UUID
    claim_id: UUID
    damage_id: UUID
    event_ids: tuple[UUID, ...]
    info_request_id: UUID
    assessment_id: UUID
    decision_id: UUID
    settlement_id: UUID
    notif_id: UUID
    pref_id: UUID
    activity_id: UUID
    ticket_id: UUID
    grievance_id: UUID
    raw: dict[str, Any]


def load_benchmark_distributions(repo_root: Path) -> BenchmarkDistributions:
    dataset_dir = repo_root / "dataset"
    fo_rows = 0
    fo_pos = 0
    fo_path = dataset_dir / "fraud_oracle.csv"
    if fo_path.exists():
        with fo_path.open("r", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                fo_rows += 1
                if str(row.get("FraudFound_P", "")).strip() == "1":
                    fo_pos += 1

    ic_rows = 0
    ic_sum = 0.0
    ic_path = dataset_dir / "insurance_claims.csv"
    if ic_path.exists():
        with ic_path.open("r", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                ic_rows += 1
                try:
                    ic_sum += float(row.get("total_claim_amount") or 0.0)
                except ValueError:
                    pass

    cas_rows = 0
    cas_path = dataset_dir / "ppauto_pos.csv"
    if cas_path.exists():
        with cas_path.open("r", encoding="utf-8", errors="replace") as f:
            cas_rows = sum(1 for _ in csv.DictReader(f))

    return BenchmarkDistributions(
        fraud_oracle_rows=fo_rows,
        fraud_oracle_positive_rate=round((fo_pos / fo_rows) * 100.0, 2) if fo_rows else 0.0,
        insurance_claims_rows=ic_rows,
        insurance_claims_avg_total=round(ic_sum / ic_rows, 2) if ic_rows else 0.0,
        cas_ppauto_rows=cas_rows,
        excluded_files=tuple(sorted(EXCLUDED_GOVERNANCE_FILES)),
        excluded_leakage_columns=tuple(sorted(EXCLUDED_LEAKAGE_COLUMNS)),
    )


def build_customer_demo_bundles(manifest_path: Path | None = None) -> list[CustomerDemoBundle]:
    path = manifest_path or (Path(__file__).resolve().parent / "demo_manifest.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    bundles: list[CustomerDemoBundle] = []

    for idx, entry in enumerate(data["customers"], start=1):
        tag = f"autoinsure-demo-customer-{idx:03d}"
        bundles.append(
            CustomerDemoBundle(
                index=idx,
                code=entry["code"],
                customer_id=uuid5(NAMESPACE_URL, tag),
                vehicle_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-vehicle-{idx:03d}"),
                policy_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-policy-{idx:03d}"),
                coverage_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-coverage-{idx:03d}"),
                addon_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-addon-{idx:03d}"),
                claim_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-claim-{idx:03d}"),
                damage_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-damage-{idx:03d}"),
                event_ids=(
                    uuid5(NAMESPACE_URL, f"autoinsure-demo-claim-event-{idx:03d}"),
                    uuid5(NAMESPACE_URL, f"autoinsure-demo-claim-event-{idx:03d}-2"),
                    uuid5(NAMESPACE_URL, f"autoinsure-demo-claim-event-{idx:03d}-3"),
                ),
                info_request_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-info-req-{idx:03d}"),
                assessment_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-assessment-{idx:03d}"),
                decision_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-decision-{idx:03d}"),
                settlement_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-settlement-{idx:03d}"),
                notif_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-notif-{idx:03d}"),
                pref_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-pref-{idx:03d}"),
                activity_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-activity-{idx:03d}"),
                ticket_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-ticket-{idx:03d}"),
                grievance_id=uuid5(NAMESPACE_URL, f"autoinsure-demo-grievance-{idx:03d}"),
                raw=entry,
            )
        )
    return bundles

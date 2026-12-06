"""14-Account Live Authentication, Role & Portal Verification Script (Dev/Test only).

Usage:
    backend\\.venv\\Scripts\\python.exe scripts/verify_demo_accounts.py --api-base http://127.0.0.1:8001/api/v1
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import os
import sys
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

_ROOT_DIR = Path(__file__).resolve().parents[1]
_BACKEND_DIR = _ROOT_DIR / "backend"
load_dotenv(_BACKEND_DIR / ".env", override=False)

_SEEDER_SPEC = importlib.util.spec_from_file_location(
    "seed_demo_accounts", _ROOT_DIR / "scripts" / "seed_demo_accounts.py"
)
assert _SEEDER_SPEC is not None and _SEEDER_SPEC.loader is not None
_SEEDER = importlib.util.module_from_spec(_SEEDER_SPEC)
sys.modules["seed_demo_accounts"] = _SEEDER
_SEEDER_SPEC.loader.exec_module(_SEEDER)


def _role_endpoint_checks(backend_role: str) -> tuple[str, str]:
    """Return (permitted_get_path, prohibited_get_path) relative to /api/v1."""
    if backend_role == "customer":
        return "/customer/dashboard", "/staff/profile"
    if backend_role == "claims_officer":
        return "/staff/motor/decisions", "/super-admin/approvals"
    if backend_role == "underwriter":
        return "/staff/profile", "/staff/motor/decisions"
    if backend_role == "document_verifier":
        return "/staff/profile", "/staff/motor/decisions"
    if backend_role == "fraud_investigator":
        return "/staff/profile", "/super-admin/approvals"
    if backend_role == "customer_support":
        return "/staff/profile", "/admin/reports/overview"
    if backend_role == "finance_manager":
        return "/staff/profile", "/admin/reports/overview"
    if backend_role == "operations_supervisor":
        return "/staff/profile", "/super-admin/approvals"
    if backend_role == "admin":
        return "/admin/reports/overview", "/super-admin/approvals"
    if backend_role == "super_admin":
        return "/super-admin/approvals", "/customer/claims"
    return "/staff/profile", "/super-admin/approvals"


def _expected_portal_path(backend_role: str) -> str:
    if backend_role == "customer":
        return "/customer/dashboard"
    if backend_role == "claims_officer":
        return "/claims/dashboard"
    if backend_role == "fraud_investigator":
        return "/fraud/dashboard"
    if backend_role == "finance_manager":
        return "/finance/dashboard"
    if backend_role == "admin":
        return "/admin/overview"
    if backend_role == "super_admin":
        return "/super-admin/dashboard"
    return "/staff/overview"


async def verify_all_accounts(api_base: str) -> list[dict[str, Any]]:
    app_env = (os.getenv("APP_ENV") or "local").strip().lower()
    if app_env in {"production", "prod", "staging"}:
        raise RuntimeError(f"Refusing demo verification in APP_ENV={app_env!r}.")

    supabase_url = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    pub_key = (os.getenv("SUPABASE_PUBLISHABLE_KEY") or "").strip()
    service_key = (
        os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
    ).strip()
    if not supabase_url or not pub_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY must be set.")

    results: list[dict[str, Any]] = []
    async with httpx.AsyncClient() as client:
        for spec in _SEEDER.DEMO_ACCOUNTS:
            row: dict[str, Any] = {
                "number": spec.number,
                "role_label": spec.role_label,
                "email": spec.email,
                "expected_role": spec.backend_role,
                "auth_user": "UNKNOWN",
                "password_login": "FAIL",
                "profile": "UNCHECKED",
                "role": "UNCHECKED",
                "backend_api": "UNCHECKED",
                "portal": _expected_portal_path(spec.backend_role),
                "final_status": "FAILED",
                "root_cause": "",
            }

            # 1. Optional Admin API existence check if service-role key is present
            if service_key:
                try:
                    existing = await _SEEDER._find_supabase_user_by_email(
                        client,
                        supabase_url,
                        {"Authorization": f"Bearer {service_key}", "apikey": service_key},
                        spec.email,
                    )
                    row["auth_user"] = "EXISTS" if existing else "NOT_FOUND"
                except httpx.HTTPError:
                    row["auth_user"] = "ADMIN_CHECK_ERROR"

            # 2. Real password sign-in via Supabase public/publishable client endpoint
            try:
                login_resp = await client.post(
                    f"{supabase_url}/auth/v1/token?grant_type=password",
                    headers={"apikey": pub_key, "Content-Type": "application/json"},
                    json={"email": spec.email, "password": spec.password},
                    timeout=15.0,
                )
            except httpx.HTTPError as exc:
                row["final_status"] = "SESSION_FAILED"
                row["root_cause"] = f"Network error contacting Supabase Auth: {type(exc).__name__}"
                results.append(row)
                await asyncio.sleep(0.2)
                continue

            if login_resp.status_code != 200:
                body_msg = ""
                try:
                    body_msg = str(login_resp.json().get("msg") or login_resp.json().get("error_description") or "")
                except ValueError:
                    body_msg = f"HTTP {login_resp.status_code}"
                if "email not confirmed" in body_msg.lower():
                    row["password_login"] = "EMAIL_UNCONFIRMED"
                    row["final_status"] = "EMAIL_UNCONFIRMED"
                elif "banned" in body_msg.lower() or "disabled" in body_msg.lower():
                    row["password_login"] = "ACCOUNT_DISABLED"
                    row["final_status"] = "ACCOUNT_DISABLED"
                else:
                    if not service_key:
                        row["auth_user"] = "NOT_FOUND_OR_PWD_MISMATCH"
                        row["final_status"] = "REQUIRES_MANUAL_ACTION"
                        row["root_cause"] = (
                            f"Supabase login HTTP {login_resp.status_code} ({body_msg}); "
                            "SUPABASE_SERVICE_ROLE_KEY not set in backend/.env for automated provisioning."
                        )
                    else:
                        row["final_status"] = "PASSWORD_FAILED" if row["auth_user"] == "EXISTS" else "NOT_FOUND"
                        row["root_cause"] = f"Supabase login HTTP {login_resp.status_code}: {body_msg}"
                results.append(row)
                await asyncio.sleep(0.2)
                continue

            row["auth_user"] = "EXISTS"
            row["password_login"] = "OK"
            access_token = str(login_resp.json().get("access_token") or "")

            # 3. Verify FastAPI session-sync + profile + role + permitted/prohibited endpoints
            try:
                sync_resp = await client.post(
                    f"{api_base.rstrip('/')}/auth/session-sync",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={"provider": "email"},
                    timeout=15.0,
                )
            except httpx.HTTPError as exc:
                row["backend_api"] = "UNREACHABLE"
                row["final_status"] = "BACKEND_AUTH_FAILED"
                row["root_cause"] = f"FastAPI unreachable: {type(exc).__name__}"
                results.append(row)
                await asyncio.sleep(0.2)
                continue

            if sync_resp.status_code != 200:
                row["backend_api"] = f"HTTP {sync_resp.status_code}"
                row["final_status"] = "BACKEND_AUTH_FAILED"
                row["root_cause"] = f"session-sync failed with HTTP {sync_resp.status_code}"
                results.append(row)
                await asyncio.sleep(0.2)
                continue

            sync_data = sync_resp.json()
            row["profile"] = "OK" if sync_data.get("user_id") else "PROFILE_MISSING"
            actual_role = str(sync_data.get("role") or "")
            row["role"] = actual_role

            if actual_role != spec.backend_role:
                row["final_status"] = "ROLE_MISMATCH"
                row["root_cause"] = f"Expected role {spec.backend_role}, got {actual_role}"
                results.append(row)
                await asyncio.sleep(0.2)
                continue

            perm_path, deny_path = _role_endpoint_checks(actual_role)
            perm_resp = await client.get(
                f"{api_base.rstrip('/')}{perm_path}",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=15.0,
            )
            deny_resp = await client.get(
                f"{api_base.rstrip('/')}{deny_path}",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=15.0,
            )
            row["backend_api"] = f"{perm_path}:{perm_resp.status_code}, {deny_path}:{deny_resp.status_code}"

            if perm_resp.status_code == 200 and deny_resp.status_code in {403, 404}:
                row["final_status"] = "VERIFIED"
            else:
                row["final_status"] = "BACKEND_AUTH_FAILED"
                row["root_cause"] = (
                    f"Permission check failed ({perm_path}={perm_resp.status_code}, {deny_path}={deny_resp.status_code})"
                )

            results.append(row)
            await asyncio.sleep(0.2)

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify all 14 AutoInsure AI demo accounts.")
    parser.add_argument(
        "--api-base",
        default="http://127.0.0.1:8001/api/v1",
        help="FastAPI base URL (default http://127.0.0.1:8001/api/v1)",
    )
    args = parser.parse_args()
    rows = asyncio.run(verify_all_accounts(args.api_base))
    verified_cnt = sum(1 for r in rows if r["final_status"] == "VERIFIED")
    for r in rows:
        print(
            f"[{r['number']:02d}] {r['email']} | auth={r['auth_user']} | login={r['password_login']} "
            f"| role={r['role']} | api={r['backend_api']} | status={r['final_status']}"
        )
    print(f"SUMMARY: verified={verified_cnt}/14 non_verified={len(rows) - verified_cnt}/14")
    sys.exit(0 if verified_cnt == len(rows) else 1)


if __name__ == "__main__":
    main()

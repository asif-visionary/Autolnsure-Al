"""Service layer for Super Admin Platform Management, Health, Security, Maintenance & Audit."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.admin.exceptions_models import OperationalException
from app.modules.admin.super_admin_models import (
    MaintenanceWindow,
    PlatformAlert,
    SecurityIncident,
)
from app.modules.admin.super_admin_schemas import (
    AdminDirectoryItem,
    AdminStatusUpdateRequest,
    BackgroundJobHealthItem,
    BackupOversightResponse,
    GlobalAuditItem,
    IntegrationStatusItem,
    MaintenanceWindowCreateRequest,
    MaintenanceWindowItem,
    MaintenanceWindowUpdateRequest,
    PlatformAlertItem,
    PlatformAlertUpdateRequest,
    PlatformOverviewResponse,
    SecurityIncidentCreateRequest,
    SecurityIncidentItem,
    SecurityIncidentUpdateRequest,
    SecurityOverviewResponse,
)
from app.modules.documents.models import DocumentProcessingJob
from app.modules.identity.models import UserRole
from app.modules.motor.ml.models import MotorMLProcessingJob
from app.modules.payments.finance_models import FinanceAuditEvent, FinancePaymentAttempt
from app.modules.staff.models import StaffAuditLog, StaffProfile
from app.modules.staff.rbac import StaffPrincipal


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _incident_to_item(inc: SecurityIncident) -> SecurityIncidentItem:
    return SecurityIncidentItem(
        id=inc.id,
        incident_reference=inc.incident_reference,
        category=inc.category,
        severity=inc.severity,
        status=inc.status,
        affected_service=inc.affected_service,
        title=inc.title,
        description=inc.description,
        assigned_investigator_id=inc.assigned_investigator_id,
        resolution_summary=inc.resolution_summary,
        detected_at=_ensure_utc(inc.detected_at) or _utc_now(),
        resolved_at=_ensure_utc(inc.resolved_at),
    )


def _maint_to_item(mw: MaintenanceWindow) -> MaintenanceWindowItem:
    return MaintenanceWindowItem(
        id=mw.id,
        window_reference=mw.window_reference,
        title=mw.title,
        description=mw.description,
        affected_services=list(mw.affected_services_json or []),
        status=mw.status,
        maintenance_mode_enabled=mw.maintenance_mode_enabled,
        scheduled_start=_ensure_utc(mw.scheduled_start) or _utc_now(),
        scheduled_end=_ensure_utc(mw.scheduled_end) or _utc_now(),
        created_by_id=mw.created_by_id,
        created_at=_ensure_utc(mw.created_at) or _utc_now(),
    )


def _alert_to_item(al: PlatformAlert) -> PlatformAlertItem:
    return PlatformAlertItem(
        id=al.id,
        alert_reference=al.alert_reference,
        category=al.category,
        severity=al.severity,
        service_name=al.service_name,
        message=al.message,
        status=al.status,
        assigned_to_id=al.assigned_to_id,
        resolution_notes=al.resolution_notes,
        detected_at=_ensure_utc(al.detected_at) or _utc_now(),
        resolved_at=_ensure_utc(al.resolved_at),
    )


class SuperAdminGovernanceService:
    """Central Super Admin governance service (never exposes plaintext secrets)."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _audit(
        self,
        actor: StaffPrincipal,
        action: str,
        resource_type: str,
        resource_id: UUID | str | None,
        details: dict[str, Any],
    ) -> None:
        self.db.add(
            StaffAuditLog(
                actor_id=actor.user_id,
                actor_role=actor.role,
                action=action,
                resource_type=resource_type,
                resource_id=str(resource_id) if resource_id is not None else None,
                details_json=details,
            )
        )

    # ------------------------------------------------------------------
    # Platform Health, Integrations & Background Jobs
    # ------------------------------------------------------------------

    async def _check_database_health(self) -> tuple[str, float | None]:
        started = time.perf_counter()
        try:
            await self.db.execute(text("SELECT 1"))
            latency = round((time.perf_counter() - started) * 1000.0, 2)
            return "CONNECTED", latency
        except Exception:
            return "UNAVAILABLE", None

    async def get_integrations_health(self) -> list[IntegrationStatusItem]:
        now = _utc_now()
        settings = get_settings()
        db_status, db_latency = await self._check_database_health()

        auth_configured = bool(settings.supabase_url)
        storage_configured = bool(settings.supabase_url and settings.supabase_service_role_key)
        razorpay_configured = settings.payment_gateway_mode != "unavailable" and bool(
            settings.razorpay_test_key_id or settings.razorpay_live_key_id
        )
        ai_configured = bool(getattr(settings, "ollama_base_url", ""))
        ocr_configured = bool(getattr(settings, "paddleocr_enabled", True))

        return [
            IntegrationStatusItem(
                integration_key="postgresql",
                name="PostgreSQL / Application DB",
                category="database",
                configured=True,
                enabled=True,
                status=db_status,
                checked_at=now,
                safe_note=f"Ping latency {db_latency}ms" if db_latency is not None else "Connection check failed",
            ),
            IntegrationStatusItem(
                integration_key="supabase_auth",
                name="Supabase Auth",
                category="authentication",
                configured=auth_configured,
                enabled=auth_configured,
                status="CONFIGURED" if auth_configured else "NOT_CONFIGURED",
                checked_at=now,
                safe_note="JWT & JWKS verification active" if auth_configured else "Supabase URL/Anon key missing",
            ),
            IntegrationStatusItem(
                integration_key="supabase_storage",
                name="Supabase Storage",
                category="storage",
                configured=storage_configured,
                enabled=storage_configured,
                status="CONFIGURED" if storage_configured else "NOT_CONFIGURED",
                checked_at=now,
                safe_note="Private quarantine/verified buckets configured" if storage_configured else "Service-role storage credentials not configured",
            ),
            IntegrationStatusItem(
                integration_key="razorpay",
                name="Razorpay Checkout",
                category="payments",
                configured=razorpay_configured,
                enabled=settings.payment_gateway_mode != "unavailable",
                status="CONFIGURED" if razorpay_configured else "NOT_CONFIGURED",
                checked_at=now,
                safe_note=f"Mode: {settings.payment_gateway_mode} (incoming collection only)",
            ),
            IntegrationStatusItem(
                integration_key="ollama",
                name="Ollama AI Runtime",
                category="ai",
                configured=ai_configured,
                enabled=ai_configured,
                status="CONFIGURED" if ai_configured else "NOT_CONFIGURED",
                checked_at=now,
                safe_note="Optional advisory AI runtime" if ai_configured else "Local Ollama URL not configured",
            ),
            IntegrationStatusItem(
                integration_key="paddleocr",
                name="PaddleOCR Pipeline",
                category="ocr",
                configured=ocr_configured,
                enabled=ocr_configured,
                status="CONFIGURED" if ocr_configured else "NOT_CONFIGURED",
                checked_at=now,
                safe_note="Document OCR extraction pipeline",
            ),
        ]

    async def get_background_jobs_health(self) -> list[BackgroundJobHealthItem]:
        ocr_jobs = (await self.db.execute(select(DocumentProcessingJob))).scalars().all()
        ml_jobs = (await self.db.execute(select(MotorMLProcessingJob))).scalars().all()
        pay_attempts = (await self.db.execute(select(FinancePaymentAttempt))).scalars().all()
        exceptions = (await self.db.execute(select(OperationalException))).scalars().all()

        return [
            BackgroundJobHealthItem(
                job_group="OCR Processing Jobs",
                pending_or_active=sum(1 for j in ocr_jobs if j.processing_status in {"queued", "processing", "uploaded"}),
                completed=sum(1 for j in ocr_jobs if j.processing_status in {"completed", "extraction_completed", "validation_completed"}),
                failed=sum(1 for j in ocr_jobs if j.processing_status == "failed"),
            ),
            BackgroundJobHealthItem(
                job_group="Motor AI/ML Jobs",
                pending_or_active=sum(1 for j in ml_jobs if j.job_status in {"PENDING", "PROCESSING"}),
                completed=sum(1 for j in ml_jobs if j.job_status in {"COMPLETED", "PARTIALLY_COMPLETED"}),
                failed=sum(1 for j in ml_jobs if j.job_status in {"FAILED", "MODEL_UNAVAILABLE"}),
            ),
            BackgroundJobHealthItem(
                job_group="Finance Payout Attempts",
                pending_or_active=sum(1 for a in pay_attempts if a.attempt_status in {"INITIATED", "PROCESSING", "REQUIRES_REVIEW"}),
                completed=sum(1 for a in pay_attempts if a.attempt_status == "SUCCESS"),
                failed=sum(1 for a in pay_attempts if a.attempt_status in {"FAILED", "RETURNED", "REVERSED"}),
            ),
            BackgroundJobHealthItem(
                job_group="Operational Exceptions",
                pending_or_active=sum(1 for e in exceptions if e.exception_status not in {"RESOLVED", "CLOSED"}),
                completed=sum(1 for e in exceptions if e.exception_status in {"RESOLVED", "CLOSED"}),
                failed=0,
            ),
        ]

    async def get_platform_overview(self) -> PlatformOverviewResponse:
        now = _utc_now()
        db_status, db_latency = await self._check_database_health()
        integrations = await self.get_integrations_health()
        jobs = await self.get_background_jobs_health()

        roles = {r.user_id: r.role for r in (await self.db.execute(select(UserRole))).scalars().all()}
        staff = (await self.db.execute(select(StaffProfile))).scalars().all()
        active_admins = sum(
            1 for s in staff if s.account_status == "active" and roles.get(s.id) == "admin"
        )
        active_super_admins = sum(
            1 for s in staff if s.account_status == "active" and roles.get(s.id) == "super_admin"
        )

        open_incidents = (
            await self.db.execute(
                select(SecurityIncident).where(SecurityIncident.status.notin_(["RESOLVED", "CLOSED"]))
            )
        ).scalars().all()
        open_alerts = (
            await self.db.execute(
                select(PlatformAlert).where(PlatformAlert.status.notin_(["RESOLVED", "CLOSED"]))
            )
        ).scalars().all()
        active_maint = (
            await self.db.execute(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.status == "ACTIVE",
                    MaintenanceWindow.maintenance_mode_enabled.is_(True),
                )
            )
        ).scalars().all()

        by_key = {i.integration_key: i.status for i in integrations}
        if db_status == "UNAVAILABLE":
            platform_status = "UNAVAILABLE"
        elif active_maint:
            platform_status = "MAINTENANCE"
        elif open_incidents or any(st == "UNAVAILABLE" for st in by_key.values()):
            platform_status = "DEGRADED"
        else:
            platform_status = "HEALTHY"

        return PlatformOverviewResponse(
            generated_at=now,
            platform_status=platform_status,
            database_status=db_status,
            database_latency_ms=db_latency,
            storage_status=by_key.get("supabase_storage", "UNKNOWN"),
            auth_status=by_key.get("supabase_auth", "UNKNOWN"),
            payment_status=by_key.get("razorpay", "UNKNOWN"),
            ai_runtime_status=by_key.get("ollama", "UNKNOWN"),
            ocr_status=by_key.get("paddleocr", "UNKNOWN"),
            active_admins_count=active_admins,
            active_super_admins_count=active_super_admins,
            open_security_incidents_count=len(open_incidents),
            open_alerts_count=len(open_alerts),
            active_maintenance_count=len(active_maint),
            integrations=integrations,
            background_jobs=jobs,
        )

    # ------------------------------------------------------------------
    # Administrator Account Directory & Lockout Safeguard
    # ------------------------------------------------------------------

    async def list_administrators(self) -> list[AdminDirectoryItem]:
        roles = {r.user_id: r.role for r in (await self.db.execute(select(UserRole))).scalars().all()}
        staff = (await self.db.execute(select(StaffProfile).order_by(StaffProfile.created_at.desc()))).scalars().all()
        return [
            AdminDirectoryItem(
                user_id=s.id,
                employee_code=s.employee_code,
                full_name=s.full_name,
                work_email=s.work_email,
                role=roles.get(s.id, "staff"),
                account_status=s.account_status,
                employment_status=s.employment_status,
                mfa_required=s.mfa_required,
                created_at=_ensure_utc(s.created_at) or _utc_now(),
            )
            for s in staff
            if roles.get(s.id) in {"admin", "super_admin"}
        ]

    async def update_administrator_status(
        self,
        actor: StaffPrincipal,
        admin_id: UUID,
        payload: AdminStatusUpdateRequest,
    ) -> AdminDirectoryItem:
        target = (
            await self.db.execute(select(StaffProfile).where(StaffProfile.id == admin_id))
        ).scalar_one_or_none()
        if target is None:
            raise HTTPException(status_code=404, detail="Administrator profile not found.")
        role_row = (
            await self.db.execute(select(UserRole).where(UserRole.user_id == admin_id))
        ).scalar_one_or_none()
        target_role = role_row.role if role_row else "staff"
        if target_role not in {"admin", "super_admin"}:
            raise HTTPException(status_code=400, detail="Target account is not an administrator.")

        if target_role == "super_admin" and payload.account_status in {"suspended", "deactivated"}:
            if admin_id == actor.user_id:
                raise HTTPException(
                    status_code=400,
                    detail="Super Admin cannot suspend or deactivate their own active account.",
                )
            active_super_admins = (
                await self.db.execute(
                    select(StaffProfile)
                    .join(UserRole, UserRole.user_id == StaffProfile.id)
                    .where(
                        UserRole.role == "super_admin",
                        StaffProfile.account_status == "active",
                    )
                )
            ).scalars().all()
            if len(active_super_admins) <= 1:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot disable the last active Super Administrator.",
                )

        prev_status = target.account_status
        target.account_status = payload.account_status
        await self._audit(
            actor,
            "super_admin.administrator_status_updated",
            "administrator",
            target.id,
            {
                "previous_status": prev_status,
                "new_status": payload.account_status,
                "reason": payload.reason,
            },
        )
        await self.db.commit()
        await self.db.refresh(target)
        return AdminDirectoryItem(
            user_id=target.id,
            employee_code=target.employee_code,
            full_name=target.full_name,
            work_email=target.work_email,
            role=target_role,
            account_status=target.account_status,
            employment_status=target.employment_status,
            mfa_required=target.mfa_required,
            created_at=_ensure_utc(target.created_at) or _utc_now(),
        )

    # ------------------------------------------------------------------
    # Security Overview & Incident Management
    # ------------------------------------------------------------------

    async def get_security_overview(self) -> SecurityOverviewResponse:
        now = _utc_now()
        settings = get_settings()
        incidents = (
            await self.db.execute(
                select(SecurityIncident).order_by(SecurityIncident.detected_at.desc())
            )
        ).scalars().all()
        open_inc = [i for i in incidents if i.status not in {"RESOLVED", "CLOSED"}]
        high_crit = [i for i in open_inc if i.severity in {"HIGH", "CRITICAL"}]
        return SecurityOverviewResponse(
            generated_at=now,
            mfa_enforced_for_admins=True,
            auth_provider="Supabase Auth (Managed Externally)" if settings.supabase_url else "Local Test JWT",
            open_incidents_count=len(open_inc),
            critical_or_high_count=len(high_crit),
            recent_failed_audits_note="Password & recovery policies are managed via Supabase Auth; session revocation updates account_status and audit logs.",
            incidents=[_incident_to_item(i) for i in incidents],
        )

    async def create_security_incident(
        self, actor: StaffPrincipal, payload: SecurityIncidentCreateRequest
    ) -> SecurityIncidentItem:
        inc = SecurityIncident(
            incident_reference=f"SEC-{uuid4().hex[:8].upper()}",
            category=payload.category,
            severity=payload.severity,
            status="DETECTED",
            affected_service=payload.affected_service,
            title=payload.title,
            description=payload.description,
            detected_at=_utc_now(),
        )
        self.db.add(inc)
        await self.db.flush()
        await self._audit(
            actor,
            "super_admin.security_incident.created",
            "security_incident",
            inc.id,
            {"incident_reference": inc.incident_reference, "severity": inc.severity},
        )
        await self.db.commit()
        await self.db.refresh(inc)
        return _incident_to_item(inc)

    async def update_security_incident(
        self,
        actor: StaffPrincipal,
        incident_id: UUID,
        payload: SecurityIncidentUpdateRequest,
    ) -> SecurityIncidentItem:
        inc = (
            await self.db.execute(
                select(SecurityIncident).where(SecurityIncident.id == incident_id)
            )
        ).scalar_one_or_none()
        if inc is None:
            raise HTTPException(status_code=404, detail="Security incident not found.")

        prev_status = inc.status
        if payload.assigned_investigator_id is not None:
            inc.assigned_investigator_id = payload.assigned_investigator_id
        if payload.resolution_summary is not None:
            inc.resolution_summary = payload.resolution_summary
        if payload.status is not None:
            if payload.status in {"RESOLVED", "CLOSED"} and not (
                payload.resolution_summary or inc.resolution_summary
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Resolution summary is required before resolving or closing a security incident.",
                )
            inc.status = payload.status
            if payload.status in {"RESOLVED", "CLOSED"}:
                inc.resolved_at = _utc_now()

        await self._audit(
            actor,
            "super_admin.security_incident.updated",
            "security_incident",
            inc.id,
            {"previous_status": prev_status, "new_status": inc.status},
        )
        await self.db.commit()
        await self.db.refresh(inc)
        return _incident_to_item(inc)

    # ------------------------------------------------------------------
    # Maintenance Windows & Platform Alerts
    # ------------------------------------------------------------------

    async def list_maintenance_windows(self) -> list[MaintenanceWindowItem]:
        rows = (
            await self.db.execute(
                select(MaintenanceWindow).order_by(MaintenanceWindow.scheduled_start.desc())
            )
        ).scalars().all()
        return [_maint_to_item(r) for r in rows]

    async def create_maintenance_window(
        self, actor: StaffPrincipal, payload: MaintenanceWindowCreateRequest
    ) -> MaintenanceWindowItem:
        if payload.scheduled_end <= payload.scheduled_start:
            raise HTTPException(
                status_code=400, detail="scheduled_end must be after scheduled_start."
            )
        mw = MaintenanceWindow(
            window_reference=f"MNT-{uuid4().hex[:8].upper()}",
            title=payload.title,
            description=payload.description,
            affected_services_json=list(payload.affected_services),
            status="ACTIVE" if payload.enable_maintenance_mode else "SCHEDULED",
            maintenance_mode_enabled=payload.enable_maintenance_mode,
            scheduled_start=payload.scheduled_start,
            scheduled_end=payload.scheduled_end,
            created_by_id=actor.user_id,
            updated_by_id=actor.user_id,
        )
        self.db.add(mw)
        await self.db.flush()
        await self._audit(
            actor,
            "super_admin.maintenance.created",
            "maintenance_window",
            mw.id,
            {"window_reference": mw.window_reference, "status": mw.status},
        )
        await self.db.commit()
        await self.db.refresh(mw)
        return _maint_to_item(mw)

    async def update_maintenance_window(
        self,
        actor: StaffPrincipal,
        window_id: UUID,
        payload: MaintenanceWindowUpdateRequest,
    ) -> MaintenanceWindowItem:
        mw = (
            await self.db.execute(
                select(MaintenanceWindow).where(MaintenanceWindow.id == window_id)
            )
        ).scalar_one_or_none()
        if mw is None:
            raise HTTPException(status_code=404, detail="Maintenance window not found.")
        prev = mw.status
        mw.status = payload.status
        if payload.maintenance_mode_enabled is not None:
            mw.maintenance_mode_enabled = payload.maintenance_mode_enabled
        elif payload.status in {"COMPLETED", "CANCELLED"}:
            mw.maintenance_mode_enabled = False
        mw.updated_by_id = actor.user_id

        await self._audit(
            actor,
            "super_admin.maintenance.updated",
            "maintenance_window",
            mw.id,
            {"previous_status": prev, "new_status": mw.status, "reason": payload.reason},
        )
        await self.db.commit()
        await self.db.refresh(mw)
        return _maint_to_item(mw)

    async def list_platform_alerts(self) -> list[PlatformAlertItem]:
        rows = (
            await self.db.execute(
                select(PlatformAlert).order_by(PlatformAlert.detected_at.desc())
            )
        ).scalars().all()
        return [_alert_to_item(r) for r in rows]

    async def update_platform_alert(
        self,
        actor: StaffPrincipal,
        alert_id: UUID,
        payload: PlatformAlertUpdateRequest,
    ) -> PlatformAlertItem:
        al = (
            await self.db.execute(select(PlatformAlert).where(PlatformAlert.id == alert_id))
        ).scalar_one_or_none()
        if al is None:
            raise HTTPException(status_code=404, detail="Platform alert not found.")
        al.status = payload.status
        if payload.resolution_notes is not None:
            al.resolution_notes = payload.resolution_notes
        if payload.status in {"RESOLVED", "CLOSED"}:
            al.resolved_at = _utc_now()
        await self._audit(
            actor,
            "super_admin.alert.updated",
            "platform_alert",
            al.id,
            {"new_status": al.status},
        )
        await self.db.commit()
        await self.db.refresh(al)
        return _alert_to_item(al)

    # ------------------------------------------------------------------
    # Backup Oversight & Global Audit History
    # ------------------------------------------------------------------

    async def get_backup_oversight(self) -> BackupOversightResponse:
        now = _utc_now()
        settings = get_settings()
        is_supabase = bool(settings.supabase_url)
        return BackupOversightResponse(
            checked_at=now,
            backup_provider="Supabase Managed PostgreSQL" if is_supabase else "Local / Unmanaged DB",
            management_mode="MANAGED_EXTERNALLY" if is_supabase else "NOT_CONFIGURED",
            automated_backups_verified=False,
            last_backup_status="EXTERNAL_DASHBOARD_ONLY" if is_supabase else "UNAVAILABLE",
            last_backup_at=None,
            note=(
                "PostgreSQL backups and Point-in-Time Recovery (PITR) are managed in the Supabase Project Dashboard; "
                "this platform does not fabricate backup timestamps or invoke unverified restore APIs."
            ),
        )

    async def list_global_audit_history(self, limit: int = 100) -> list[GlobalAuditItem]:
        staff_logs = (
            await self.db.execute(
                select(StaffAuditLog).order_by(StaffAuditLog.created_at.desc()).limit(limit)
            )
        ).scalars().all()
        fin_logs = (
            await self.db.execute(
                select(FinanceAuditEvent).order_by(FinanceAuditEvent.occurred_at.desc()).limit(limit)
            )
        ).scalars().all()

        combined: list[GlobalAuditItem] = []
        for sl in staff_logs:
            combined.append(
                GlobalAuditItem(
                    id=sl.id,
                    source="staff_admin",
                    actor_id=sl.actor_id,
                    actor_role=sl.actor_role,
                    action=sl.action,
                    resource_type=sl.resource_type,
                    resource_id=sl.resource_id,
                    details=dict(sl.details_json or {}),
                    created_at=_ensure_utc(sl.created_at) or _utc_now(),
                )
            )
        for fl in fin_logs:
            combined.append(
                GlobalAuditItem(
                    id=fl.id,
                    source="finance",
                    actor_id=fl.actor_user_id,
                    actor_role=fl.actor_role,
                    action=fl.action,
                    resource_type=fl.entity_type,
                    resource_id=str(fl.entity_id),
                    details=dict(fl.details_json or {}),
                    created_at=_ensure_utc(fl.occurred_at) or _utc_now(),
                )
            )
        combined.sort(key=lambda item: item.created_at, reverse=True)
        return combined[:limit]

    async def get_monitoring_metrics(self) -> dict[str, Any]:
        from app.core.telemetry import telemetry_registry

        settings = get_settings()
        return {
            "environment": settings.app_env,
            "metrics": telemetry_registry.snapshot(),
        }

    async def evaluate_and_create_alerts(self, actor: StaffPrincipal) -> dict[str, Any]:
        from app.core.telemetry import telemetry_registry

        candidates = telemetry_registry.evaluate_alert_candidates()
        created: list[PlatformAlertItem] = []
        deduplicated: list[PlatformAlertItem] = []

        for cand in candidates:
            existing = (
                await self.db.execute(
                    select(PlatformAlert).where(
                        PlatformAlert.idempotency_key == cand.idempotency_key
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                if existing.status in {"RESOLVED", "CLOSED"}:
                    existing.status = "OPEN"
                    existing.resolved_at = None
                existing.message = cand.message
                existing.severity = cand.severity
                deduplicated.append(_alert_to_item(existing))
            else:
                alert = PlatformAlert(
                    alert_reference=f"ALT-{uuid4().hex[:8].upper()}",
                    idempotency_key=cand.idempotency_key,
                    category=cand.category,
                    severity=cand.severity,
                    service_name=cand.service_name,
                    message=cand.message,
                    status="OPEN",
                )
                self.db.add(alert)
                await self.db.flush()
                created.append(_alert_to_item(alert))

        if created or deduplicated:
            await self._audit(
                actor,
                "monitoring.alerts_evaluated",
                "platform_alert",
                None,
                {"created": len(created), "deduplicated": len(deduplicated)},
            )
            await self.db.commit()

        return {
            "evaluated_rules": len(candidates),
            "created_count": len(created),
            "deduplicated_count": len(deduplicated),
            "alerts": created + deduplicated,
        }

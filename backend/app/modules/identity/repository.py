"""Database repository for Identity, Roles, Consents, and Auth Audit Events."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import AuthAuditEvent, ConsentRecord, CustomerProfile, UserRole


class IdentityRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_profile(self, user_id: UUID) -> CustomerProfile | None:
        res = await self.db.execute(select(CustomerProfile).where(CustomerProfile.id == user_id))
        return res.scalar_one_or_none()

    async def get_profile_by_phone(self, phone_e164: str) -> CustomerProfile | None:
        res = await self.db.execute(
            select(CustomerProfile).where(CustomerProfile.phone_e164 == phone_e164)
        )
        return res.scalar_one_or_none()

    async def get_role(self, user_id: UUID) -> UserRole | None:
        res = await self.db.execute(select(UserRole).where(UserRole.user_id == user_id))
        return res.scalar_one_or_none()

    async def create_profile_and_default_role(
        self,
        user_id: UUID,
        display_name: str | None = None,
        preferred_language: str = "en",
        phone_e164: str | None = None,
        phone_verified_at: datetime | None = None,
    ) -> tuple[CustomerProfile, UserRole]:
        profile = CustomerProfile(
            id=user_id,
            display_name=display_name,
            preferred_language=preferred_language,
            phone_e164=phone_e164,
            phone_verified_at=phone_verified_at,
            account_status="active",
            onboarding_step=1,
        )
        role = UserRole(
            user_id=user_id,
            role="customer",  # Hardcoded server-side default; never client-supplied
            assigned_by=None,
        )
        self.db.add(profile)
        await self.db.flush()
        self.db.add(role)
        await self.db.flush()
        return profile, role

    async def add_consent(
        self,
        user_id: UUID,
        consent_type: str,
        consent_version: str,
        granted: bool,
        collection_context: str,
        ip_hash: str | None = None,
    ) -> ConsentRecord:
        now = datetime.now(UTC)
        record = ConsentRecord(
            user_id=user_id,
            consent_type=consent_type,
            consent_version=consent_version,
            granted=granted,
            granted_at=now,
            revoked_at=None if granted else now,
            collection_context=collection_context,
            ip_hash=ip_hash,
        )
        self.db.add(record)
        await self.db.flush()
        return record

    async def list_consents(self, user_id: UUID) -> list[ConsentRecord]:
        res = await self.db.execute(
            select(ConsentRecord)
            .where(ConsentRecord.user_id == user_id)
            .order_by(ConsentRecord.granted_at.desc())
        )
        return list(res.scalars().all())

    async def add_audit_event(
        self,
        user_id: UUID | None,
        event_type: str,
        outcome: str = "success",
        provider: str | None = None,
        ip_hash: str | None = None,
        user_agent: str | None = None,
        safe_metadata: dict[str, Any] | None = None,
    ) -> AuthAuditEvent:
        event = AuthAuditEvent(
            user_id=user_id,
            event_type=event_type,
            provider=provider,
            outcome=outcome,
            ip_hash=ip_hash,
            user_agent=(user_agent or "")[:512] or None,
            safe_metadata=safe_metadata,
        )
        self.db.add(event)
        await self.db.flush()
        return event

    async def list_customer_audit_events(
        self, user_id: UUID, limit: int = 25, offset: int = 0
    ) -> tuple[list[AuthAuditEvent], int]:
        base_filter = (
            (AuthAuditEvent.user_id == user_id)
            & (~AuthAuditEvent.event_type.startswith("internal."))
        )
        count_res = await self.db.execute(
            select(func.count()).select_from(AuthAuditEvent).where(base_filter)
        )
        total = int(count_res.scalar_one())
        res = await self.db.execute(
            select(AuthAuditEvent)
            .where(base_filter)
            .order_by(AuthAuditEvent.event_time.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(res.scalars().all()), total

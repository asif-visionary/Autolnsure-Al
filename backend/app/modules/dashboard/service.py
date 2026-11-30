"""Customer Dashboard aggregation, renewal classification, activity feed, and notification preview service."""

import base64
from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import CurrentPrincipal
from app.modules.customers.avatar_service import AvatarService
from app.modules.customers.service import CustomerService
from app.modules.dashboard.models import CustomerActivityEvent, Notification
from app.modules.dashboard.repository import (
    AggregatedCounts,
    DashboardRepository,
)
from app.modules.dashboard.schemas import (
    AccountOverviewSummary,
    ActivePolicySummaryItem,
    ActivityFeedPageResponse,
    CustomerActivityItem,
    DashboardStatistics,
    DashboardSummaryResponse,
    MarkNotificationReadResponse,
    NotificationPreviewItem,
    NotificationsPreviewSection,
    QuickActionItem,
    RenewalReminderItem,
    SectionState,
)
from app.modules.dashboard.status_mappings import (
    ACTIVE_POLICY_STATUSES,
    ACTIVITY_ROUTE_BY_RESOURCE,
    AUTHORIZED_POLICY_SOURCES,
    CUSTOMER_VISIBLE_ACTIVITY_TYPES,
    classify_policy_renewal,
    mask_policy_number,
)
from app.modules.identity.models import CustomerProfile
from app.modules.identity.repository import IdentityRepository

logger = get_logger(__name__)


def encode_activity_cursor(occurred_at: datetime, activity_id: UUID) -> str:
    iso = occurred_at.astimezone(UTC).isoformat() if occurred_at.tzinfo else occurred_at.isoformat()
    raw = f"{iso}|{activity_id}".encode()
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_activity_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        iso_part, id_part = decoded.split("|", 1)
        ts = datetime.fromisoformat(iso_part)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        uid = UUID(id_part)
        return ts, uid
    except Exception as exc:
        raise AppError(
            code="INVALID_CURSOR",
            message="Invalid pagination cursor.",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc


class DashboardService:
    def __init__(
        self, db: AsyncSession, settings: Settings | None = None, api_origin: str = ""
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.api_origin = api_origin
        self.identity_repo = IdentityRepository(db)
        self.repo = DashboardRepository(db)

    async def get_dashboard(self, principal: CurrentPrincipal) -> DashboardSummaryResponse:
        now = datetime.now(UTC)
        profile = await self.identity_repo.get_profile(principal.user_id)
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Customer profile not found.", status.HTTP_404_NOT_FOUND)

        avatar_url, avatar_expires = await AvatarService(
            self.db, settings=self.settings, api_origin=self.api_origin
        ).resolve_avatar_url(profile)
        completion = CustomerService.compute_profile_completion(profile, principal)

        account_overview = AccountOverviewSummary(
            user_id=principal.user_id,
            display_name=profile.display_name,
            first_name=profile.first_name,
            last_name=profile.last_name,
            email=principal.email,
            email_verification_status="verified" if principal.email_verified else "pending",
            phone_e164=profile.phone_e164 or principal.phone_e164,
            phone_verification_status="verified" if principal.phone_verified else "pending",
            account_created_at=profile.created_at,
            onboarding_completed=profile.onboarding_completed_at is not None,
            onboarding_step=profile.onboarding_step,
            has_avatar=bool(profile.avatar_path),
            avatar_url=avatar_url,
            avatar_url_expires_at=avatar_expires,
            profile_completion=completion,
        )

        section_states: dict[str, SectionState] = {}
        section_errors: dict[str, str] = {}

        # 1. Aggregated statistics (single query)
        statistics: DashboardStatistics | None = None
        raw_stats: AggregatedCounts | None = None
        try:
            raw_stats = await self.repo.get_aggregated_statistics(principal.user_id, now)
            statistics = DashboardStatistics(
                active_policy_count=raw_stats.active_policy_count,
                vehicle_count=raw_stats.vehicle_count,
                total_claim_count=raw_stats.total_claim_count,
                pending_claim_count=raw_stats.pending_claim_count,
                policy_link_request_count=raw_stats.policy_link_request_count,
                verified_policy_link_count=raw_stats.verified_policy_link_count,
            )
            section_states["statistics"] = "ok"
        except SQLAlchemyError as exc:
            logger.warning("dashboard_stats_unavailable", user_id=str(principal.user_id), err=type(exc).__name__)
            section_states["statistics"] = "unavailable"
            section_errors["statistics"] = "Unable to load policy, vehicle, and claim counts right now."

        # 2. Active policy summaries + renewal reminders
        active_policies: list[ActivePolicySummaryItem] | None = None
        renewal_reminders: list[RenewalReminderItem] | None = None
        try:
            policy_rows = await self.repo.list_customer_policies_with_vehicles(principal.user_id)
            active_policies = []
            renewal_reminders = []
            for row in policy_rows:
                p = row.policy
                veh_display = f"{row.vehicle_year} {row.vehicle_make} {row.vehicle_model}".strip()
                eff_from = (
                    p.effective_from.replace(tzinfo=UTC)
                    if p.effective_from.tzinfo is None
                    else p.effective_from
                )
                eff_to = (
                    p.effective_to.replace(tzinfo=UTC)
                    if p.effective_to is not None and p.effective_to.tzinfo is None
                    else p.effective_to
                )
                # Strict 1-to-1 match with SQL active_policy_count filter
                is_active_window = (
                    p.source_type in AUTHORIZED_POLICY_SOURCES
                    and p.status in ACTIVE_POLICY_STATUSES
                    and p.cancelled_at is None
                    and p.replaced_by_policy_id is None
                    and eff_from <= now
                    and eff_to is not None
                    and eff_to >= now
                )
                if is_active_window:
                    renewal_info = classify_policy_renewal(
                        status=p.status,
                        source_type=p.source_type,
                        effective_to=eff_to,
                        cancelled_at=p.cancelled_at,
                        replaced_by_policy_id=p.replaced_by_policy_id,
                        renewal_status=p.renewal_status,
                        now_utc=now,
                        window_days=self.settings.renewal_reminder_window_days,
                        urgent_days=self.settings.renewal_urgent_window_days,
                    )
                    active_policies.append(
                        ActivePolicySummaryItem(
                            policy_id=p.id,
                            masked_policy_number=mask_policy_number(p.policy_number),
                            provider_name=p.insurer_name,
                            policy_type=p.policy_type,
                            source_type=p.source_type,
                            vehicle_display=f"{veh_display} ({row.vehicle_reg})",
                            vehicle_registration_normalized=row.vehicle_reg,
                            start_date=eff_from,
                            expiry_date=eff_to,
                            customer_visible_status=p.status,
                            coverage_summary=p.coverage_summary_json,
                            renewal_eligibility=renewal_info.reminder_status,
                        )
                    )

                # Separate pass ensures expired/due-today/expiring/missing-expiry policies surface reminders
                rem = classify_policy_renewal(
                    status=p.status,
                    source_type=p.source_type,
                    effective_to=eff_to,
                    cancelled_at=p.cancelled_at,
                    replaced_by_policy_id=p.replaced_by_policy_id,
                    renewal_status=p.renewal_status,
                    now_utc=now,
                    window_days=self.settings.renewal_reminder_window_days,
                    urgent_days=self.settings.renewal_urgent_window_days,
                )
                if rem.include:
                    renewal_reminders.append(
                        RenewalReminderItem(
                            policy_id=p.id,
                            masked_policy_number=mask_policy_number(p.policy_number),
                            provider_name=p.insurer_name,
                            vehicle_display=f"{veh_display} ({row.vehicle_reg})",
                            expiry_date=p.effective_to,
                            days_remaining=rem.days_remaining,
                            reminder_category=rem.reminder_category,
                            reminder_status=rem.reminder_status,
                            action_available=rem.action_available,
                            action_route=None,
                            unavailable_reason=rem.unavailable_reason,
                        )
                    )

            section_states["active_policies"] = "ok" if active_policies else "empty"
            section_states["renewal_reminders"] = "ok" if renewal_reminders else "empty"
        except SQLAlchemyError as exc:
            logger.warning("dashboard_policies_unavailable", user_id=str(principal.user_id), err=type(exc).__name__)
            section_states["active_policies"] = "unavailable"
            section_errors["active_policies"] = "Unable to load policy summaries right now."
            section_states["renewal_reminders"] = "unavailable"
            section_errors["renewal_reminders"] = "Unable to evaluate renewal reminders right now."

        # 3. Recent customer-visible activities
        recent_activities: list[CustomerActivityItem] | None = None
        recent_activities_next_cursor: str | None = None
        recent_activities_has_more = False
        try:
            events, has_more_events = await self.repo.list_activities(principal.user_id, limit=8)
            recent_activities = [self._to_activity_item(e) for e in events]
            recent_activities_has_more = has_more_events
            if has_more_events and events:
                recent_activities_next_cursor = encode_activity_cursor(
                    events[-1].occurred_at, events[-1].id
                )
            section_states["recent_activities"] = "ok" if recent_activities else "empty"
        except SQLAlchemyError as exc:
            logger.warning("dashboard_activities_unavailable", user_id=str(principal.user_id), err=type(exc).__name__)
            section_states["recent_activities"] = "unavailable"
            section_errors["recent_activities"] = "Unable to load recent account activity right now."

        # 4. Notifications preview
        notifications_preview: NotificationsPreviewSection | None = None
        try:
            unread_count, notifs = await self.repo.get_notifications_preview(
                principal.user_id, now_utc=now, limit=5
            )
            notifications_preview = NotificationsPreviewSection(
                unread_count=unread_count,
                items=[self._to_notification_item(n) for n in notifs],
                generated_at=now,
            )
            section_states["notifications_preview"] = "ok" if notifs else "empty"
        except SQLAlchemyError as exc:
            logger.warning("dashboard_notifications_unavailable", user_id=str(principal.user_id), err=type(exc).__name__)
            section_states["notifications_preview"] = "unavailable"
            section_errors["notifications_preview"] = "Unable to load notifications right now."

        quick_actions = self._build_quick_actions(principal=principal, profile=profile, stats=raw_stats)

        return DashboardSummaryResponse(
            account_overview=account_overview,
            statistics=statistics,
            active_policies=active_policies,
            renewal_reminders=renewal_reminders,
            recent_activities=recent_activities,
            recent_activities_next_cursor=recent_activities_next_cursor,
            recent_activities_has_more=recent_activities_has_more,
            notifications_preview=notifications_preview,
            quick_actions=quick_actions,
            section_states=section_states,
            section_errors=section_errors,
            generated_at=now,
        )

    async def list_activities(
        self,
        principal: CurrentPrincipal,
        *,
        cursor: str | None = None,
        limit: int = 10,
        event_type: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> ActivityFeedPageResponse:
        if date_from and date_to and date_from > date_to:
            raise AppError(
                code="INVALID_DATE_RANGE",
                message="Start date must be on or before end date.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if event_type and event_type not in CUSTOMER_VISIBLE_ACTIVITY_TYPES:
            raise AppError(
                code="INVALID_EVENT_TYPE",
                message="Requested activity filter is not a valid customer activity type.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        cursor_ts: datetime | None = None
        cursor_id: UUID | None = None
        if cursor:
            cursor_ts, cursor_id = decode_activity_cursor(cursor)

        events, has_more = await self.repo.list_activities(
            principal.user_id,
            limit=limit,
            cursor_occurred_at=cursor_ts,
            cursor_id=cursor_id,
            event_type=event_type,
            date_from=date_from,
            date_to=date_to,
        )
        next_cursor = (
            encode_activity_cursor(events[-1].occurred_at, events[-1].id)
            if has_more and events
            else None
        )
        return ActivityFeedPageResponse(
            items=[self._to_activity_item(e) for e in events],
            next_cursor=next_cursor,
            has_more=has_more,
            total_returned=len(events),
            generated_at=datetime.now(UTC),
        )

    async def get_notifications_preview(
        self, principal: CurrentPrincipal, *, limit: int = 5
    ) -> NotificationsPreviewSection:
        now = datetime.now(UTC)
        unread_count, notifs = await self.repo.get_notifications_preview(
            principal.user_id, now_utc=now, limit=limit
        )
        return NotificationsPreviewSection(
            unread_count=unread_count,
            items=[self._to_notification_item(n) for n in notifs],
            generated_at=now,
        )

    async def mark_notification_read(
        self, principal: CurrentPrincipal, notification_id: UUID
    ) -> MarkNotificationReadResponse:
        now = datetime.now(UTC)
        notif, unread_count = await self.repo.mark_notification_read(
            principal.user_id, notification_id, now_utc=now
        )
        if notif is None:
            raise AppError(
                code="NOTIFICATION_NOT_FOUND",
                message="Notification not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return MarkNotificationReadResponse(
            notification=self._to_notification_item(notif),
            unread_count=unread_count,
        )

    @staticmethod
    def _to_activity_item(event: CustomerActivityEvent) -> CustomerActivityItem:
        route = ACTIVITY_ROUTE_BY_RESOURCE.get(event.related_resource_type or "", "/dashboard")
        return CustomerActivityItem(
            activity_id=event.id,
            event_type=event.event_type,
            description=event.description,
            created_at=event.occurred_at,
            related_resource_type=event.related_resource_type,
            related_resource_id=event.related_resource_id,
            target_route=route,
        )

    @staticmethod
    def _to_notification_item(notif: Notification) -> NotificationPreviewItem:
        return NotificationPreviewItem(
            notification_id=notif.id,
            title=notif.title,
            description=notif.body,
            read_status="read" if notif.read_at is not None else "unread",
            read_at=notif.read_at,
            created_at=notif.created_at,
            action_url=notif.action_url,
            event_type=notif.event_type,
        )

    @staticmethod
    def _build_quick_actions(
        *,
        principal: CurrentPrincipal,
        profile: CustomerProfile,
        stats: AggregatedCounts | None,
    ) -> list[QuickActionItem]:
        return [
            QuickActionItem(
                action_id="manage_profile",
                label="Manage Profile & Avatar",
                description="Update your contact details, address, language, and profile picture.",
                route="/profile",
                available=True,
                disabled_reason=None,
                category="profile",
            ),
            QuickActionItem(
                action_id="view_policies",
                label="View My Policies",
                description="Inspect verified policies, coverages, exclusions, and download PDFs.",
                route="/policies",
                available=principal.email_verified,
                disabled_reason=None if principal.email_verified else "Verify your email address first.",
                category="policies",
            ),
            QuickActionItem(
                action_id="security_settings",
                label="Security & MFA Settings",
                description="Configure TOTP MFA, review login activity, and manage sessions.",
                route="/settings/security",
                available=True,
                disabled_reason=None,
                category="profile",
            ),
            QuickActionItem(
                action_id="view_vehicles",
                label="View My Vehicles",
                description="Manage registered vehicles, upload RC documents, and request verification.",
                route="/vehicles",
                available=True,
                disabled_reason=None,
                category="vehicles",
            ),
            QuickActionItem(
                action_id="submit_claim",
                label="Submit New Claim",
                description="Report an incident and upload damage evidence.",
                route="/claims/new",
                available=True,
                disabled_reason=None,
                category="claims",
            ),
            QuickActionItem(
                action_id="track_claims",
                label="Track My Claims",
                description="View active claim timeline updates and surveyor milestones.",
                route="/claims",
                available=True,
                disabled_reason=None,
                category="claims",
            ),
            QuickActionItem(
                action_id="pay_premium",
                label="Make Premium Payment",
                description="Renew policies securely using UPI Intent, Dynamic QR, or card.",
                route="/payments",
                available=False,
                disabled_reason="Razorpay payment checkout is scheduled in Phase 6.",
                category="payments",
            ),
            QuickActionItem(
                action_id="view_documents",
                label="View Documents",
                description="Upload & inspect scanned RC copies, policy PDFs, repair estimates, and OCR status.",
                route="/documents",
                available=True,
                disabled_reason=None,
                category="documents",
            ),
            QuickActionItem(
                action_id="open_insuremate",
                label="Open InsureMate AI Assistant",
                description="Ask grounded bilingual questions about your policies and claims.",
                route="/assistant",
                available=False,
                disabled_reason="InsureMate AI Assistant is scheduled in Phase 8.",
                category="ai",
            ),
            QuickActionItem(
                action_id="contact_support",
                label="Contact Support",
                description="Raise support tickets, request callbacks, or track grievances.",
                route="/support",
                available=False,
                disabled_reason="Support & Grievance desk is scheduled in Phase 9.",
                category="support",
            ),
        ]

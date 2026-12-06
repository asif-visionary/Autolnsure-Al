import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  Car,
  Clock,
  FileCheck2,
  FileText,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AccountOverviewCard } from "@/components/dashboard/AccountOverviewCard";
import { ActivePolicyCard } from "@/components/dashboard/ActivePolicyCard";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { NotificationPreview } from "@/components/dashboard/NotificationPreview";
import { ProfileCompletionCard } from "@/components/dashboard/ProfileCompletionCard";
import { QuickActionCard } from "@/components/dashboard/QuickActionCard";
import { RecentActivityFeed } from "@/components/dashboard/RecentActivityFeed";
import { RenewalReminderCard } from "@/components/dashboard/RenewalReminderCard";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  DashboardSkeletonLayout,
  EmptyState,
  SectionErrorState,
} from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import type {
  ActivityFeedPageResponse,
  CustomerActivityItem,
  DashboardSummaryResponse,
} from "@/types/dashboard";

export function DashboardPage() {
  const { authContext, session } = useAuth();
  const queryClient = useQueryClient();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const [extraActivities, setExtraActivities] = useState<CustomerActivityItem[]>([]);
  const [activityCursor, setActivityCursor] = useState<string | null>(null);
  const [hasMoreActivities, setHasMoreActivities] = useState<boolean>(true);
  const [loadingMoreActivities, setLoadingMoreActivities] = useState(false);

  const dashboardQuery = useQuery({
    queryKey: ["customer-dashboard", userScope],
    queryFn: async () => {
      const res = await apiRequest<DashboardSummaryResponse>("/customer/dashboard");
      setExtraActivities([]);
      setActivityCursor(res.recent_activities_next_cursor ?? null);
      setHasMoreActivities(Boolean(res.recent_activities_has_more));
      return res;
    },
    enabled: Boolean(session),
    staleTime: 15_000,
  });

  const markReadMutation = useMutation({
    mutationFn: (notificationId: string) =>
      apiRequest(`/customer/notifications/${notificationId}/read`, { method: "PATCH" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["customer-dashboard", userScope] });
    },
  });

  const loadMoreActivities = async () => {
    if (!activityCursor) return;

    setLoadingMoreActivities(true);
    try {
      const page = await apiRequest<ActivityFeedPageResponse>(
        `/customer/activities?limit=8&cursor=${encodeURIComponent(activityCursor)}`
      );
      setExtraActivities((prev) => {
        const seen = new Set(prev.map((i) => i.activity_id));
        return [...prev, ...page.items.filter((i) => !seen.has(i.activity_id))];
      });
      setActivityCursor(page.next_cursor);
      setHasMoreActivities(page.has_more);
    } finally {
      setLoadingMoreActivities(false);
    }
  };

  const data = dashboardQuery.data;
  const stats = data?.statistics;
  const statsUnavailable = data?.section_states?.statistics === "unavailable";
  const initialActs = data?.recent_activities ?? [];
  const seenActivityIds = new Set(initialActs.map((i) => i.activity_id));
  const allActivities = [
    ...initialActs,
    ...extraActivities.filter((i) => !seenActivityIds.has(i.activity_id)),
  ];
  const greetingName =
    data?.account_overview.display_name ||
    data?.account_overview.first_name ||
    authContext?.display_name ||
    "Customer";

  return (
    <AppShell
      title="Customer Dashboard"
      avatarUrl={data?.account_overview.avatar_url}
      notificationsPreview={data?.notifications_preview}
    >
      {dashboardQuery.isLoading ? (
        <DashboardSkeletonLayout />
      ) : dashboardQuery.isError || !data ? (
        <SectionErrorState
          title="Unable to load your dashboard"
          message={
            dashboardQuery.error instanceof ApiClientError
              ? dashboardQuery.error.message
              : "A network or server issue interrupted loading your dashboard. No figures have been approximated."
          }
          onRetry={() => void dashboardQuery.refetch()}
          retrying={dashboardQuery.isFetching}
        />
      ) : (
        <div className="space-y-6 transition-opacity duration-200">
          {/* Welcome Header */}
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="min-w-0 max-w-full">
              <h2 className="break-words text-2xl font-bold tracking-tight">
                Welcome back, {greetingName}
              </h2>
              <p className="text-xs text-muted-foreground">
                Synced at {new Date(data.generated_at).toLocaleTimeString()} &middot; Live database
                records
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => void dashboardQuery.refetch()}
                disabled={dashboardQuery.isFetching}
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${dashboardQuery.isFetching ? "animate-spin" : ""}`}
                  aria-hidden="true"
                />
                Refresh
              </Button>
              <Button asChild size="sm">
                <Link to="/profile">Manage Profile</Link>
              </Button>
            </div>
          </div>

          {/* 4 Statistics Cards */}
          {statsUnavailable && (
            <SectionErrorState
              title="Statistics temporarily unavailable"
              message={data.section_errors.statistics || "Database aggregation unavailable."}
              onRetry={() => void dashboardQuery.refetch()}
            />
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              title="Active Policies"
              value={stats?.active_policy_count}
              subtitle={`${stats?.verified_policy_link_count ?? 0} verified link(s)`}
              icon={ShieldCheck}
              unavailable={statsUnavailable}
            />
            <MetricCard
              title="Registered Vehicles"
              value={stats?.vehicle_count}
              subtitle="Unique active customer vehicles"
              icon={Car}
              unavailable={statsUnavailable}
            />
            <MetricCard
              title="Total Claims"
              value={stats?.total_claim_count}
              subtitle="All recorded claim history"
              icon={FileText}
              unavailable={statsUnavailable}
            />
            <MetricCard
              title="Pending Claims"
              value={stats?.pending_claim_count}
              subtitle="Open or under review"
              icon={Clock}
              tone="warning"
              unavailable={statsUnavailable}
            />
          </div>

          {/* Motor Insurance Claims Quick Workspace */}
          <Card className="border-primary/20">
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle className="text-base">Motor Insurance Claims</CardTitle>
                <CardDescription>
                  Manage vehicles, motor policies, claim submissions, and supporting documents.
                </CardDescription>
              </div>
              <Button asChild size="sm">
                <Link to="/claims/new">Report a New Claim</Link>
              </Button>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              <Button asChild size="sm" variant="outline">
                <Link to="/policies">My Motor Policies</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link to="/vehicles">My Vehicles</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link to="/claims/new">Submit a Claim</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link to="/claims">My Claims</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link to="/documents">Claim Documents</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link to="/claims?view=status">Claim Status</Link>
              </Button>
            </CardContent>
          </Card>

          {/* Account Overview & Profile Completeness */}
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <AccountOverviewCard overview={data.account_overview} />
            </div>
            <div>
              <ProfileCompletionCard completion={data.account_overview.profile_completion} />
            </div>
          </div>

          {/* Active Policy Summary & Renewal Reminders */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Active Policy Summary</CardTitle>
                <CardDescription>
                  Verified and pending policies linked to your vehicles.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {data.section_states.active_policies === "unavailable" ? (
                  <SectionErrorState
                    message={data.section_errors.active_policies || "Policies unavailable."}
                    onRetry={() => void dashboardQuery.refetch()}
                  />
                ) : !data.active_policies || data.active_policies.length === 0 ? (
                  <EmptyState
                    icon={FileCheck2}
                    title="No active policies yet"
                    description="Link an existing motor insurance policy or wait for Vehicle & Policy modules in Phase 3."
                    action={
                      <Button asChild size="sm" variant="outline">
                        <Link to="/policy-links">Link Existing Policy</Link>
                      </Button>
                    }
                  />
                ) : (
                  data.active_policies.map((p) => (
                    <ActivePolicyCard key={p.policy_id} policy={p} />
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Renewal Reminders</CardTitle>
                <CardDescription>
                  Policies approaching expiry or requiring renewal attention.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {data.section_states.renewal_reminders === "unavailable" ? (
                  <SectionErrorState
                    message={data.section_errors.renewal_reminders || "Reminders unavailable."}
                    onRetry={() => void dashboardQuery.refetch()}
                  />
                ) : !data.renewal_reminders || data.renewal_reminders.length === 0 ? (
                  <EmptyState
                    icon={Clock}
                    title="No upcoming renewals"
                    description="Policies expiring within 30 days or already expired will appear here automatically."
                  />
                ) : (
                  data.renewal_reminders.map((rem) => (
                    <RenewalReminderCard key={rem.policy_id} reminder={rem} />
                  ))
                )}
              </CardContent>
            </Card>
          </div>

          {/* Quick Actions */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Quick Actions</CardTitle>
              <CardDescription>
                Direct shortcuts to active features and transparently badged upcoming modules.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {data.quick_actions.map((action) => (
                <QuickActionCard key={action.action_id} action={action} />
              ))}
            </CardContent>
          </Card>

          {/* Recent Activity Feed & Notifications Preview */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle className="text-base">Recent Activity</CardTitle>
                <CardDescription>
                  Customer-visible account, profile, policy, and claim updates.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {data.section_states.recent_activities === "unavailable" ? (
                  <SectionErrorState
                    message={data.section_errors.recent_activities || "Activity feed unavailable."}
                    onRetry={() => void dashboardQuery.refetch()}
                  />
                ) : (
                  <RecentActivityFeed
                    items={allActivities}
                    hasMore={hasMoreActivities && allActivities.length > 0}
                    loadingMore={loadingMoreActivities}
                    onLoadMore={() => void loadMoreActivities()}
                  />
                )}
              </CardContent>
            </Card>

            <Card id="notifications">
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Bell className="h-4 w-4 text-primary" aria-hidden="true" />
                    Notifications Preview
                  </CardTitle>
                  {data.notifications_preview && (
                    <span className="text-xs font-medium text-muted-foreground">
                      {data.notifications_preview.unread_count} unread
                    </span>
                  )}
                </div>
                <CardDescription>
                  In-app alerts synced with your notification inbox.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <NotificationPreview
                  section={data.notifications_preview}
                  unavailableMessage={data.section_errors.notifications_preview}
                  markingId={
                    markReadMutation.isPending ? (markReadMutation.variables as string) : null
                  }
                  onMarkRead={(id) => markReadMutation.mutate(id)}
                  onRetry={() => void dashboardQuery.refetch()}
                />
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}

import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, ClipboardList, Plus, Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { EmptyState, LoadingSkeleton, SectionErrorState } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatShortDate } from "@/lib/formatters";
import type { ClaimListResponse } from "@/types/claims";

const CLAIM_STATUS_STYLE: Record<
  string,
  { label: string; variant: "success" | "warning" | "info" | "destructive" | "outline" }
> = {
  draft: { label: "Draft", variant: "outline" },
  submitted: { label: "Submitted", variant: "info" },
  registration_pending: { label: "Registration Pending", variant: "warning" },
  documents_required: { label: "Documents Required", variant: "warning" },
  under_review: { label: "Under Review", variant: "info" },
  surveyor_assigned: { label: "Surveyor Assigned", variant: "info" },
  inspection_in_progress: { label: "Inspection In Progress", variant: "info" },
  additional_info_requested: { label: "Information Required", variant: "warning" },
  approved: { label: "Decision Recorded (Approved)", variant: "success" },
  partially_approved: { label: "Partially Approved", variant: "success" },
  settlement_in_progress: { label: "Settlement In Progress", variant: "info" },
  partially_settled: { label: "Partially Settled", variant: "info" },
  settled: { label: "Settled", variant: "success" },
  rejected: { label: "Decision Recorded (Rejected)", variant: "destructive" },
  withdrawn: { label: "Withdrawn", variant: "outline" },
  closed: { label: "Closed", variant: "outline" },
};

export function ClaimsPage() {
  const { authContext, session } = useAuth();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const [includeDrafts, setIncludeDrafts] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sort, setSort] = useState("-updated_at");
  const [page, setPage] = useState(1);

  const claimsQuery = useQuery({
    queryKey: ["customer-claims", userScope, includeDrafts, search, statusFilter, sort, page],
    queryFn: () => {
      const params = new URLSearchParams();
      params.set("include_drafts", includeDrafts ? "true" : "false");
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      params.set("sort", sort);
      params.set("page", String(page));
      return apiRequest<ClaimListResponse>(`/customer/claims?${params.toString()}`);
    },
    enabled: Boolean(session),
  });

  return (
    <AppShell title="My Insurance Claims">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold tracking-tight">Claims &amp; Incident Tracking</h2>
            <p className="text-xs text-muted-foreground">
              Every claim separates your AutoInsure AI platform reference from confirmed insurer
              registration and verified decisions.
            </p>
          </div>
          <Button asChild size="sm">
            <Link to="/claims/new">
              <Plus className="h-4 w-4" aria-hidden="true" />
              Report New Claim
            </Link>
          </Button>
        </div>

        {/* Search & Filters */}
        <Card>
          <CardContent className="grid gap-3 p-4 sm:grid-cols-4">
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search claim ID, vehicle, location..."
                className="pl-8"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <select
              aria-label="Filter by claim status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">All Statuses</option>
              <option value="draft">Draft</option>
              <option value="registration_pending">Registration Pending</option>
              <option value="under_review">Under Review</option>
              <option value="additional_info_requested">Information Required</option>
              <option value="approved">Approved</option>
              <option value="settled">Settled</option>
              <option value="withdrawn">Withdrawn</option>
            </select>
            <select
              aria-label="Sort claims"
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="-updated_at">Recently Updated</option>
              <option value="-created_at">Newest Created</option>
              <option value="-accident_at">Latest Accident Date</option>
            </select>
            <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
              <input
                type="checkbox"
                checked={includeDrafts}
                onChange={(e) => {
                  setIncludeDrafts(e.target.checked);
                  setPage(1);
                }}
              />
              Include saved drafts
            </label>
          </CardContent>
        </Card>

        {claimsQuery.isLoading ? (
          <LoadingSkeleton className="h-48 w-full" />
        ) : claimsQuery.isError ? (
          <SectionErrorState
            message={
              claimsQuery.error instanceof ApiClientError
                ? claimsQuery.error.message
                : "Could not load your claims."
            }
            onRetry={() => void claimsQuery.refetch()}
          />
        ) : !claimsQuery.data || claimsQuery.data.items.length === 0 ? (
          <EmptyState
            icon={ClipboardList}
            title="No claims found"
            description="Submit a motor insurance claim if your vehicle has experienced an insured incident."
            action={
              <Button asChild size="sm">
                <Link to="/claims/new">
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Start Claim Wizard
                </Link>
              </Button>
            }
          />
        ) : (
          <div className="space-y-4">
            {claimsQuery.data.items.map((c) => {
              const badge = CLAIM_STATUS_STYLE[c.customer_status] ?? {
                label: c.customer_status.replaceAll("_", " "),
                variant: "outline" as const,
              };
              return (
                <Card key={c.id}>
                  <CardHeader className="pb-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <CardTitle className="font-mono text-base">{c.claim_number}</CardTitle>
                        <CardDescription>
                          {c.vehicle_display} &middot; {c.insurer_name} ({c.masked_policy_number})
                        </CardDescription>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {c.has_pending_info_request && (
                          <Badge variant="warning">
                            <AlertCircle className="mr-1 h-3 w-3" />
                            Action Needed
                          </Badge>
                        )}
                        <Badge variant={badge.variant}>{badge.label}</Badge>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="flex flex-wrap items-center justify-between gap-4 border-t pt-3 text-xs">
                    <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                      <div>
                        <p className="text-muted-foreground">Accident Date</p>
                        <p className="font-medium">{formatShortDate(c.accident_at)}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Incident Type</p>
                        <p className="font-medium capitalize">{c.accident_type.replaceAll("_", " ")}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Insurer Ref</p>
                        <p className="font-mono font-medium">
                          {c.insurer_claim_reference || "Pending Confirmation"}
                        </p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Last Updated</p>
                        <p className="font-medium">{formatShortDate(c.updated_at)}</p>
                      </div>
                    </div>
                    <Button asChild size="sm">
                      <Link
                        to={
                          c.customer_status === "draft"
                            ? `/claims/new?draft_id=${c.id}`
                            : `/claims/${c.id}`
                        }
                      >
                        {c.customer_status === "draft" ? "Resume Draft" : "View Claim"}
                      </Link>
                    </Button>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}

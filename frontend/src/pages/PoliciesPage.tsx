import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FileCheck2, Scale, Search, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { EmptyState, LoadingSkeleton, SectionErrorState } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR, formatShortDate } from "@/lib/formatters";
import type { PolicyListResponse } from "@/types/insurance";

const PROVENANCE_LABEL: Record<string, { label: string; variant: "success" | "warning" | "outline" }> = {
  verified_existing: { label: "Verified Existing", variant: "success" },
  partner_live: { label: "Partner Live", variant: "success" },
  demonstration_sandbox: { label: "Sandbox Fixture", variant: "warning" },
  unverified_manual: { label: "Unverified / Declared", variant: "outline" },
};

export function PoliciesPage() {
  const { authContext, session } = useAuth();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [policyType, setPolicyType] = useState("");
  const [sort, setSort] = useState("-created_at");
  const [page, setPage] = useState(1);

  const policiesQuery = useQuery({
    queryKey: ["customer-policies", userScope, search, statusFilter, policyType, sort, page],
    queryFn: () => {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      if (policyType) params.set("policy_type", policyType);
      params.set("sort", sort);
      params.set("page", String(page));
      return apiRequest<PolicyListResponse>(`/customer/policies?${params.toString()}`);
    },
    enabled: Boolean(session),
  });

  return (
    <AppShell title="My Insurance Policies">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold tracking-tight">Insurance Policy Portfolio</h2>
            <p className="text-xs text-muted-foreground">
              Every policy displays its verified lifecycle state, data provenance, and IDV/premium
              values from persisted records.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button asChild size="sm" variant="outline">
              <Link to="/policy-links">
                <FileCheck2 className="h-4 w-4" aria-hidden="true" />
                Link Existing Policy
              </Link>
            </Button>
            <Button asChild size="sm">
              <Link to="/policies/quotes">
                <Scale className="h-4 w-4" aria-hidden="true" />
                Quotes &amp; Comparison
              </Link>
            </Button>
          </div>
        </div>

        {/* Search & Filters */}
        <Card>
          <CardContent className="grid gap-3 p-4 sm:grid-cols-4">
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search insurer, policy #, vehicle..."
                className="pl-8"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <select
              aria-label="Filter by policy status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="expiring_soon">Expiring Soon</option>
              <option value="pending_verification">Pending Verification</option>
              <option value="expired">Expired</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <select
              aria-label="Filter by product type"
              value={policyType}
              onChange={(e) => {
                setPolicyType(e.target.value);
                setPage(1);
              }}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">All Policy Types</option>
              <option value="comprehensive">Comprehensive</option>
              <option value="third_party">Third Party</option>
              <option value="standalone_od">Standalone Own Damage</option>
            </select>
            <select
              aria-label="Sort policies"
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="-created_at">Newest First</option>
              <option value="effective_to">Soonest Expiry</option>
              <option value="-effective_to">Latest Expiry</option>
            </select>
          </CardContent>
        </Card>

        {policiesQuery.isLoading ? (
          <div className="space-y-3">
            {[1, 2].map((i) => (
              <LoadingSkeleton key={i} className="h-36 w-full" />
            ))}
          </div>
        ) : policiesQuery.isError ? (
          <SectionErrorState
            message={
              policiesQuery.error instanceof ApiClientError
                ? policiesQuery.error.message
                : "Could not load policies."
            }
            onRetry={() => void policiesQuery.refetch()}
          />
        ) : !policiesQuery.data || policiesQuery.data.items.length === 0 ? (
          <EmptyState
            icon={ShieldCheck}
            title="No policies match your current filters"
            description="Link an existing motor policy or compare quotations from authorized partners when configured."
            action={
              <Button asChild size="sm" variant="outline">
                <Link to="/policy-links">Link Existing Policy</Link>
              </Button>
            }
          />
        ) : (
          <div className="space-y-4">
            {policiesQuery.data.items.map((p) => {
              const prov = PROVENANCE_LABEL[p.source_type] ?? {
                label: p.source_type,
                variant: "outline" as const,
              };
              return (
                <Card key={p.id}>
                  <CardHeader className="pb-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">
                          {p.insurer_name}{" "}
                          <span className="font-mono text-xs text-muted-foreground">
                            ({p.masked_policy_number})
                          </span>
                        </CardTitle>
                        <CardDescription>{p.vehicle_display}</CardDescription>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant={p.status === "active" ? "success" : p.status === "expiring_soon" ? "warning" : "outline"}>
                          {p.status.replaceAll("_", " ")}
                        </Badge>
                        <Badge variant={prov.variant}>{prov.label}</Badge>
                        <Badge variant="outline">
                          Verify: {p.verification_status.replaceAll("_", " ")}
                        </Badge>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="flex flex-wrap items-center justify-between gap-4 border-t pt-3 text-xs">
                    <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                      <div>
                        <p className="text-muted-foreground">Type</p>
                        <p className="font-medium capitalize">{p.policy_type.replace("_", " ")}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">IDV</p>
                        <p className="font-mono font-semibold">{formatPaiseINR(p.idv_paise)}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Total Premium</p>
                        <p className="font-mono font-semibold">
                          {formatPaiseINR(p.total_premium_paise)}
                        </p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Expiry</p>
                        <p className="font-medium">{formatShortDate(p.effective_to)}</p>
                      </div>
                    </div>
                    <Button asChild size="sm">
                      <Link to={`/policies/${p.id}`}>View Details</Link>
                    </Button>
                  </CardContent>
                </Card>
              );
            })}

            {policiesQuery.data.total_pages > 1 && (
              <div className="flex items-center justify-center gap-3 text-xs">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <span>
                  Page {policiesQuery.data.page} of {policiesQuery.data.total_pages}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= policiesQuery.data.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}

import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, ArrowLeft, Info, Scale, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingSkeleton } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR, formatShortDate } from "@/lib/formatters";
import type { QuoteCompareResponse, QuoteListResponse, VehicleListResponse } from "@/types/insurance";

export function QuoteComparePage() {
  const { authContext, session } = useAuth();
  const queryClient = useQueryClient();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const [selectedVehicleId, setSelectedVehicleId] = useState("");
  const [productType, setProductType] = useState<"comprehensive" | "third_party" | "standalone_od">(
    "comprehensive"
  );
  const [selectedQuoteIds, setSelectedQuoteIds] = useState<string[]>([]);
  const [compareResult, setCompareResult] = useState<QuoteCompareResponse | null>(null);
  const [providerBanner, setProviderBanner] = useState<string | null>(null);
  const [purchaseNotice, setPurchaseNotice] = useState<string | null>(null);

  const vehiclesQuery = useQuery({
    queryKey: ["customer-vehicles", userScope, false],
    queryFn: () => apiRequest<VehicleListResponse>("/customer/vehicles?include_archived=false"),
    enabled: Boolean(session),
  });

  const quotesQuery = useQuery({
    queryKey: ["customer-quotes", userScope],
    queryFn: () => apiRequest<QuoteListResponse>("/customer/quotes"),
    enabled: Boolean(session),
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      apiRequest<QuoteListResponse>("/customer/quotes", {
        method: "POST",
        body: JSON.stringify({
          vehicle_id: selectedVehicleId,
          product_type: productType,
        }),
      }),
    onSuccess: async () => {
      setProviderBanner(null);
      await queryClient.invalidateQueries({ queryKey: ["customer-quotes", userScope] });
    },
    onError: (err) => {
      setProviderBanner(
        err instanceof ApiClientError
          ? err.message
          : "Authorized quotation partner integration is currently unavailable."
      );
    },
  });

  const compareMutation = useMutation({
    mutationFn: (ids: string[]) =>
      apiRequest<QuoteCompareResponse>("/customer/quotes/compare", {
        method: "POST",
        body: JSON.stringify({ quote_ids: ids }),
      }),
    onSuccess: (res) => {
      setProviderBanner(null);
      setCompareResult(res);
    },
    onError: (err) => {
      setProviderBanner(
        err instanceof ApiClientError ? err.message : "Could not compare selected quotations."
      );
    },
  });

  const proposalMutation = useMutation({
    mutationFn: (quoteId: string) =>
      apiRequest("/customer/proposals", {
        method: "POST",
        body: JSON.stringify({ quote_id: quoteId, terms_acknowledged: true }),
      }),
    onSuccess: () => {
      setPurchaseNotice("Proposal submitted cleanly awaiting payment & insurer issuance.");
    },
    onError: (err) => {
      setPurchaseNotice(
        err instanceof ApiClientError
          ? err.message
          : "Online purchase requires authorized payment & insurer issuance partners."
      );
    },
  });

  const toggleQuoteSelect = (id: string) => {
    setSelectedQuoteIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 4 ? [...prev, id] : prev
    );
  };

  return (
    <AppShell title="Insurance Quotations & Comparison">
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <Button asChild variant="ghost" size="sm">
            <Link to="/policies">
              <ArrowLeft className="h-4 w-4" />
              Back to Policies
            </Link>
          </Button>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Request Quotations</CardTitle>
            <CardDescription>
              AutoInsure AI retrieves quotes strictly from configured authorized partners—no mock or
              invented premiums are generated when live integrations are off.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <select
                aria-label="Select vehicle for quote"
                value={selectedVehicleId}
                onChange={(e) => setSelectedVehicleId(e.target.value)}
                className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              >
                <option value="">Select Registered Vehicle...</option>
                {(vehiclesQuery.data?.items ?? []).map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.manufacturing_year} {v.make} {v.model} ({v.display_registration_number})
                  </option>
                ))}
              </select>

              <select
                aria-label="Select product type"
                value={productType}
                onChange={(e) =>
                  setProductType(e.target.value as "comprehensive" | "third_party" | "standalone_od")
                }
                className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              >
                <option value="comprehensive">Comprehensive</option>
                <option value="third_party">Third Party Liability</option>
                <option value="standalone_od">Standalone Own Damage</option>
              </select>

              <Button
                disabled={!selectedVehicleId || generateMutation.isPending}
                onClick={() => generateMutation.mutate()}
              >
                <Scale className="h-4 w-4" aria-hidden="true" />
                {generateMutation.isPending ? "Requesting..." : "Request Insurer Quotes"}
              </Button>
            </div>

            {(providerBanner || (quotesQuery.data && !quotesQuery.data.provider_available)) && (
              <Alert variant="warning">
                <AlertCircle className="h-4 w-4" />
                <AlertTitle>Quotation Provider Status</AlertTitle>
                <AlertDescription>
                  {providerBanner || quotesQuery.data?.provider_status_message}
                </AlertDescription>
              </Alert>
            )}

            {purchaseNotice && (
              <Alert variant="info">
                <Info className="h-4 w-4" />
                <AlertDescription>{purchaseNotice}</AlertDescription>
              </Alert>
            )}
          </CardContent>
        </Card>

        {/* Saved Quotations */}
        {quotesQuery.isLoading ? (
          <LoadingSkeleton className="h-44 w-full" />
        ) : !quotesQuery.data || quotesQuery.data.items.length === 0 ? (
          <EmptyState
            icon={Scale}
            title="No quotations available yet"
            description="Request quotations once an authorized insurer partner integration is active."
          />
        ) : (
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base">Available Quotations</CardTitle>
                  <CardDescription>
                    Select 2 to 4 quotes of matching product types to inspect a side-by-side
                    comparison.
                  </CardDescription>
                </div>
                <Button
                  size="sm"
                  disabled={selectedQuoteIds.length < 2 || compareMutation.isPending}
                  onClick={() => compareMutation.mutate(selectedQuoteIds)}
                >
                  Compare Selected ({selectedQuoteIds.length})
                </Button>
              </div>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              {quotesQuery.data.items.map((q) => {
                const checked = selectedQuoteIds.includes(q.id);
                const isExpired = new Date(q.expires_at).getTime() <= Date.now() || q.quote_status === "expired";
                const isSandbox = q.source_type === "demonstration_sandbox";
                return (
                  <div
                    key={q.id}
                    className={`rounded-lg border p-4 text-xs ${
                      checked ? "border-primary bg-primary/[0.03]" : "bg-card"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <label className="flex items-center gap-2 font-semibold cursor-pointer">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleQuoteSelect(q.id)}
                        />
                        <span>{q.insurer_name}</span>
                      </label>
                      <div className="flex flex-wrap gap-1">
                        {isExpired && <Badge variant="destructive">Expired</Badge>}
                        <Badge variant={q.source_type === "partner_live" ? "success" : "warning"}>
                          {q.source_type === "partner_live" ? "Partner Live" : "Sandbox Fixture"}
                        </Badge>
                      </div>
                    </div>
                    <p className="mt-1 text-muted-foreground">
                      {q.product_name} ({q.product_type.replace("_", " ")})
                    </p>
                    <div className="mt-3 grid grid-cols-3 gap-2 border-t pt-2">
                      <div>
                        <p className="text-muted-foreground">Total Premium</p>
                        <p className="font-mono font-semibold">
                          {formatPaiseINR(q.total_premium_paise)}
                        </p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">IDV</p>
                        <p className="font-mono">{formatPaiseINR(q.idv_paise)}</p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Expires</p>
                        <p>{formatShortDate(q.expires_at)}</p>
                      </div>
                    </div>
                    <div className="mt-3 flex items-center justify-end gap-2">
                      {isSandbox && (
                        <span className="text-[11px] text-amber-700 dark:text-amber-400">
                          Demo only — not purchasable
                        </span>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={proposalMutation.isPending || isExpired || isSandbox}
                        onClick={() => proposalMutation.mutate(q.id)}
                      >
                        {isExpired ? "Quote Expired" : "Proceed to Purchase Proposal"}
                      </Button>
                    </div>
                  </div>
                );
              })}
            </CardContent>
          </Card>
        )}

        {/* Comparison Matrix */}
        {compareResult && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Side-by-Side Comparison</CardTitle>
              <CardDescription>{compareResult.neutral_note}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {!compareResult.compatible_products && compareResult.compatibility_warning && (
                <Alert variant="warning">
                  <ShieldAlert className="h-4 w-4" />
                  <AlertTitle>Product Mismatch Warning</AlertTitle>
                  <AlertDescription>{compareResult.compatibility_warning}</AlertDescription>
                </Alert>
              )}

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b bg-muted/40">
                      <th className="p-2.5">Attribute</th>
                      {compareResult.items.map((item) => (
                        <th key={item.quote.id} className="p-2.5">
                          {item.quote.insurer_name}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    <tr>
                      <td className="p-2.5 font-medium">Total Premium (INR)</td>
                      {compareResult.items.map((i) => (
                        <td key={i.quote.id} className="p-2.5 font-mono font-semibold">
                          {formatPaiseINR(i.quote.total_premium_paise)}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="p-2.5 font-medium">Insured Declared Value (IDV)</td>
                      {compareResult.items.map((i) => (
                        <td key={i.quote.id} className="p-2.5 font-mono">
                          {formatPaiseINR(i.quote.idv_paise)}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="p-2.5 font-medium">Compulsory / Voluntary Deductible</td>
                      {compareResult.items.map((i) => (
                        <td key={i.quote.id} className="p-2.5 font-mono">
                          {formatPaiseINR(i.quote.compulsory_deductible_paise)} /{" "}
                          {formatPaiseINR(i.quote.voluntary_deductible_paise)}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="p-2.5 font-medium">Missing / Unconfirmed Fields</td>
                      {compareResult.items.map((i) => (
                        <td key={i.quote.id} className="p-2.5">
                          {i.missing_fields.length > 0 ? (
                            <span className="text-amber-700 dark:text-amber-400">
                              {i.missing_fields.join(", ")}
                            </span>
                          ) : (
                            "All core coverages specified"
                          )}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}

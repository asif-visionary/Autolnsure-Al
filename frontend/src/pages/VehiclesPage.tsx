import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Car, Plus, ShieldAlert, ShieldCheck } from "lucide-react";
import { z } from "zod";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EmptyState, LoadingSkeleton, SectionErrorState } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { vehicleCreateSchema } from "@/lib/validators";
import type { VehicleListResponse } from "@/types/insurance";

type VehicleFormValues = z.infer<typeof vehicleCreateSchema>;

const VERIFICATION_BADGE: Record<
  string,
  { label: string; variant: "success" | "warning" | "info" | "destructive" | "outline" }
> = {
  verified: { label: "Verified", variant: "success" },
  partner_verified: { label: "Partner Verified", variant: "success" },
  manually_reviewed: { label: "Manually Verified", variant: "success" },
  pending_verification: { label: "Pending Verification", variant: "info" },
  additional_info_required: { label: "Docs Needed", variant: "warning" },
  verification_failed: { label: "Verification Failed", variant: "destructive" },
  verification_unavailable: { label: "Provider Unavailable", variant: "warning" },
  not_submitted: { label: "Customer Declared", variant: "outline" },
  archived: { label: "Archived", variant: "outline" },
};

export function VehiclesPage() {
  const { authContext, session } = useAuth();
  const queryClient = useQueryClient();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const [showForm, setShowForm] = useState(false);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const vehiclesQuery = useQuery({
    queryKey: ["customer-vehicles", userScope, includeArchived],
    queryFn: () =>
      apiRequest<VehicleListResponse>(
        `/customer/vehicles?include_archived=${includeArchived ? "true" : "false"}`
      ),
    enabled: Boolean(session),
  });

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<z.input<typeof vehicleCreateSchema>, unknown, VehicleFormValues>({
    resolver: zodResolver(vehicleCreateSchema),
    defaultValues: {
      registrationNumber: "",
      registrationState: "",
      make: "",
      model: "",
      variant: "",
      manufacturingYear: 2024,
      fuelType: "petrol",
      vehicleCategory: "private_car",
      usageType: "private",
      vin: "",
      chassisNumber: "",
      odometerKm: "",
      ownershipDeclaration: "registered_owner",
    },
  });

  const selectedCategory = watch("vehicleCategory");
  const isCommercial = selectedCategory === "commercial_ltv" || selectedCategory === "commercial_htv";

  const createMutation = useMutation({
    mutationFn: (values: VehicleFormValues) =>
      apiRequest("/customer/vehicles", {
        method: "POST",
        body: JSON.stringify({
          registration_number: values.registrationNumber,
          registration_state: values.registrationState || undefined,
          make: values.make,
          model: values.model,
          variant: values.variant || undefined,
          manufacturing_year: values.manufacturingYear,
          fuel_type: values.fuelType,
          vehicle_category: values.vehicleCategory,
          usage_type: values.usageType,
          vin: values.vin || undefined,
          chassis_number: values.chassisNumber || undefined,
          odometer_km: values.odometerKm ? Number(values.odometerKm) : undefined,
          ownership_declaration: values.ownershipDeclaration,
        }),
      }),
    onSuccess: async () => {
      setSubmitError(null);
      reset();
      setShowForm(false);
      await queryClient.invalidateQueries({ queryKey: ["customer-vehicles", userScope] });
      await queryClient.invalidateQueries({ queryKey: ["customer-dashboard", userScope] });
    },
    onError: (err) => {
      setSubmitError(
        err instanceof ApiClientError ? err.message : "Could not register vehicle right now."
      );
    },
  });

  return (
    <AppShell title="My Vehicles">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold tracking-tight">Registered Vehicles</h2>
            <p className="text-xs text-muted-foreground">
              Manage vehicle specs, RC documents, and verification state. Format validation never
              implies legal ownership verification.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
              <input
                type="checkbox"
                checked={includeArchived}
                onChange={(e) => setIncludeArchived(e.target.checked)}
              />
              Show Archived
            </label>
            <Button size="sm" onClick={() => setShowForm((s) => !s)}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              {showForm ? "Close Form" : "Register Vehicle"}
            </Button>
          </div>
        </div>

        {showForm && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Register New Vehicle</CardTitle>
              <CardDescription>
                Supports Indian RTO (e.g. TN 09 AB 1234), BH-series (22 BH 1234 AA), and Temporary
                registrations.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {submitError && (
                <Alert variant="destructive" className="mb-4">
                  <AlertCircle className="h-4 w-4" aria-hidden="true" />
                  <AlertDescription>{submitError}</AlertDescription>
                </Alert>
              )}

              <form
                onSubmit={handleSubmit((vals) => createMutation.mutate(vals))}
                className="space-y-4"
                noValidate
              >
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="registrationNumber">Registration Number *</Label>
                    <Input
                      id="registrationNumber"
                      placeholder="TN 09 AB 1234"
                      className="font-mono uppercase"
                      {...register("registrationNumber")}
                    />
                    {errors.registrationNumber && (
                      <p className="text-xs text-destructive">{errors.registrationNumber.message}</p>
                    )}
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="make">Manufacturer *</Label>
                    <Input id="make" placeholder="Hyundai" {...register("make")} />
                    {errors.make && <p className="text-xs text-destructive">{errors.make.message}</p>}
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="model">Model *</Label>
                    <Input id="model" placeholder="Creta" {...register("model")} />
                    {errors.model && (
                      <p className="text-xs text-destructive">{errors.model.message}</p>
                    )}
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="manufacturingYear">Year *</Label>
                    <Input
                      id="manufacturingYear"
                      type="number"
                      {...register("manufacturingYear")}
                    />
                    {errors.manufacturingYear && (
                      <p className="text-xs text-destructive">{errors.manufacturingYear.message}</p>
                    )}
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="fuelType">Fuel Type *</Label>
                    <select
                      id="fuelType"
                      {...register("fuelType")}
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                    >
                      <option value="petrol">Petrol</option>
                      <option value="diesel">Diesel</option>
                      <option value="cng">CNG</option>
                      <option value="ev">Electric (EV)</option>
                      <option value="hybrid">Hybrid</option>
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="vehicleCategory">Category *</Label>
                    <select
                      id="vehicleCategory"
                      {...register("vehicleCategory")}
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                    >
                      <option value="private_car">Private Car</option>
                      <option value="two_wheeler">Two Wheeler</option>
                      <option value="commercial_ltv">Commercial LTV</option>
                      <option value="commercial_htv">Commercial HTV</option>
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="usageType">Usage *</Label>
                    <select
                      id="usageType"
                      {...register("usageType")}
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                    >
                      <option value="private">Private</option>
                      <option value="commercial">Commercial</option>
                    </select>
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="vin">17-Char VIN (Optional)</Label>
                    <Input id="vin" className="font-mono uppercase" {...register("vin")} />
                    {errors.vin && <p className="text-xs text-destructive">{errors.vin.message}</p>}
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="chassisNumber">
                      Chassis Number {isCommercial ? "*" : "(Optional)"}
                    </Label>
                    <Input
                      id="chassisNumber"
                      className="font-mono uppercase"
                      {...register("chassisNumber")}
                    />
                    {errors.chassisNumber && (
                      <p className="text-xs text-destructive">{errors.chassisNumber.message}</p>
                    )}
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="ownershipDeclaration">Ownership Declaration</Label>
                    <select
                      id="ownershipDeclaration"
                      {...register("ownershipDeclaration")}
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                    >
                      <option value="registered_owner">Registered Owner</option>
                      <option value="authorized_driver">Authorized Driver</option>
                      <option value="leased_or_company">Company / Leased</option>
                    </select>
                  </div>
                </div>

                <div className="flex justify-end gap-2">
                  <Button type="button" variant="outline" onClick={() => setShowForm(false)}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={isSubmitting || createMutation.isPending}>
                    {createMutation.isPending ? "Registering..." : "Register Vehicle"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {vehiclesQuery.isLoading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <LoadingSkeleton key={i} className="h-44 w-full" />
            ))}
          </div>
        ) : vehiclesQuery.isError ? (
          <SectionErrorState
            title="Could not load registered vehicles"
            message={
              vehiclesQuery.error instanceof ApiClientError
                ? vehiclesQuery.error.message
                : "Failed to fetch vehicles."
            }
            onRetry={() => void vehiclesQuery.refetch()}
          />
        ) : !vehiclesQuery.data || vehiclesQuery.data.items.length === 0 ? (
          <EmptyState
            icon={Car}
            title="No vehicles registered yet"
            description="Register your first automobile to upload RC documents, associate verified policies, and request quotes."
            action={
              <Button size="sm" onClick={() => setShowForm(true)}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add Your First Vehicle
              </Button>
            }
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {vehiclesQuery.data.items.map((v) => {
              const vBadge = VERIFICATION_BADGE[v.verification_status] ?? {
                label: v.verification_status,
                variant: "outline" as const,
              };
              return (
                <Card key={v.id} className="flex flex-col justify-between">
                  <CardHeader className="pb-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">
                          {v.manufacturing_year} {v.make} {v.model}
                        </CardTitle>
                        <CardDescription className="font-mono font-medium text-foreground">
                          {v.display_registration_number}
                        </CardDescription>
                      </div>
                      <Badge variant={vBadge.variant}>{vBadge.label}</Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    <div className="grid grid-cols-2 gap-2 text-muted-foreground">
                      <span>Fuel: <strong className="text-foreground uppercase">{v.fuel_type}</strong></span>
                      <span>Category: <strong className="text-foreground capitalize">{v.vehicle_category.replace("_", " ")}</strong></span>
                      <span>Usage: <strong className="text-foreground capitalize">{v.usage_type}</strong></span>
                      <span>VIN: <strong className="font-mono text-foreground">{v.vin_masked || "Not provided"}</strong></span>
                    </div>

                    <div className="flex items-center gap-1.5 rounded bg-muted/40 px-2.5 py-1.5 text-[11px] text-muted-foreground">
                      {v.verification_status === "verified" || v.verification_status === "partner_verified" ? (
                        <ShieldCheck className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                      ) : (
                        <ShieldAlert className="h-3.5 w-3.5 text-amber-600 shrink-0" />
                      )}
                      <span>
                        Source: {v.verification_source?.replaceAll("_", " ") || "customer declared"}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-2 pt-1">
                      <Button asChild size="sm" variant="default" className="flex-1">
                        <Link to={`/vehicles/${v.id}`}>View Details</Link>
                      </Button>
                      <Button asChild size="sm" variant="outline">
                        <Link to={`/policies/quotes?vehicle_id=${v.id}`}>Get Quotes</Link>
                      </Button>
                    </div>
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

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  FileText,
  MapPin,
  Save,
  Trash2,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PincodeInput } from "@/components/location/PincodeInput";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { EmptyState, LoadingSkeleton } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import type { NearestRoadResponse } from "@/types/location";
import { validateDocumentFileClient } from "@/lib/validators";
import type { ClaimDetailResponse } from "@/types/claims";
import type { PolicyListResponse, VehicleListResponse } from "@/types/insurance";

const STEPS = [
  "Vehicle & Policy",
  "Accident Details",
  "Circumstances",
  "Damage Details",
  "Evidence Upload",
  "Review & Submit",
  "Confirmation",
];

export function ClaimWizardPage() {
  const [searchParams] = useSearchParams();
  const initialDraftId = searchParams.get("draft_id") || "";
  const navigate = useNavigate();
  const { authContext, session } = useAuth();
  const queryClient = useQueryClient();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const [step, setStep] = useState(1);
  const [draftId, setDraftId] = useState(initialDraftId);
  const [draftVersion, setDraftVersion] = useState<number | undefined>(undefined);
  const [vehicleId, setVehicleId] = useState("");
  const [policyId, setPolicyId] = useState("");
  const [claimType, setClaimType] = useState<"accident_damage" | "theft" | "fire" | "natural_calamity" | "third_party">("accident_damage");
  const [accidentAt, setAccidentAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [accidentTimezone] = useState("Asia/Kolkata");
  const [accidentType, setAccidentType] = useState("collision");
  const [accidentAddress, setAccidentAddress] = useState("");
  const [accidentCity, setAccidentCity] = useState("");
  const [accidentState, setAccidentState] = useState("");
  const [accidentPostalCode, setAccidentPostalCode] = useState("");
  const [accidentDescription, setAccidentDescription] = useState("");
  const [gpsConsent, setGpsConsent] = useState(false);
  const [latitude, setLatitude] = useState<number | null>(null);
  const [longitude, setLongitude] = useState<number | null>(null);
  const [snappedRoad, setSnappedRoad] = useState<NearestRoadResponse | null>(null);

  const [vehiclesInvolved, setVehiclesInvolved] = useState(1);
  const [thirdPartyInvolved, setThirdPartyInvolved] = useState(false);
  const [injuryReported, setInjuryReported] = useState(false);
  const [policeAvailable, setPoliceAvailable] = useState(false);
  const [firNumber, setFirNumber] = useState("");
  const [vehicleDrivable, setVehicleDrivable] = useState(true);
  const [towingNeeded, setTowingNeeded] = useState(false);
  const [thirdPartyReg, setThirdPartyReg] = useState("");
  const [thirdPartyDamage, setThirdPartyDamage] = useState("");
  const [driverName, setDriverName] = useState("");
  const [driverRelationship, setDriverRelationship] = useState("Self");
  const [drivingLicenceAvailable, setDrivingLicenceAvailable] = useState(true);

  const [damageCategory, setDamageCategory] = useState("front_bumper");
  const [damageLocation, setDamageLocation] = useState("Front bumper & grille");
  const [damageDescription, setDamageDescription] = useState("");
  const [estimatedInr, setEstimatedInr] = useState("");

  const [evidenceCategory, setEvidenceCategory] = useState("accident_photo");
  const [uploadProgress, setUploadProgress] = useState(0);
  const [declarationAccepted, setDeclarationAccepted] = useState(false);
  const [submittedClaim, setSubmittedClaim] = useState<ClaimDetailResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);
  const [idemKey] = useState(() => `sub-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const vehiclesQuery = useQuery({
    queryKey: ["customer-vehicles", userScope, false],
    queryFn: () => apiRequest<VehicleListResponse>("/customer/vehicles?include_archived=false"),
    enabled: Boolean(session),
  });

  const policiesQuery = useQuery({
    queryKey: ["customer-policies-wizard", userScope, vehicleId],
    queryFn: () =>
      apiRequest<PolicyListResponse>(
        vehicleId ? `/customer/policies?vehicle_id=${vehicleId}` : "/customer/policies"
      ),
    enabled: Boolean(session),
  });

  const draftQuery = useQuery({
    queryKey: ["customer-claim-draft", userScope, draftId],
    queryFn: () => apiRequest<ClaimDetailResponse>(`/customer/claims/${draftId}`),
    enabled: Boolean(session && draftId),
  });

  useEffect(() => {
    const d = draftQuery.data;
    if (!d || d.claim.customer_status !== "draft") return;
    setDraftVersion(d.claim.version);
    setVehicleId(d.claim.vehicle_id);
    setPolicyId(d.claim.policy_id);
    setAccidentType(d.claim.accident_type);
    setAccidentAt(new Date(d.claim.accident_at).toISOString().slice(0, 16));
    setAccidentAddress(d.accident_location_address || "");
    setAccidentCity(d.claim.accident_city || "");
    setAccidentState(d.claim.accident_state || "");
    setAccidentPostalCode(d.accident_postal_code || "");
    setAccidentDescription(d.accident_description || "");
    setGpsConsent(d.location_consent_granted);
    setLatitude(d.latitude);
    setLongitude(d.longitude);
    if (d.damages.length > 0 && d.damages[0]) {
      setDamageCategory(d.damages[0].damage_category);
      setDamageLocation(d.damages[0].damage_location);
      setDamageDescription(d.damages[0].description);
      if (d.damages[0].customer_estimated_repair_paise) {
        setEstimatedInr(String(Math.round(d.damages[0].customer_estimated_repair_paise / 100)));
      }
    }
    setStep(Math.min(6, Math.max(1, d.claim.draft_step)));
  }, [draftQuery.data]);

  const associatedPolicies = useMemo(
    () => (policiesQuery.data?.items ?? []).filter((p) => p.status !== "cancelled"),
    [policiesQuery.data]
  );

  const buildPayload = (targetStep: number) => ({
    vehicle_id: vehicleId,
    policy_id: policyId,
    claim_type: claimType,
    accident_at: new Date(accidentAt).toISOString(),
    accident_timezone: accidentTimezone,
    accident_type: accidentType,
    accident_description: accidentDescription || undefined,
    accident_location_address: accidentAddress || undefined,
    accident_city: accidentCity || undefined,
    accident_state: accidentState || undefined,
    accident_postal_code: accidentPostalCode || undefined,
    location_consent_granted: gpsConsent,
    latitude: gpsConsent ? latitude : null,
    longitude: gpsConsent ? longitude : null,
    circumstances: {
      vehicles_involved: vehiclesInvolved,
      third_party_involved: thirdPartyInvolved,
      injury_reported: injuryReported,
      emergency_services_called: false,
      police_report_available: policeAvailable,
      fir_number: firNumber || undefined,
      vehicle_drivable: vehicleDrivable,
      towing_needed: towingNeeded,
      driver_name: driverName || undefined,
      driver_relationship: driverRelationship || undefined,
      driving_licence_available: drivingLicenceAvailable,
    },
    third_party_details: thirdPartyInvolved
      ? {
          third_party_vehicle_reg: thirdPartyReg || undefined,
          property_damage_description: thirdPartyDamage || undefined,
        }
      : undefined,
    damages:
      damageDescription.trim().length >= 3
        ? [
            {
              damage_category: damageCategory,
              damage_location: damageLocation || "Vehicle Exterior",
              description: damageDescription,
              customer_estimated_repair_paise: estimatedInr
                ? Math.round(Number(estimatedInr) * 100)
                : undefined,
            },
          ]
        : [],
    customer_estimated_amount_paise: estimatedInr
      ? Math.round(Number(estimatedInr) * 100)
      : undefined,
    draft_step: targetStep,
  });

  const saveDraftMutation = useMutation({
    mutationFn: async (targetStep: number) => {
      if (!vehicleId || !policyId) {
        throw new Error("Select both a registered vehicle and an associated policy first.");
      }
      if (!draftId) {
        return apiRequest<ClaimDetailResponse>("/customer/claims", {
          method: "POST",
          body: JSON.stringify(buildPayload(targetStep)),
        });
      }
      return apiRequest<ClaimDetailResponse>(`/customer/claims/${draftId}/draft`, {
        method: "PATCH",
        body: JSON.stringify({
          ...buildPayload(targetStep),
          expected_version: draftVersion,
        }),
      });
    },
    onSuccess: async (res) => {
      setErrorMsg(null);
      setDraftId(res.claim.id);
      setDraftVersion(res.claim.version);
      setInfoMsg("Draft saved securely.");
      await queryClient.invalidateQueries({ queryKey: ["customer-claims", userScope] });
    },
    onError: (err) => {
      setInfoMsg(null);
      setErrorMsg(
        err instanceof ApiClientError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Failed to save draft."
      );
    },
  });

  const submitMutation = useMutation({
    mutationFn: async () => {
      let activeId = draftId;
      if (!activeId) {
        const created = await apiRequest<ClaimDetailResponse>("/customer/claims", {
          method: "POST",
          body: JSON.stringify(buildPayload(6)),
        });
        activeId = created.claim.id;
        setDraftId(activeId);
        setDraftVersion(created.claim.version);
      } else {
        await apiRequest<ClaimDetailResponse>(`/customer/claims/${activeId}/draft`, {
          method: "PATCH",
          body: JSON.stringify({ ...buildPayload(6), expected_version: draftVersion }),
        });
      }
      return apiRequest<ClaimDetailResponse>(`/customer/claims/${activeId}/submit`, {
        method: "POST",
        headers: { "Idempotency-Key": idemKey },
        body: JSON.stringify({ declaration_accepted: true, declaration_version: "v1.0" }),
      });
    },
    onSuccess: async (res) => {
      setErrorMsg(null);
      setSubmittedClaim(res);
      setStep(7);
      await queryClient.invalidateQueries({ queryKey: ["customer-claims", userScope] });
      await queryClient.invalidateQueries({ queryKey: ["customer-dashboard", userScope] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Could not submit claim.");
    },
  });

  const handleEvidenceUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    setErrorMsg(null);
    const file = e.target.files?.[0];
    if (!file) return;
    const clientErr = validateDocumentFileClient(file);
    if (clientErr) {
      setErrorMsg(clientErr);
      return;
    }

    try {
      let activeId = draftId;
      if (!activeId) {
        const created = await saveDraftMutation.mutateAsync(5);
        activeId = created.claim.id;
      }
      setUploadProgress(25);
      const init = await apiRequest<{
        document_id: string;
        upload_url: string;
        required_headers: Record<string, string>;
      }>(`/customer/claims/${activeId}/documents/upload-url`, {
        method: "POST",
        body: JSON.stringify({
          evidence_category: evidenceCategory,
          filename: file.name,
          mime_type: file.type,
          file_size_bytes: file.size,
        }),
      });
      setUploadProgress(60);
      const putResp = await fetch(init.upload_url, {
        method: "PUT",
        headers: init.required_headers,
        body: file,
      });
      if (!putResp.ok) throw new Error("Upload to private storage failed.");
      setUploadProgress(85);
      await apiRequest(`/customer/claims/${activeId}/documents/complete`, {
        method: "POST",
        body: JSON.stringify({ document_id: init.document_id }),
      });
      setUploadProgress(100);
      if (fileRef.current) fileRef.current.value = "";
      await queryClient.invalidateQueries({ queryKey: ["customer-claim-draft", userScope, activeId] });
      setInfoMsg("Evidence photograph/document uploaded and verified cleanly.");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Evidence upload failed.");
    } finally {
      setUploadProgress(0);
    }
  };

  const captureGps = () => {
    if (!navigator.geolocation) {
      setErrorMsg("Geolocation is unavailable in this browser.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGpsConsent(true);
        setLatitude(Number(pos.coords.latitude.toFixed(6)));
        setLongitude(Number(pos.coords.longitude.toFixed(6)));
        setInfoMsg("Device GPS coordinates attached with your consent.");
      },
      () => {
        setErrorMsg("GPS permission denied or unavailable. Enter accident address manually.");
      }
    );
  };

  const vehicles = vehiclesQuery.data?.items ?? [];

  return (
    <AppShell title="Report Motor Insurance Claim">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button asChild variant="ghost" size="sm">
            <Link to="/claims">
              <ArrowLeft className="h-4 w-4" />
              Back to My Claims
            </Link>
          </Button>
          {step < 7 && vehicleId && policyId && (
            <Button
              size="sm"
              variant="outline"
              disabled={saveDraftMutation.isPending}
              onClick={() => void saveDraftMutation.mutate(step)}
            >
              <Save className="h-4 w-4" aria-hidden="true" />
              {saveDraftMutation.isPending ? "Saving..." : "Save Draft"}
            </Button>
          )}
        </div>

        {/* Stepper Header */}
        <Card>
          <CardContent className="p-4">
            <div className="mb-2 flex items-center justify-between text-xs font-medium">
              <span>
                Step {step} of {STEPS.length}: {STEPS[step - 1]}
              </span>
              <span className="text-muted-foreground">
                {Math.round((step / STEPS.length) * 100)}%
              </span>
            </div>
            <Progress value={Math.round((step / STEPS.length) * 100)} />
          </CardContent>
        </Card>

        {errorMsg && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" />
            <AlertDescription>{errorMsg}</AlertDescription>
          </Alert>
        )}
        {infoMsg && (
          <Alert variant="info">
            <AlertDescription>{infoMsg}</AlertDescription>
          </Alert>
        )}

        {vehiclesQuery.isLoading ? (
          <LoadingSkeleton className="h-48 w-full" />
        ) : vehicles.length === 0 ? (
          <EmptyState
            icon={AlertCircle}
            title="No registered vehicles found"
            description="Register your vehicle and associate an active policy before starting a motor claim."
            action={
              <Button asChild size="sm">
                <Link to="/vehicles">Register Vehicle</Link>
              </Button>
            }
          />
        ) : (
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">{STEPS[step - 1]}</CardTitle>
              <CardDescription>
                Draft progress persists in PostgreSQL. Submitting generates a unique AutoInsure AI
                claim reference.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              {step === 1 && (
                <div className="space-y-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="claimVehicle">Select Registered Vehicle *</Label>
                    <select
                      id="claimVehicle"
                      value={vehicleId}
                      onChange={(e) => {
                        setVehicleId(e.target.value);
                        setPolicyId("");
                      }}
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                    >
                      <option value="">Choose a vehicle...</option>
                      {vehicles.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.manufacturing_year} {v.make} {v.model} ({v.display_registration_number}) —{" "}
                          {v.verification_status.replaceAll("_", " ")}
                        </option>
                      ))}
                    </select>
                  </div>

                  {vehicleId && (
                    <div className="space-y-1.5">
                      <Label htmlFor="claimPolicy">Select Associated Policy *</Label>
                      {associatedPolicies.length === 0 ? (
                        <Alert variant="warning">
                          <AlertDescription>
                            No eligible non-cancelled policies are associated with this vehicle.{" "}
                            <Link to="/policy-links" className="underline font-medium">
                              Link an existing policy
                            </Link>
                          </AlertDescription>
                        </Alert>
                      ) : (
                        <select
                          id="claimPolicy"
                          value={policyId}
                          onChange={(e) => setPolicyId(e.target.value)}
                          className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                        >
                          <option value="">Choose associated policy...</option>
                          {associatedPolicies.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.insurer_name} ({p.masked_policy_number}) — {p.status} /{" "}
                              {p.verification_status}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                  )}

                  <div className="space-y-1.5">
                    <Label htmlFor="claimCategory">Claim Category</Label>
                    <select
                      id="claimCategory"
                      value={claimType}
                      onChange={(e) =>
                        setClaimType(
                          e.target.value as
                            | "accident_damage"
                            | "theft"
                            | "fire"
                            | "natural_calamity"
                            | "third_party"
                        )
                      }
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                    >
                      <option value="accident_damage">Accident / Own Damage</option>
                      <option value="theft">Vehicle Theft</option>
                      <option value="fire">Fire Incident</option>
                      <option value="natural_calamity">Flood / Natural Event</option>
                      <option value="third_party">Third-Party Liability</option>
                    </select>
                  </div>
                </div>
              )}

              {step === 2 && (
                <div className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1">
                      <Label htmlFor="accidentAt">Accident Date &amp; Time ({accidentTimezone}) *</Label>
                      <Input
                        id="accidentAt"
                        type="datetime-local"
                        value={accidentAt}
                        onChange={(e) => setAccidentAt(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="accidentType">Incident Type *</Label>
                      <select
                        id="accidentType"
                        value={accidentType}
                        onChange={(e) => setAccidentType(e.target.value)}
                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                      >
                        <option value="collision">Collision</option>
                        <option value="single_vehicle">Single Vehicle</option>
                        <option value="multi_vehicle">Multi-Vehicle</option>
                        <option value="theft">Theft</option>
                        <option value="fire">Fire</option>
                        <option value="flood_natural_event">Flood / Natural Event</option>
                        <option value="other_covered">Other</option>
                      </select>
                    </div>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="accidentAddress">Accident Location / Street Address *</Label>
                    <Input
                      id="accidentAddress"
                      placeholder="Anna Salai near Gemini Flyover"
                      value={accidentAddress}
                      onChange={(e) => setAccidentAddress(e.target.value)}
                    />
                  </div>
                  <div className="grid gap-3 sm:grid-cols-3">
                    <div className="space-y-1">
                      <Label htmlFor="accidentCity">City</Label>
                      <Input id="accidentCity" value={accidentCity} onChange={(e) => setAccidentCity(e.target.value)} />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="accidentState">State</Label>
                      <Input id="accidentState" value={accidentState} onChange={(e) => setAccidentState(e.target.value)} />
                    </div>
                    <div className="space-y-1">
                      <PincodeInput
                        id="accidentPostal"
                        label="Accident PIN Code"
                        value={accidentPostalCode}
                        onChange={setAccidentPostalCode}
                        onResolved={({ state, district }) => {
                          if (state && !accidentState.trim()) setAccidentState(state);
                          if (district && !accidentCity.trim()) setAccidentCity(district);
                        }}
                      />
                    </div>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="accidentDescription">Accident Description * (min 10 characters)</Label>
                    <textarea
                      id="accidentDescription"
                      rows={3}
                      value={accidentDescription}
                      onChange={(e) => setAccidentDescription(e.target.value)}
                      placeholder="Describe clearly how the incident occurred..."
                      className="w-full rounded-md border border-input bg-background p-2.5 text-sm"
                    />
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    <Button type="button" size="sm" variant="outline" onClick={captureGps}>
                      <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                      Attach Optional GPS Location
                    </Button>
                    {gpsConsent && latitude !== null && longitude !== null && (
                      <>
                        <span className="font-mono text-muted-foreground">
                          {latitude}, {longitude} (Consented)
                        </span>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={async () => {
                            try {
                              const snapped = await apiRequest<NearestRoadResponse>(
                                `/location/nearest-road?lon=${longitude}&lat=${latitude}`
                              );
                              setSnappedRoad(snapped);
                            } catch {
                              setSnappedRoad(null);
                            }
                          }}
                        >
                          Snap to Nearest Road (OSRM)
                        </Button>
                      </>
                    )}
                  </div>
                  {snappedRoad && snappedRoad.matches[0] && (
                    <p className="text-xs text-muted-foreground">
                      Nearest Road Reference (original GPS preserved):{" "}
                      {snappedRoad.matches[0].road_name ?? "Unnamed road"} (
                      {snappedRoad.matches[0].snapped_lat.toFixed(5)},{" "}
                      {snappedRoad.matches[0].snapped_lon.toFixed(5)},{" "}
                      {Math.round(snappedRoad.matches[0].distance_metres)} m away).{" "}
                      {snappedRoad.verification_note}
                    </p>
                  )}
                </div>
              )}

              {step === 3 && (
                <div className="space-y-3">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1">
                      <Label htmlFor="vehiclesInvolved">Vehicles Involved</Label>
                      <Input
                        id="vehiclesInvolved"
                        type="number"
                        min={1}
                        max={20}
                        value={vehiclesInvolved}
                        onChange={(e) => setVehiclesInvolved(Number(e.target.value) || 1)}
                      />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="firNumber">Police FIR / CSR Reference (if filed)</Label>
                      <Input id="firNumber" value={firNumber} onChange={(e) => setFirNumber(e.target.value)} />
                    </div>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={thirdPartyInvolved} onChange={(e) => setThirdPartyInvolved(e.target.checked)} />
                      Third-party vehicle or property involved
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={injuryReported} onChange={(e) => setInjuryReported(e.target.checked)} />
                      Injuries reported
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={policeAvailable} onChange={(e) => setPoliceAvailable(e.target.checked)} />
                      Police report / FIR available
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={vehicleDrivable} onChange={(e) => setVehicleDrivable(e.target.checked)} />
                      Vehicle is currently drivable
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={towingNeeded} onChange={(e) => setTowingNeeded(e.target.checked)} />
                      Towing assistance required
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={drivingLicenceAvailable} onChange={(e) => setDrivingLicenceAvailable(e.target.checked)} />
                      Valid driving licence available
                    </label>
                  </div>
                  <div className="grid gap-3 border-t pt-3 sm:grid-cols-2">
                    <div className="space-y-1">
                      <Label htmlFor="driverName">Driver Name (Optional)</Label>
                      <Input id="driverName" value={driverName} onChange={(e) => setDriverName(e.target.value)} placeholder="Name of person driving" />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="driverRel">Relationship with Policyholder</Label>
                      <Input id="driverRel" value={driverRelationship} onChange={(e) => setDriverRelationship(e.target.value)} placeholder="e.g. Self, Spouse, Family" />
                    </div>
                  </div>
                  {thirdPartyInvolved && (
                    <div className="grid gap-3 border-t pt-3 sm:grid-cols-2">
                      <div className="space-y-1">
                        <Label htmlFor="tpReg">Third-Party Registration Number</Label>
                        <Input id="tpReg" value={thirdPartyReg} onChange={(e) => setThirdPartyReg(e.target.value)} />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="tpDamage">Third-Party Property Damage Summary</Label>
                        <Input id="tpDamage" value={thirdPartyDamage} onChange={(e) => setThirdPartyDamage(e.target.value)} />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {step === 4 && (
                <div className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1">
                      <Label htmlFor="damageCategory">Primary Damage Area</Label>
                      <select
                        id="damageCategory"
                        value={damageCategory}
                        onChange={(e) => setDamageCategory(e.target.value)}
                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                      >
                        <option value="front_bumper">Front Bumper</option>
                        <option value="rear_bumper">Rear Bumper</option>
                        <option value="bonnet">Bonnet</option>
                        <option value="doors">Doors</option>
                        <option value="windshield">Windshield</option>
                        <option value="headlights">Headlights</option>
                        <option value="wheels_tyres">Wheels &amp; Tyres</option>
                        <option value="engine_compartment">Engine Compartment</option>
                        <option value="other_damage">Other Damage</option>
                      </select>
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="estimatedInr">Customer Estimated Repair (INR, Optional)</Label>
                      <Input
                        id="estimatedInr"
                        type="number"
                        min={0}
                        placeholder="e.g. 25000"
                        value={estimatedInr}
                        onChange={(e) => setEstimatedInr(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="damageLocation">Specific Damage Location</Label>
                    <Input id="damageLocation" value={damageLocation} onChange={(e) => setDamageLocation(e.target.value)} />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="damageDescription">Visible Damage Description</Label>
                    <textarea
                      id="damageDescription"
                      rows={3}
                      value={damageDescription}
                      onChange={(e) => setDamageDescription(e.target.value)}
                      placeholder="Describe dents, cracks, broken lamps, or mechanical symptoms (not an approved repair amount)..."
                      className="w-full rounded-md border border-input bg-background p-2.5 text-sm"
                    />
                  </div>
                </div>
              )}

              {step === 5 && (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label="Evidence category"
                      value={evidenceCategory}
                      onChange={(e) => setEvidenceCategory(e.target.value)}
                      className="h-9 rounded-md border border-input bg-background px-3 text-xs"
                    >
                      <option value="accident_photo">Accident Photograph</option>
                      <option value="damage_photo">Vehicle Damage Photo</option>
                      <option value="fir_police_report">FIR / Police Report (PDF)</option>
                      <option value="repair_estimate">Garage Estimate</option>
                      <option value="driving_licence">Driving Licence</option>
                      <option value="rc_book">Vehicle RC Book</option>
                      <option value="policy_document">Insurance Policy Document</option>
                      <option value="supporting_evidence">Supporting Evidence</option>
                    </select>
                    <input
                      ref={fileRef}
                      type="file"
                      accept="application/pdf,image/jpeg,image/png,image/webp"
                      aria-label="Upload claim evidence file"
                      className="hidden"
                      onChange={handleEvidenceUpload}
                    />
                    <Button type="button" size="sm" onClick={() => fileRef.current?.click()}>
                      <Upload className="h-4 w-4" aria-hidden="true" />
                      Upload Evidence
                    </Button>
                  </div>
                  {uploadProgress > 0 && <Progress value={uploadProgress} />}
                  {(draftQuery.data?.documents ?? []).length === 0 ? (
                    <p className="text-muted-foreground">
                      No evidence uploaded yet. Upload accident photos or FIR PDFs (max 10 MB each).
                    </p>
                  ) : (
                    <ul className="divide-y rounded border">
                      {(draftQuery.data?.documents ?? []).map((doc) => (
                        <li key={doc.id} className="flex items-center justify-between px-3 py-2">
                          <div className="flex items-center gap-2">
                            <FileText className="h-4 w-4 text-primary" />
                            <span>{doc.original_filename}</span>
                            <Badge variant="outline">{doc.evidence_category.replaceAll("_", " ")}</Badge>
                          </div>
                          {!doc.retention_locked && (
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              onClick={async () => {
                                await apiRequest(`/customer/claims/${draftId}/documents/${doc.id}`, {
                                  method: "DELETE",
                                });
                                await queryClient.invalidateQueries({
                                  queryKey: ["customer-claim-draft", userScope, draftId],
                                });
                              }}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-destructive" />
                            </Button>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}

              {step === 6 && (
                <div className="space-y-4">
                  <div className="rounded border bg-muted/30 p-3 space-y-2">
                    <div className="flex items-center justify-between">
                      <p>
                        <strong>Incident:</strong> {accidentType.replaceAll("_", " ")} on{" "}
                        {accidentAt} ({accidentTimezone})
                      </p>
                      <Button type="button" size="sm" variant="ghost" onClick={() => setStep(2)}>Edit</Button>
                    </div>
                    <p>
                      <strong>Location:</strong> {accidentAddress || "Not provided"}
                    </p>
                    <p>
                      <strong>Description:</strong> {accidentDescription || "Not provided"}
                    </p>
                    <div className="flex items-center justify-between">
                      <p>
                        <strong>Driver:</strong> {driverName || "Policyholder"} ({driverRelationship})
                      </p>
                      <Button type="button" size="sm" variant="ghost" onClick={() => setStep(3)}>Edit</Button>
                    </div>
                    <div className="flex items-center justify-between">
                      <p>
                        <strong>Uploaded Evidence:</strong> {draftQuery.data?.documents.length ?? 0} file(s)
                      </p>
                      <Button type="button" size="sm" variant="ghost" onClick={() => setStep(5)}>Edit</Button>
                    </div>
                  </div>
                  <Alert variant="info">
                    <AlertDescription>
                      Submitting creates an auditable claim record in AutoInsure AI. Claim coverage
                      and insurer registration require authorized review and are not automatically
                      approved upon submission.
                    </AlertDescription>
                  </Alert>
                  <label className="flex items-start gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={declarationAccepted}
                      onChange={(e) => setDeclarationAccepted(e.target.checked)}
                    />
                    <span>
                      I confirm that the information provided is accurate to the best of my
                      knowledge and that the submitted documents relate to this claim.
                    </span>
                  </label>
                </div>
              )}

              {step === 7 && submittedClaim && (
                <div className="space-y-4">
                  <Alert variant="success">
                    <CheckCircle2 className="h-4 w-4" />
                    <AlertTitle>Claim Submitted Successfully</AlertTitle>
                    <AlertDescription className="space-y-1">
                      <p>Your motor insurance claim has been received by AutoInsure AI.</p>
                      <p>
                        Claim Reference:{" "}
                        <strong className="font-mono">{submittedClaim.claim.claim_number}</strong> •
                        Vehicle: <strong>{submittedClaim.claim.vehicle_display}</strong> • Status:{" "}
                        <strong>Submitted</strong>
                      </p>
                    </AlertDescription>
                  </Alert>
                  <Alert variant="warning">
                    <AlertTitle>Important Review Notice</AlertTitle>
                    <AlertDescription>
                      Your claim has been submitted successfully. This confirmation does not mean
                      that the claim has been approved or settled. The claim will be reviewed
                      according to the applicable insurance policy and authorised claims process.
                    </AlertDescription>
                  </Alert>
                  <div className="flex flex-wrap gap-3">
                    <Button onClick={() => navigate(`/claims/${submittedClaim.claim.id}`)}>
                      View Claim
                    </Button>
                    <Button variant="outline" onClick={() => navigate("/claims")}>
                      Go to My Claims
                    </Button>
                    <Button variant="ghost" onClick={() => navigate("/customer/dashboard")}>
                      Return to Dashboard
                    </Button>
                  </div>
                </div>
              )}

              {/* Footer Navigation */}
              {step < 7 && (
                <div className="flex justify-between border-t pt-4">
                  <Button
                    type="button"
                    variant="outline"
                    disabled={step <= 1}
                    onClick={() => setStep((s) => Math.max(1, s - 1))}
                  >
                    Previous
                  </Button>
                  {step < 6 ? (
                    <Button
                      type="button"
                      disabled={step === 1 && (!vehicleId || !policyId)}
                      onClick={() => setStep((s) => Math.min(6, s + 1))}
                    >
                      Next
                    </Button>
                  ) : (
                    <Button
                      type="button"
                      disabled={!declarationAccepted || submitMutation.isPending}
                      onClick={() => submitMutation.mutate()}
                    >
                      {submitMutation.isPending ? "Submitting..." : "Submit Claim"}
                    </Button>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}

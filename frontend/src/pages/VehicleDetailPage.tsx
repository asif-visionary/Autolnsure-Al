import React, { useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  Download,
  FileText,
  Lock,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { LoadingSkeleton, SectionErrorState } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatShortDate } from "@/lib/formatters";
import { validateDocumentFileClient } from "@/lib/validators";
import type { VehicleDetailResponse } from "@/types/insurance";

export function VehicleDetailPage() {
  const { vehicleId } = useParams<{ vehicleId: string }>();
  const navigate = useNavigate();
  const { authContext, session } = useAuth();
  const queryClient = useQueryClient();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [docType, setDocType] = useState("rc_book");
  const [uploadProgress, setUploadProgress] = useState(0);
  const [docMsg, setDocMsg] = useState<string | null>(null);
  const [docError, setDocError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [odometerInput, setOdometerInput] = useState<string>("");

  const detailQuery = useQuery({
    queryKey: ["customer-vehicle", userScope, vehicleId],
    queryFn: async () => {
      const res = await apiRequest<VehicleDetailResponse>(`/customer/vehicles/${vehicleId}`);
      setOdometerInput(res.vehicle.odometer_km !== null ? String(res.vehicle.odometer_km) : "");
      return res;
    },
    enabled: Boolean(session && vehicleId),
  });

  const verifyMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/customer/vehicles/${vehicleId}/verification-requests`, { method: "POST" }),
    onSuccess: async (res: unknown) => {
      setActionError(null);
      const r = res as { message?: string };
      setActionMsg(r.message || "Verification request recorded.");
      await queryClient.invalidateQueries({ queryKey: ["customer-vehicle", userScope, vehicleId] });
      await queryClient.invalidateQueries({ queryKey: ["customer-vehicles", userScope] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Verification request failed.");
    },
  });

  const updateOdometerMutation = useMutation({
    mutationFn: () => {
      if (odometerInput.trim() !== "") {
        const parsed = Number(odometerInput);
        if (!Number.isInteger(parsed) || parsed < 0 || parsed > 2_000_000) {
          return Promise.reject(
            new ApiClientError(
              "INVALID_ODOMETER",
              "Odometer reading must be a whole number between 0 and 2,000,000 km.",
              422
            )
          );
        }
      }
      return apiRequest(`/customer/vehicles/${vehicleId}`, {
        method: "PATCH",
        body: JSON.stringify({
          odometer_km: odometerInput.trim() ? Number(odometerInput) : null,
          expected_updated_at: detailQuery.data?.vehicle.updated_at,
        }),
      });
    },
    onSuccess: async () => {
      setActionError(null);
      setActionMsg("Vehicle details updated cleanly.");
      await queryClient.invalidateQueries({ queryKey: ["customer-vehicle", userScope, vehicleId] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Failed to update vehicle.");
    },
  });

  const archiveMutation = useMutation({
    mutationFn: () => apiRequest(`/customer/vehicles/${vehicleId}`, { method: "DELETE" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["customer-vehicles", userScope] });
      await queryClient.invalidateQueries({ queryKey: ["customer-dashboard", userScope] });
      navigate("/vehicles");
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Could not archive vehicle.");
    },
  });

  const handleDocumentSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    setDocError(null);
    setDocMsg(null);
    const file = e.target.files?.[0];
    if (!file || !vehicleId) return;

    const clientErr = validateDocumentFileClient(file);
    if (clientErr) {
      setDocError(clientErr);
      return;
    }

    try {
      setUploadProgress(25);
      const init = await apiRequest<{
        document_id: string;
        upload_url: string;
        required_headers: Record<string, string>;
      }>(`/customer/vehicles/${vehicleId}/documents/upload-url`, {
        method: "POST",
        body: JSON.stringify({
          document_type: docType,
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
      if (!putResp.ok) {
        throw new Error("Could not upload file bytes to private storage.");
      }
      setUploadProgress(85);

      await apiRequest(`/customer/vehicles/${vehicleId}/documents`, {
        method: "POST",
        body: JSON.stringify({ document_id: init.document_id }),
      });

      setUploadProgress(100);
      setDocMsg(
        "Document uploaded and verified safely. Note: Uploaded documents remain pending authorized review and do not auto-verify ownership."
      );
      if (fileInputRef.current) fileInputRef.current.value = "";
      await queryClient.invalidateQueries({ queryKey: ["customer-vehicle", userScope, vehicleId] });
    } catch (err) {
      setDocError(err instanceof ApiClientError ? err.message : "Document upload failed.");
    } finally {
      setUploadProgress(0);
    }
  };

  const handleDownload = async (docId: string) => {
    setDocError(null);
    try {
      const dl = await apiRequest<{ download_url: string }>(
        `/customer/vehicles/${vehicleId}/documents/${docId}/download`
      );
      window.open(dl.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setDocError(err instanceof ApiClientError ? err.message : "Could not issue signed download link.");
    }
  };

  const handleDeleteDoc = async (docId: string) => {
    setDocError(null);
    try {
      await apiRequest(`/customer/vehicles/${vehicleId}/documents/${docId}`, { method: "DELETE" });
      await queryClient.invalidateQueries({ queryKey: ["customer-vehicle", userScope, vehicleId] });
    } catch (err) {
      setDocError(err instanceof ApiClientError ? err.message : "Could not delete document.");
    }
  };

  const detail = detailQuery.data;

  return (
    <AppShell title="Vehicle Details & Documents">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button asChild variant="ghost" size="sm">
            <Link to="/vehicles">
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              Back to Vehicles
            </Link>
          </Button>
          {detail && detail.vehicle.vehicle_status !== "archived" && (
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={verifyMutation.isPending}
                onClick={() => verifyMutation.mutate()}
              >
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                {verifyMutation.isPending ? "Checking..." : "Request Verification"}
              </Button>
              <AlertDialog>
                <AlertDialogTrigger asChild>
                  <Button size="sm" variant="destructive">
                    Archive Vehicle
                  </Button>
                </AlertDialogTrigger>
                <AlertDialogContent>
                  <AlertDialogHeader>
                    <AlertDialogTitle>Archive {detail.vehicle.display_registration_number}?</AlertDialogTitle>
                    <AlertDialogDescription>
                      Archived vehicles cannot be linked to new active policies. Archival is blocked
                      if historical claims or active policies exist.
                    </AlertDialogDescription>
                  </AlertDialogHeader>
                  <AlertDialogFooter>
                    <AlertDialogCancel>Cancel</AlertDialogCancel>
                    <AlertDialogAction onClick={() => archiveMutation.mutate()}>
                      Archive Vehicle
                    </AlertDialogAction>
                  </AlertDialogFooter>
                </AlertDialogContent>
              </AlertDialog>
            </div>
          )}
        </div>

        {actionError && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" />
            <AlertDescription>{actionError}</AlertDescription>
          </Alert>
        )}
        {actionMsg && (
          <Alert variant="info">
            <AlertDescription>{actionMsg}</AlertDescription>
          </Alert>
        )}

        {detailQuery.isLoading ? (
          <LoadingSkeleton className="h-64 w-full" />
        ) : detailQuery.isError || !detail ? (
          <SectionErrorState
            message={
              detailQuery.error instanceof ApiClientError
                ? detailQuery.error.message
                : "Could not load vehicle details."
            }
            onRetry={() => void detailQuery.refetch()}
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-3">
            {/* Vehicle Summary + Specs */}
            <Card className="lg:col-span-2">
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <CardTitle className="text-xl">
                      {detail.vehicle.manufacturing_year} {detail.vehicle.make}{" "}
                      {detail.vehicle.model}
                    </CardTitle>
                    <CardDescription className="font-mono text-foreground">
                      {detail.vehicle.display_registration_number}
                    </CardDescription>
                  </div>
                  <Badge variant={detail.vehicle.verification_status === "verified" ? "success" : "warning"}>
                    {detail.vehicle.verification_status.replaceAll("_", " ")}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                {(detail.vehicle.verification_status === "verified" ||
                  detail.vehicle.verification_status === "partner_verified") && (
                  <Alert variant="info">
                    <Lock className="h-4 w-4" />
                    <AlertTitle>Verified Identity Fields Locked</AlertTitle>
                    <AlertDescription>
                      Core registration, make/model, and VIN/chassis identifiers are locked after
                      verification. You may still update odometer readings below.
                    </AlertDescription>
                  </Alert>
                )}

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 rounded-lg border p-3.5">
                  <div>
                    <p className="text-muted-foreground">Category</p>
                    <p className="font-medium capitalize">
                      {detail.vehicle.vehicle_category.replace("_", " ")}
                    </p>
                  </div>
                  <div>
                    <p className="text-muted-foreground">Fuel &amp; Usage</p>
                    <p className="font-medium uppercase">
                      {detail.vehicle.fuel_type} ({detail.vehicle.usage_type})
                    </p>
                  </div>
                  <div>
                    <p className="text-muted-foreground">Masked VIN</p>
                    <p className="font-mono font-medium">
                      {detail.vehicle.vin_masked || "Not supplied"}
                    </p>
                  </div>
                  <div>
                    <p className="text-muted-foreground">Registered On</p>
                    <p className="font-medium">{formatShortDate(detail.vehicle.created_at)}</p>
                  </div>
                </div>

                <div className="flex flex-wrap items-end gap-3 border-t pt-4">
                  <div className="space-y-1">
                    <Label htmlFor="odometerInput">Odometer Reading (km)</Label>
                    <Input
                      id="odometerInput"
                      type="number"
                      className="w-40"
                      value={odometerInput}
                      onChange={(e) => setOdometerInput(e.target.value)}
                    />
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={updateOdometerMutation.isPending}
                    onClick={() => updateOdometerMutation.mutate()}
                  >
                    Update Odometer
                  </Button>
                </div>
              </CardContent>
            </Card>

            {/* Linked Policies */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Insurance History</CardTitle>
                <CardDescription>Policies associated with this vehicle.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {detail.policies.length === 0 ? (
                  <p className="text-muted-foreground">
                    No policies linked yet.{" "}
                    <Link to="/policy-links" className="text-primary underline">
                      Link an existing policy
                    </Link>
                  </p>
                ) : (
                  detail.policies.map((p) => (
                    <Link
                      key={p.policy_id}
                      to={`/policies/${p.policy_id}`}
                      className="block rounded-md border p-3 hover:border-primary"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold">{p.insurer_name}</span>
                        <Badge variant={p.status === "active" ? "success" : "outline"}>
                          {p.status}
                        </Badge>
                      </div>
                      <p className="mt-1 font-mono text-muted-foreground">
                        {p.masked_policy_number}
                      </p>
                    </Link>
                  ))
                )}
              </CardContent>
            </Card>

            {/* Vehicle Documents Vault */}
            <Card className="lg:col-span-3">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <CardTitle className="text-base">Vehicle Documents (RC &amp; Supporting)</CardTitle>
                    <CardDescription>
                      Private encrypted storage &middot; PDF, JPEG, PNG, or WebP up to 10 MB.
                      Uploaded files are validated and never overwrite verified identity records.
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label="Document category"
                      value={docType}
                      onChange={(e) => setDocType(e.target.value)}
                      className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
                    >
                      <option value="rc_book">Registration Certificate (RC)</option>
                      <option value="purchase_invoice">Purchase Invoice</option>
                      <option value="inspection_report">Inspection Report</option>
                      <option value="previous_policy">Previous Insurance PDF</option>
                      <option value="supporting_document">Other Supporting Doc</option>
                    </select>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept="application/pdf,image/jpeg,image/png,image/webp"
                      aria-label="Upload vehicle document"
                      className="hidden"
                      onChange={handleDocumentSelect}
                    />
                    <Button size="sm" onClick={() => fileInputRef.current?.click()}>
                      <Upload className="h-4 w-4" aria-hidden="true" />
                      Upload Document
                    </Button>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {uploadProgress > 0 && <Progress value={uploadProgress} />}
                {docError && (
                  <Alert variant="destructive">
                    <AlertCircle className="h-4 w-4" />
                    <AlertDescription>{docError}</AlertDescription>
                  </Alert>
                )}
                {docMsg && (
                  <Alert variant="success">
                    <AlertDescription>{docMsg}</AlertDescription>
                  </Alert>
                )}

                {detail.documents.length === 0 ? (
                  <p className="py-4 text-center text-xs text-muted-foreground">
                    No documents uploaded for this vehicle yet.
                  </p>
                ) : (
                  <ul className="divide-y rounded-lg border">
                    {detail.documents.map((doc) => (
                      <li
                        key={doc.id}
                        className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
                      >
                        <div className="flex items-center gap-3">
                          <FileText className="h-4 w-4 text-primary shrink-0" />
                          <div>
                            <p className="font-medium text-foreground">{doc.original_filename}</p>
                            <p className="text-muted-foreground">
                              {doc.document_type.replaceAll("_", " ")} &middot;{" "}
                              {Math.max(1, Math.round(doc.file_size / 1024))} KB &middot;{" "}
                              <Badge variant="outline">{doc.verification_status.replaceAll("_", " ")}</Badge>
                            </p>
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleDownload(doc.id)}
                          >
                            <Download className="h-3.5 w-3.5" aria-hidden="true" />
                            Download
                          </Button>
                          {!doc.retention_locked && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => void handleDeleteDoc(doc.id)}
                              aria-label={`Delete ${doc.original_filename}`}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-destructive" aria-hidden="true" />
                            </Button>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>
        )}
      </div>
    </AppShell>
  );
}

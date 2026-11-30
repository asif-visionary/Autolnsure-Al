import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FileText,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { EmptyState, LoadingSkeleton, SectionErrorState } from "@/components/ui/StateBlocks";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest } from "@/lib/api";
import { formatShortDate } from "@/lib/formatters";
import type {
  DocumentCategory,
  DocumentExtractedData,
  DocumentListResponse,
  DocumentSummary,
  DocumentVerificationStatus,
} from "@/types/documents";

const CATEGORY_OPTIONS: Array<{ value: DocumentCategory; label: string }> = [
  { value: "policy_pdf", label: "Insurance Policy PDF" },
  { value: "rc_book", label: "Registration Certificate (RC)" },
  { value: "repair_estimate", label: "Repair Estimate" },
  { value: "garage_invoice", label: "Garage Final Invoice" },
  { value: "fir_police_report", label: "FIR / Police Report" },
  { value: "accident_report", label: "Accident Report" },
  { value: "surveyor_report", label: "Surveyor Report" },
  { value: "damage_photo", label: "Vehicle Damage Photo" },
  { value: "supporting_document", label: "Supporting Document" },
];

function statusBadgeVariant(status: string): "default" | "secondary" | "destructive" | "outline" {
  if (status === "completed" || status === "automated_checks_passed" || status === "verified_by_authorized_reviewer") {
    return "default";
  }
  if (status === "failed" || status === "rejected" || status === "quarantined" || status === "mismatch_detected") {
    return "destructive";
  }
  return "secondary";
}

export function DocumentsPage() {
  const qc = useQueryClient();
  const [selectedCategory, setSelectedCategory] = useState<DocumentCategory>("policy_pdf");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [activeDocId, setActiveDocId] = useState<string | null>(null);
  const [previewInfo, setPreviewInfo] = useState<{ url: string; contentType: string; filename: string } | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const docsQuery = useQuery({
    queryKey: ["customer-documents"],
    queryFn: () => apiRequest<DocumentListResponse>("/customer/documents?page=1&page_size=50"),
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      const hasPending = items.some((d) => d.processing_status === "queued" || d.processing_status === "processing");
      return hasPending ? 3000 : false;
    },
  });

  const extractedQuery = useQuery({
    queryKey: ["document-extracted", activeDocId],
    enabled: Boolean(activeDocId),
    queryFn: () => apiRequest<DocumentExtractedData>(`/customer/documents/${activeDocId}/extracted-data`),
  });

  const verificationQuery = useQuery({
    queryKey: ["document-verification", activeDocId],
    enabled: Boolean(activeDocId),
    queryFn: () => apiRequest<DocumentVerificationStatus>(`/customer/documents/${activeDocId}/verification-status`),
  });

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      setUploadError(null);
      setActionMsg(null);
      const init = await apiRequest<{
        document_id: string;
        upload_url: string;
        required_headers: Record<string, string>;
      }>("/customer/documents/upload-url", {
        method: "POST",
        body: JSON.stringify({
          document_type: selectedCategory,
          filename: file.name,
          mime_type: file.type || "application/pdf",
          file_size_bytes: file.size,
        }),
      });

      const putRes = await fetch(init.upload_url, {
        method: "PUT",
        headers: { "Content-Type": file.type || "application/pdf", ...init.required_headers },
        body: file,
      });
      if (!putRes.ok) {
        throw new Error("File transfer to private quarantine storage failed.");
      }

      return apiRequest<{ document: DocumentSummary }>(`/customer/documents/${init.document_id}/upload-complete`, {
        method: "POST",
        body: JSON.stringify({ language: "en" }),
      });
    },
    onSuccess: (res) => {
      setSelectedFile(null);
      setActiveDocId(res.document.id);
      setActionMsg("Document uploaded securely and queued for OCR & consistency verification.");
      void qc.invalidateQueries({ queryKey: ["customer-documents"] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Document upload failed.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (docId: string) => apiRequest<void>(`/customer/documents/${docId}`, { method: "DELETE" }),
    onSuccess: () => {
      setActionMsg("Document removed.");
      void qc.invalidateQueries({ queryKey: ["customer-documents"] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Unable to delete document.");
    },
  });

  const openSigned = async (docId: string, mode: "preview" | "download") => {
    setUploadError(null);
    try {
      const res = await apiRequest<{ url: string; content_type: string; original_filename: string }>(
        `/customer/documents/${docId}/${mode}`,
      );
      if (mode === "preview") {
        setPreviewInfo({ url: res.url, contentType: res.content_type, filename: res.original_filename });
      } else {
        window.open(res.url, "_blank", "noopener,noreferrer");
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Unable to access signed document URL.");
    }
  };

  return (
    <AppShell title="Document Vault & OCR Intelligence">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Documents & OCR Verification</h1>
            <p className="text-sm text-muted-foreground">
              Upload policies, RC books, repair estimates, and claim evidence. Files are stored privately and processed asynchronously.
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => void docsQuery.refetch()}>
            <RefreshCw className="mr-1.5 h-4 w-4" /> Refresh Status
          </Button>
        </div>

        {uploadError && (
          <Alert variant="destructive">
            <AlertTriangle className="h-4 w-4" />
            <AlertTitle>Document Action Error</AlertTitle>
            <AlertDescription>{uploadError}</AlertDescription>
          </Alert>
        )}

        {actionMsg && (
          <Alert>
            <CheckCircle2 className="h-4 w-4" />
            <AlertDescription>{actionMsg}</AlertDescription>
          </Alert>
        )}

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Upload className="h-4 w-4 text-primary" /> Upload Document for OCR & Verification
            </CardTitle>
            <CardDescription>
              Supported formats: PDF, JPEG, PNG, WebP (up to 10 MB). Encrypted PDFs and spoofed file types are rejected.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label htmlFor="doc-category">Document Category</Label>
              <select
                id="doc-category"
                aria-label="Document Category"
                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value as DocumentCategory)}
              >
                {CATEGORY_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="doc-file">Select File</Label>
              <Input
                id="doc-file"
                type="file"
                accept=".pdf,.jpg,.jpeg,.png,.webp"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              />
            </div>
            <div className="flex items-end">
              <Button
                className="w-full"
                disabled={!selectedFile || uploadMutation.isPending}
                onClick={() => selectedFile && uploadMutation.mutate(selectedFile)}
              >
                {uploadMutation.isPending ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Uploading...
                  </>
                ) : (
                  <>
                    <Upload className="mr-2 h-4 w-4" /> Upload & Process
                  </>
                )}
              </Button>
            </div>
          </CardContent>
        </Card>

        {docsQuery.isLoading ? (
          <LoadingSkeleton />
        ) : docsQuery.isError ? (
          <SectionErrorState message="Unable to load your documents." onRetry={() => void docsQuery.refetch()} />
        ) : (docsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No documents uploaded yet"
            description="Upload a policy PDF, RC copy, or repair estimate above to start OCR extraction and verification."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-5">
            <div className="space-y-3 lg:col-span-3">
              {docsQuery.data?.items.map((doc) => (
                <Card
                  key={doc.id}
                  className={activeDocId === doc.id ? "border-primary ring-1 ring-primary" : ""}
                >
                  <CardContent className="p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <FileText className="h-4 w-4 text-primary" />
                          <span className="font-medium">{doc.original_filename}</span>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          Category: {doc.document_type.replaceAll("_", " ")} · {(doc.file_size / 1024).toFixed(1)} KB ·{" "}
                          {formatShortDate(doc.created_at)}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant={statusBadgeVariant(doc.processing_status)}>
                          OCR: {doc.processing_status.replaceAll("_", " ")}
                        </Badge>
                        <Badge variant={statusBadgeVariant(doc.verification_status)}>
                          {doc.verification_status.replaceAll("_", " ")}
                        </Badge>
                      </div>
                    </div>

                    {doc.classification_mismatch && (
                      <div className="mt-2 flex items-center gap-1.5 rounded bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
                        <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                        <span>
                          Automated check detected "{doc.predicted_document_type?.replaceAll("_", " ")}" instead of "
                          {doc.document_type.replaceAll("_", " ")}". Please review or submit a correction.
                        </span>
                      </div>
                    )}

                    <div className="mt-3 flex flex-wrap gap-2">
                      <Button size="sm" variant="secondary" onClick={() => setActiveDocId(doc.id)}>
                        Inspect OCR & Checks
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => void openSigned(doc.id, "preview")}>
                        <Eye className="mr-1 h-3.5 w-3.5" /> Preview
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => void openSigned(doc.id, "download")}>
                        <Download className="mr-1 h-3.5 w-3.5" /> Download
                      </Button>
                      {!doc.retention_locked && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-destructive"
                          disabled={deleteMutation.isPending}
                          onClick={() => deleteMutation.mutate(doc.id)}
                        >
                          <Trash2 className="mr-1 h-3.5 w-3.5" /> Delete
                        </Button>
                      )}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>

            <div className="space-y-4 lg:col-span-2">
              {!activeDocId ? (
                <Card>
                  <CardContent className="p-6 text-center text-sm text-muted-foreground">
                    Select a document on the left to inspect extracted fields, OCR confidence, and verification checks.
                  </CardContent>
                </Card>
              ) : (
                <>
                  <Card>
                    <CardHeader>
                      <CardTitle className="text-base">Extracted Fields & OCR</CardTitle>
                      <CardDescription>
                        OCR success confirms text readability only, not document authenticity.
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3 text-sm">
                      {extractedQuery.isLoading ? (
                        <LoadingSkeleton />
                      ) : extractedQuery.data ? (
                        <>
                          <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                            <span>Provider: {extractedQuery.data.ocr_provider ?? "Pending"}</span>
                            <span>· Pages: {extractedQuery.data.page_count ?? "—"}</span>
                            {extractedQuery.data.mean_confidence !== null && (
                              <span>· Mean Conf: {(extractedQuery.data.mean_confidence * 100).toFixed(1)}%</span>
                            )}
                          </div>
                          {extractedQuery.data.fields.length === 0 ? (
                            <p className="text-xs text-muted-foreground">No structured fields extracted yet.</p>
                          ) : (
                            <div className="space-y-2">
                              {extractedQuery.data.fields.map((f) => (
                                <div key={f.id} className="flex items-center justify-between rounded border p-2">
                                  <div>
                                    <p className="text-xs font-medium capitalize">{f.field_name.replaceAll("_", " ")}</p>
                                    <p className="font-mono text-xs">{f.extracted_value ?? "—"}</p>
                                  </div>
                                  <Badge variant="outline" className="text-xs">
                                    {(f.confidence * 100).toFixed(0)}% · p.{f.page_number}
                                  </Badge>
                                </div>
                              ))}
                            </div>
                          )}
                        </>
                      ) : null}
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle className="text-base">Verification & Consistency Checks</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2 text-sm">
                      {verificationQuery.isLoading ? (
                        <LoadingSkeleton />
                      ) : verificationQuery.data?.checks.length ? (
                        verificationQuery.data.checks.map((chk) => (
                          <div key={chk.id} className="rounded border p-2.5 text-xs">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium">{chk.validation_rule}</span>
                              <Badge variant={statusBadgeVariant(chk.verification_status)}>
                                {chk.verification_status.replaceAll("_", " ")}
                              </Badge>
                            </div>
                            <p className="mt-1 text-muted-foreground">{chk.result_summary}</p>
                          </div>
                        ))
                      ) : (
                        <p className="text-xs text-muted-foreground">No verification checks recorded yet.</p>
                      )}
                    </CardContent>
                  </Card>
                </>
              )}

              {previewInfo && (
                <Card>
                  <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                    <CardTitle className="text-sm">Secure Preview: {previewInfo.filename}</CardTitle>
                    <Button size="sm" variant="ghost" onClick={() => setPreviewInfo(null)}>
                      Close
                    </Button>
                  </CardHeader>
                  <CardContent>
                    {previewInfo.contentType.startsWith("image/") ? (
                      <img
                        src={previewInfo.url}
                        alt={previewInfo.filename}
                        className="max-h-72 w-full rounded border object-contain"
                      />
                    ) : (
                      <p className="text-xs text-muted-foreground">
                        PDF signed preview ready (short-lived private URL):{" "}
                        <a
                          href={previewInfo.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-primary underline"
                        >
                          Open Private PDF
                        </a>
                      </p>
                    )}
                  </CardContent>
                </Card>
              )}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

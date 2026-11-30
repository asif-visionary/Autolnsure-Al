import React, { useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, ImagePlus, Trash2, Upload } from "lucide-react";
import { CustomerAvatar } from "@/components/CustomerAvatar";
import { Alert, AlertDescription } from "@/components/ui/alert";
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
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { apiRequest, ApiClientError } from "@/lib/api";
import { validateAvatarFileClient } from "@/lib/validators";
import type { AvatarUploadUrlResponse, CustomerProfileData } from "@/types/dashboard";

export function AvatarUploader({
  profile,
  onProfileUpdated,
}: {
  profile: CustomerProfileData;
  onProfileUpdated: (updated: CustomerProfileData) => void;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [progress, setProgress] = useState<number>(0);
  const [phase, setPhase] = useState<"idle" | "uploading" | "verifying" | "removing">("idle");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const handleFileSelected = (event: React.ChangeEvent<HTMLInputElement>) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    const file = event.target.files?.[0];
    if (!file) return;

    const clientError = validateAvatarFileClient(file);
    if (clientError) {
      setErrorMsg(clientError);
      setSelectedFile(null);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
      return;
    }

    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    setPhase("uploading");
    setProgress(20);

    try {
      const init = await apiRequest<AvatarUploadUrlResponse>("/customer/profile/avatar/upload-url", {
        method: "POST",
        body: JSON.stringify({
          filename: selectedFile.name,
          mime_type: selectedFile.type,
          file_size_bytes: selectedFile.size,
        }),
      });
      setProgress(50);

      const uploadResp = await fetch(init.upload_url, {
        method: "PUT",
        headers: init.required_headers,
        body: selectedFile,
      });
      if (!uploadResp.ok) {
        throw new Error("Could not transfer image bytes to private storage.");
      }

      setPhase("verifying");
      setProgress(80);
      const updated = await apiRequest<CustomerProfileData>("/customer/profile/avatar/complete", {
        method: "POST",
        body: JSON.stringify({ upload_id: init.upload_id }),
      });

      setProgress(100);
      setSelectedFile(null);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
      if (inputRef.current) inputRef.current.value = "";
      onProfileUpdated(updated);
      setSuccessMsg("Profile picture verified and saved securely.");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(err.message);
      } else if (err instanceof Error) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Unable to upload profile picture right now.");
      }
    } finally {
      setPhase("idle");
      setProgress(0);
    }
  };

  const handleRemove = async () => {
    setErrorMsg(null);
    setSuccessMsg(null);
    setPhase("removing");
    try {
      const updated = await apiRequest<CustomerProfileData>("/customer/profile/avatar", {
        method: "DELETE",
      });
      setSelectedFile(null);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
      if (inputRef.current) inputRef.current.value = "";
      onProfileUpdated(updated);
      setSuccessMsg("Profile picture removed.");
    } catch (err) {
      setErrorMsg(
        err instanceof ApiClientError ? err.message : "Failed to remove profile picture."
      );
    } finally {
      setPhase("idle");
    }
  };

  const busy = phase !== "idle";

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">Profile Picture</CardTitle>
        <CardDescription>
          Private storage &middot; JPEG, PNG, or WebP up to 2 MB (64px–4096px). Stored with
          short-lived signed access.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center gap-4">
          <CustomerAvatar
            name={profile.display_name || profile.first_name}
            email={profile.email}
            avatarUrl={previewUrl || profile.avatar_url}
            size="lg"
          />
          <div className="space-y-1 text-xs text-muted-foreground">
            <p className="font-medium text-foreground">
              {previewUrl
                ? "New image preview (not saved yet)"
                : profile.has_avatar
                  ? "Verified profile photo active"
                  : "Using default initials"}
            </p>
            <p>Images are scanned for valid signatures and EXIF metadata is stripped.</p>
          </div>
        </div>

        {busy && phase !== "removing" && (
          <div className="space-y-1.5" aria-live="polite">
            <Progress value={progress} aria-label="Avatar upload progress" />
            <p className="text-xs text-muted-foreground">
              {phase === "uploading" ? "Uploading encrypted image..." : "Verifying image signature..."}
            </p>
          </div>
        )}

        {errorMsg && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" aria-hidden="true" />
            <AlertDescription>{errorMsg}</AlertDescription>
          </Alert>
        )}

        {successMsg && (
          <Alert variant="success">
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            <AlertDescription>{successMsg}</AlertDescription>
          </Alert>
        )}

        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          aria-label="Select profile picture"
          className="hidden"
          onChange={handleFileSelected}
        />

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={busy}
            onClick={() => inputRef.current?.click()}
          >
            <ImagePlus className="h-4 w-4" aria-hidden="true" />
            {profile.has_avatar ? "Replace Photo" : "Select Photo"}
          </Button>

          {selectedFile && (
            <Button type="button" size="sm" disabled={busy} onClick={handleUpload}>
              <Upload className="h-4 w-4" aria-hidden="true" />
              Save Photo
            </Button>
          )}

          {profile.has_avatar && (
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button type="button" variant="destructive" size="sm" disabled={busy}>
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  Remove
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Remove profile picture?</AlertDialogTitle>
                  <AlertDialogDescription>
                    Your uploaded photo will be permanently deleted from private storage and replaced
                    with your initials.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Cancel</AlertDialogCancel>
                  <AlertDialogAction onClick={handleRemove}>Remove Picture</AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

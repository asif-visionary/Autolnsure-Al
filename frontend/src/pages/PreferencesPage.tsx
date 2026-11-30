import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Accessibility, CheckCircle2, Languages } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { apiRequest } from "@/lib/api";
import type { CustomerSettingsPayload } from "@/types/phase9";

function applyAccessibilityToDom(settings: CustomerSettingsPayload) {
  const root = document.documentElement;
  root.lang = settings.preferred_language;
  root.dataset.textSize = settings.text_size;
  root.classList.toggle("high-contrast", settings.high_contrast);
  root.classList.toggle("reduced-motion", settings.reduced_motion);
}

export function PreferencesPage() {
  const queryClient = useQueryClient();
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const settingsQuery = useQuery({
    queryKey: ["phase9-customer-settings"],
    queryFn: () => apiRequest<CustomerSettingsPayload>("/customer/settings"),
  });

  useEffect(() => {
    if (settingsQuery.data) {
      applyAccessibilityToDom(settingsQuery.data);
    }
  }, [settingsQuery.data]);

  const updateMutation = useMutation({
    mutationFn: (patch: Partial<CustomerSettingsPayload>) =>
      apiRequest<CustomerSettingsPayload>("/customer/settings", {
        method: "PATCH",
        body: JSON.stringify(patch),
      }),
    onSuccess: (updated) => {
      applyAccessibilityToDom(updated);
      setSavedNotice("Language and accessibility preferences saved.");
      void queryClient.invalidateQueries({ queryKey: ["phase9-customer-settings"] });
    },
  });

  const data = settingsQuery.data;

  return (
    <AppShell title="Language & Accessibility Preferences">
      <div className="space-y-6 max-w-3xl">
        {savedNotice && (
          <Alert>
            <CheckCircle2 className="h-4 w-4" />
            <AlertTitle>Preferences Saved</AlertTitle>
            <AlertDescription>{savedNotice}</AlertDescription>
          </Alert>
        )}

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Languages className="h-5 w-5" />
              Language & Regional Display
            </CardTitle>
            <CardDescription>
              Choose your preferred language and date display format across AutoInsure AI.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap gap-3">
              <Button
                variant={data?.preferred_language === "en" ? "default" : "outline"}
                onClick={() => updateMutation.mutate({ preferred_language: "en" })}
              >
                English (en)
              </Button>
              <Button
                variant={data?.preferred_language === "ta" ? "default" : "outline"}
                onClick={() => updateMutation.mutate({ preferred_language: "ta" })}
              >
                தமிழ் — Tamil (ta)
              </Button>
            </div>
            <div className="flex flex-wrap gap-3">
              <Button
                size="sm"
                variant={data?.date_format === "DD/MM/YYYY" ? "default" : "outline"}
                onClick={() => updateMutation.mutate({ date_format: "DD/MM/YYYY" })}
              >
                DD/MM/YYYY
              </Button>
              <Button
                size="sm"
                variant={data?.date_format === "YYYY-MM-DD" ? "default" : "outline"}
                onClick={() => updateMutation.mutate({ date_format: "YYYY-MM-DD" })}
              >
                YYYY-MM-DD
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Accessibility className="h-5 w-5" />
              Accessibility Controls
            </CardTitle>
            <CardDescription>
              Adjust text sizing, contrast, motion reduction, and screen-reader hints.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label className="text-sm font-medium">Text Size</Label>
              <div className="flex flex-wrap gap-2">
                {(["standard", "large", "extra_large"] as const).map((sz) => (
                  <Button
                    key={sz}
                    size="sm"
                    variant={data?.text_size === sz ? "default" : "outline"}
                    onClick={() => updateMutation.mutate({ text_size: sz })}
                  >
                    {sz.replace("_", " ")}
                  </Button>
                ))}
              </div>
            </div>

            {data && (
              <div className="space-y-3 border-t pt-4">
                <div className="flex items-center gap-2">
                  <Checkbox
                    id="high_contrast"
                    checked={data.high_contrast}
                    onCheckedChange={(checked) =>
                      updateMutation.mutate({ high_contrast: Boolean(checked) })
                    }
                  />
                  <Label htmlFor="high_contrast">High Contrast Mode</Label>
                </div>
                <div className="flex items-center gap-2">
                  <Checkbox
                    id="reduced_motion"
                    checked={data.reduced_motion}
                    onCheckedChange={(checked) =>
                      updateMutation.mutate({ reduced_motion: Boolean(checked) })
                    }
                  />
                  <Label htmlFor="reduced_motion">Reduce Motion & Animations</Label>
                </div>
                <div className="flex items-center gap-2">
                  <Checkbox
                    id="screen_reader_hints"
                    checked={data.screen_reader_hints}
                    onCheckedChange={(checked) =>
                      updateMutation.mutate({ screen_reader_hints: Boolean(checked) })
                    }
                  />
                  <Label htmlFor="screen_reader_hints">Enhanced Screen-Reader Hints</Label>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}

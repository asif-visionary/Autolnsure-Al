import { Link } from "react-router-dom";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import type { ProfileCompletionSummary } from "@/types/dashboard";

export function ProfileCompletionCard({
  completion,
  showCta = true,
}: {
  completion: ProfileCompletionSummary;
  showCta?: boolean;
}) {
  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="text-base">Profile Completeness</CardTitle>
          <Badge variant={completion.is_complete ? "success" : "warning"}>
            {completion.percentage}%
          </Badge>
        </div>
        <CardDescription>
          {completion.completed_count} of {completion.total_required_count} mandatory verification
          and contact fields completed (optional fields like date of birth and avatar do not count
          against completion).
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <Progress
          value={completion.percentage}
          aria-label={`Profile completeness ${completion.percentage} percent`}
        />

        {completion.is_complete ? (
          <div className="flex items-center gap-2 rounded-md border border-emerald-300/60 bg-emerald-50/70 p-3 text-xs text-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-200">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            All required contact, address, and verification fields are complete.
          </div>
        ) : (
          <ul className="space-y-2 text-xs">
            {completion.missing_fields.slice(0, 4).map((item) => (
              <li
                key={item.field}
                className="flex items-start gap-2 rounded-md border bg-muted/30 p-2.5"
              >
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" aria-hidden="true" />
                <div>
                  <p className="font-medium text-foreground">{item.label}</p>
                  <p className="text-muted-foreground">{item.reason}</p>
                </div>
              </li>
            ))}
            {completion.missing_fields.length > 4 && (
              <li className="text-muted-foreground">
                +{completion.missing_fields.length - 4} more required field(s) remaining.
              </li>
            )}
          </ul>
        )}

        {showCta && !completion.is_complete && (
          <Button asChild size="sm" className="w-full">
            <Link to="/profile">Complete Required Fields</Link>
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

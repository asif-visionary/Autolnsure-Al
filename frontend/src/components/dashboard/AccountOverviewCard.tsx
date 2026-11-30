import { Link } from "react-router-dom";
import { Calendar, CheckCircle2, Clock, Mail, Phone, ShieldCheck, User } from "lucide-react";
import { CustomerAvatar } from "@/components/CustomerAvatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { AccountOverviewSummary } from "@/types/dashboard";

export function AccountOverviewCard({ overview }: { overview: AccountOverviewSummary }) {
  const createdFormatted = new Date(overview.account_created_at).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <CustomerAvatar
              name={overview.display_name || overview.first_name}
              email={overview.email}
              avatarUrl={overview.avatar_url}
              size="md"
            />
            <div>
              <CardTitle className="text-base">Account Overview</CardTitle>
              <CardDescription className="truncate">
                {overview.display_name || overview.email || "Registered Customer"}
              </CardDescription>
            </div>
          </div>
          <Button asChild size="sm" variant="outline">
            <Link to="/profile">Edit Profile</Link>
          </Button>
        </div>
      </CardHeader>
      <CardContent className="grid gap-3 text-xs sm:grid-cols-2">
        <div className="flex items-center justify-between rounded-md border bg-muted/30 px-3 py-2">
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <Mail className="h-3.5 w-3.5" aria-hidden="true" />
            Email
          </span>
          <Badge variant={overview.email_verification_status === "verified" ? "success" : "warning"}>
            {overview.email_verification_status === "verified" ? "Verified" : "Pending"}
          </Badge>
        </div>

        <div className="flex items-center justify-between rounded-md border bg-muted/30 px-3 py-2">
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <Phone className="h-3.5 w-3.5" aria-hidden="true" />
            Mobile
          </span>
          <Badge variant={overview.phone_verification_status === "verified" ? "success" : "warning"}>
            {overview.phone_verification_status === "verified" ? "Verified" : "Pending"}
          </Badge>
        </div>

        <div className="flex items-center justify-between rounded-md border bg-muted/30 px-3 py-2">
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <User className="h-3.5 w-3.5" aria-hidden="true" />
            Onboarding
          </span>
          <Badge variant={overview.onboarding_completed ? "success" : "info"}>
            {overview.onboarding_completed ? (
              <span className="flex items-center gap-1">
                <CheckCircle2 className="h-3 w-3" aria-hidden="true" /> Complete
              </span>
            ) : (
              <span className="flex items-center gap-1">
                <Clock className="h-3 w-3" aria-hidden="true" /> Step {overview.onboarding_step}/5
              </span>
            )}
          </Badge>
        </div>

        <div className="flex items-center justify-between rounded-md border bg-muted/30 px-3 py-2">
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
            Member Since
          </span>
          <span className="font-medium text-foreground">{createdFormatted}</span>
        </div>

        {!overview.onboarding_completed && (
          <div className="sm:col-span-2 flex items-center justify-between rounded-md border border-amber-300/60 bg-amber-50/70 px-3 py-2 dark:bg-amber-950/30">
            <span className="flex items-center gap-1.5 text-amber-900 dark:text-amber-200">
              <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              Complete your onboarding checklist to unlock all features.
            </span>
            <Link to="/onboarding" className="font-semibold underline text-primary">
              Resume
            </Link>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

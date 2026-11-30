import { Link } from "react-router-dom";
import { AppShell } from "@/components/AppShell";
import { PhoneVerificationCard } from "@/components/PhoneVerificationCard";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function VerifyPhonePage() {
  return (
    <AppShell title="Mobile Number Verification">
      <div className="mx-auto max-w-xl space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>Verify your mobile number</CardTitle>
            <CardDescription>
              Confirm ownership of your mobile number via one-time SMS verification.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <PhoneVerificationCard />
            <div className="flex justify-end">
              <Button asChild variant="outline">
                <Link to="/settings/security">Back to Security Settings</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}

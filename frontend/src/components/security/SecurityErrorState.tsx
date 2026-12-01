import { ShieldAlert } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

export function SecurityErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <Alert variant="destructive" role="alert">
      <ShieldAlert className="h-4 w-4" />
      <AlertDescription className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span>{message}</span>
        {onRetry ? (
          <Button type="button" size="sm" variant="outline" onClick={onRetry}>
            Retry verification
          </Button>
        ) : null}
      </AlertDescription>
    </Alert>
  );
}

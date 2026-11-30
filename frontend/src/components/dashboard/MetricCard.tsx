import React from "react";
import { AlertCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface MetricCardProps {
  title: string;
  value: number | null | undefined;
  subtitle: string;
  icon: React.ComponentType<{ className?: string }>;
  unavailable?: boolean;
  tone?: "default" | "warning" | "info";
}

export function MetricCard({
  title,
  value,
  subtitle,
  icon: Icon,
  unavailable = false,
  tone = "default",
}: MetricCardProps) {
  const iconTone =
    tone === "warning"
      ? "text-amber-600"
      : tone === "info"
        ? "text-blue-600 dark:text-blue-400"
        : "text-primary";

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">{title}</CardTitle>
        <Icon className={`h-4 w-4 ${iconTone}`} aria-hidden="true" />
      </CardHeader>
      <CardContent>
        {unavailable || value === null || value === undefined ? (
          <div className="flex items-center gap-1.5 text-sm font-medium text-destructive">
            <AlertCircle className="h-4 w-4" aria-hidden="true" />
            <span>Unavailable</span>
          </div>
        ) : (
          <div className="font-mono text-2xl font-bold tabular-nums">{value}</div>
        )}
        <p className="mt-1 text-xs text-muted-foreground">{subtitle}</p>
      </CardContent>
    </Card>
  );
}

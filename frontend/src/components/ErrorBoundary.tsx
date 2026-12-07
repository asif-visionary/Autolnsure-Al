import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { reportClientTelemetry } from "@/lib/telemetry";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Unhandled UI render error:", error.message, info.componentStack);
    reportClientTelemetry({
      event_type: "js_error",
      route: typeof window !== "undefined" ? window.location.pathname : "/",
      error_code: "REACT_ERROR_BOUNDARY",
      message: error.message,
    });
  }

  private handleReload = () => {
    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      return (
        <main
          role="alert"
          className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background px-6 text-center"
        >
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
            <AlertTriangle className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="text-xl font-bold tracking-tight">Something went wrong</h1>
          <p className="max-w-md text-sm text-muted-foreground">
            An unexpected rendering error occurred. Reload the page to continue safely.
          </p>
          <Button type="button" onClick={this.handleReload}>
            <RefreshCw className="mr-2 h-4 w-4" aria-hidden="true" />
            Reload Page
          </Button>
        </main>
      );
    }
    return this.props.children;
  }
}

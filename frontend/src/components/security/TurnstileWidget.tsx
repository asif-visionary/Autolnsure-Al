import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { Turnstile, type TurnstileInstance } from "@marsidev/react-turnstile";
import { SecurityErrorState } from "@/components/security/SecurityErrorState";
import { getTurnstileSiteKey, isTurnstileEnabled } from "@/services/security/turnstileService";

export interface TurnstileWidgetHandle {
  reset: () => void;
}

export interface TurnstileWidgetProps {
  action?: string;
  onTokenChange: (token: string | null) => void;
}

export const TurnstileWidget = forwardRef<TurnstileWidgetHandle, TurnstileWidgetProps>(
  function TurnstileWidget({ action, onTokenChange }, ref) {
    const turnstileRef = useRef<TurnstileInstance | null>(null);
    const [mounted, setMounted] = useState(false);
    const [widgetReady, setWidgetReady] = useState(false);
    const [widgetError, setWidgetError] = useState<string | null>(null);
    const [widgetInstanceKey, setWidgetInstanceKey] = useState(0);

    const enabled = isTurnstileEnabled();
    const siteKey = getTurnstileSiteKey();

    useEffect(() => {
      setMounted(true);
      return () => {
        setMounted(false);
      };
    }, []);

    const turnstileOptions = useMemo(
      () => ({
        theme: "auto" as const,
        action,
        size: "normal" as const,
        retry: "never" as const,
      }),
      [action]
    );

    useImperativeHandle(
      ref,
      () => ({
        reset: () => {
          onTokenChange(null);
          setWidgetError(null);
          if (turnstileRef.current) {
            turnstileRef.current.reset();
          } else {
            setWidgetReady(false);
            setWidgetInstanceKey((k) => k + 1);
          }
        },
      }),
      [onTokenChange]
    );

    if (!enabled || !mounted) {
      return null;
    }

    return (
      <div className="space-y-2">
        <div className="max-w-full overflow-x-auto">
          <Turnstile
            key={widgetInstanceKey}
            ref={turnstileRef}
            siteKey={siteKey}
            options={turnstileOptions}
            onWidgetLoad={() => {
              setWidgetReady(true);
              setWidgetError(null);
            }}
            onSuccess={(token) => {
              setWidgetReady(true);
              setWidgetError(null);
              onTokenChange(token);
            }}
            onExpire={() => {
              onTokenChange(null);
              setWidgetError("Security check expired. Please complete the verification again.");
            }}
            onError={(errorCode) => {
              setWidgetReady(true);
              onTokenChange(null);
              const codeStr = errorCode ? String(errorCode) : "network_or_script";
              console.warn("Cloudflare Turnstile error:", codeStr);
              if (codeStr === "110200") {
                setWidgetError(
                  "This domain is not authorized for the Turnstile widget (110200). Add this hostname in Cloudflare Turnstile settings and retry."
                );
              } else {
                setWidgetError(
                  `Security verification could not load (${codeStr}). Check your connection or browser extensions and retry.`
                );
              }
            }}
          />
        </div>
        {!widgetReady && !widgetError && (
          <p className="text-xs text-muted-foreground">Loading security verification...</p>
        )}
        {widgetError && (
          <SecurityErrorState
            message={widgetError}
            onRetry={() => {
              setWidgetError(null);
              setWidgetReady(false);
              onTokenChange(null);
              setWidgetInstanceKey((k) => k + 1);
            }}
          />
        )}
      </div>
    );
  }
);

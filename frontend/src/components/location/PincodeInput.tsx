import { useEffect, useState } from "react";
import { Loader2, MapPin, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import type { PincodeLookupResponse, PostOfficeInfo } from "@/types/location";

export interface PincodeResolvedPayload {
  pincode: string;
  state: string | null;
  district: string | null;
  office: PostOfficeInfo | null;
}

export function PincodeInput({
  id = "pincode",
  label = "PIN / Postal code",
  value,
  onChange,
  onResolved,
  required = false,
  compact = false,
}: {
  id?: string;
  label?: string;
  value: string;
  onChange: (value: string) => void;
  onResolved?: (resolved: PincodeResolvedPayload) => void;
  required?: boolean;
  compact?: boolean;
}) {
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<PincodeLookupResponse | null>(null);
  const [selectedOffice, setSelectedOffice] = useState<string>("");
  const [lastFetchedPin, setLastFetchedPin] = useState<string>("");

  const runLookup = async (pinToLookup: string) => {
    const cleaned = pinToLookup.trim();
    if (!/^\d{6}$/.test(cleaned)) {
      setErrorMsg("Enter a valid 6-digit Indian PIN code (manual entry always allowed).");
      setResult(null);
      return;
    }
    if (cleaned === lastFetchedPin && result) return;

    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await apiRequest<PincodeLookupResponse>(`/location/pincodes/${cleaned}`);
      setResult(data);
      setLastFetchedPin(cleaned);
      const firstOffice = data.offices[0] ?? null;
      setSelectedOffice(firstOffice?.name ?? "");
      onResolved?.({
        pincode: data.pincode,
        state: data.state,
        district: data.district,
        office: firstOffice,
      });
    } catch (err) {
      setResult(null);
      if (err instanceof ApiClientError && err.status === 404) {
        setErrorMsg(`No postal records found for PIN ${cleaned}. You can still enter address manually.`);
      } else {
        setErrorMsg("PIN lookup unavailable right now. Please enter state and city manually.");
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const cleaned = value.trim();
    if (/^\d{6}$/.test(cleaned) && cleaned !== lastFetchedPin) {
      void runLookup(cleaned);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);

  const handleOfficeChange = (officeName: string) => {
    setSelectedOffice(officeName);
    if (!result) return;
    const match = result.offices.find((o) => o.name === officeName) ?? null;
    onResolved?.({
      pincode: result.pincode,
      state: result.state,
      district: result.district,
      office: match,
    });
  };

  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required ? " *" : ""}
      </Label>
      <div className="flex gap-2">
        <Input
          id={id}
          inputMode="numeric"
          maxLength={6}
          placeholder="e.g. 110001"
          value={value}
          onChange={(e) => {
            const next = e.target.value;
            onChange(next);
            if (!/^\d{6}$/.test(next.trim())) {
              setResult(null);
              if (next.trim().length > 0 && /[^\d]/.test(next.trim())) {
                setErrorMsg("PIN code must contain 6 numeric digits.");
              } else {
                setErrorMsg(null);
              }
            }
          }}
        />
        <Button
          type="button"
          variant="outline"
          size="icon"
          aria-label="Lookup PIN code"
          disabled={loading}
          onClick={() => void runLookup(value)}
        >
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
        </Button>
      </div>

      {errorMsg && (
        <p role="status" className="text-xs text-amber-700 dark:text-amber-400">
          {errorMsg}
        </p>
      )}

      {result && !compact && (
        <div className="rounded-md border bg-muted/30 p-2.5 text-xs space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-1">
            <span className="font-medium flex items-center gap-1">
              <MapPin className="h-3 w-3 text-primary" />
              {result.district ?? "District unavailable"}, {result.state ?? "State unavailable"}
            </span>
            <span className="text-[11px] text-muted-foreground">
              Source: {result.source.name} ({result.source.licence})
            </span>
          </div>

          {result.offices.length > 0 ? (
            <div className="space-y-1">
              <Label htmlFor={`${id}-office`} className="text-[11px]">
                Post Office ({result.offices.length} available)
              </Label>
              <select
                id={`${id}-office`}
                className="w-full rounded border bg-background px-2 py-1 text-xs"
                value={selectedOffice}
                onChange={(e) => handleOfficeChange(e.target.value)}
              >
                {result.offices.map((o) => (
                  <option key={o.name} value={o.name}>
                    {o.name}
                    {o.type ? ` (${o.type})` : ""}
                    {o.delivery_status ? ` - ${o.delivery_status}` : ""}
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <p className="text-muted-foreground">No post offices listed for this PIN code.</p>
          )}
        </div>
      )}
    </div>
  );
}

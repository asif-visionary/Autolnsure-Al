import { AlertTriangle, Check, Copy, PhoneCall, Truck } from "lucide-react";
import { useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type {
  EmergencyContactItem,
  RoadsideRequestItem,
  RoadsideServiceCatalogItem,
  RoadsideServiceEvent,
} from "@/types/services";

export function RoadsideServiceCard({
  service,
  selected,
  onSelect,
}: {
  service: RoadsideServiceCatalogItem;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <Card
      className={selected ? "border-primary bg-primary/5" : "cursor-pointer hover:border-primary/50"}
      onClick={onSelect}
    >
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-sm">
            <Truck className="h-4 w-4 text-primary" />
            {service.display_name}
          </CardTitle>
          <Badge variant={service.live_dispatch_available ? "default" : "outline"}>
            {service.live_dispatch_available ? "Live Dispatch" : "Ops Queue"}
          </Badge>
        </div>
        <CardDescription className="text-xs">{service.description}</CardDescription>
      </CardHeader>
    </Card>
  );
}

export function AssistanceRequestForm({
  vehicles,
  policies,
  assistanceType,
  onSubmit,
  isSubmitting,
}: {
  vehicles: Array<{ id: string; label: string }>;
  policies: Array<{ id: string; label: string; vehicle_id: string }>;
  assistanceType: "towing" | "battery" | "minor_repair";
  onSubmit: (payload: {
    vehicle_id: string;
    policy_id: string | null;
    assistance_type: "towing" | "battery" | "minor_repair";
    location_address: string;
    latitude_approx: number | null;
    longitude_approx: number | null;
    contact_phone: string;
    issue_description: string;
    obstructing_traffic: boolean;
  }) => void;
  isSubmitting: boolean;
}) {
  const [vehicleId, setVehicleId] = useState(vehicles[0]?.id ?? "");
  const [policyId, setPolicyId] = useState("");
  const [locationAddress, setLocationAddress] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [issueDescription, setIssueDescription] = useState("");
  const [obstructingTraffic, setObstructingTraffic] = useState(false);
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [locNotice, setLocNotice] = useState<string | null>(null);

  const handleGetLocation = () => {
    if (!navigator.geolocation) {
      setLocNotice("Browser geolocation unavailable. Please enter your address manually.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude });
        setLocNotice("Approximate coordinates attached.");
      },
      () => {
        setLocNotice("Location permission denied. Manual address entry works normally.");
      }
    );
  };

  return (
    <form
      className="space-y-3 rounded-lg border bg-card p-4"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit({
          vehicle_id: vehicleId,
          policy_id: policyId || null,
          assistance_type: assistanceType,
          location_address: locationAddress,
          latitude_approx: coords?.lat ?? null,
          longitude_approx: coords?.lon ?? null,
          contact_phone: contactPhone,
          issue_description: issueDescription,
          obstructing_traffic: obstructingTraffic,
        });
      }}
    >
      <div className="grid gap-3 md:grid-cols-2">
        <div className="space-y-1">
          <label className="text-xs font-medium" htmlFor="rsa-vehicle">
            Registered Vehicle
          </label>
          <select
            id="rsa-vehicle"
            className="h-9 w-full rounded-md border bg-background px-3 text-xs"
            value={vehicleId}
            onChange={(e) => setVehicleId(e.target.value)}
            required
          >
            {vehicles.length === 0 ? <option value="">No registered vehicles</option> : null}
            {vehicles.map((v) => (
              <option key={v.id} value={v.id}>
                {v.label}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label className="text-xs font-medium" htmlFor="rsa-policy">
            Policy (Optional, checks RSA add-on eligibility)
          </label>
          <select
            id="rsa-policy"
            className="h-9 w-full rounded-md border bg-background px-3 text-xs"
            value={policyId}
            onChange={(e) => setPolicyId(e.target.value)}
          >
            <option value="">No policy selected</option>
            {policies
              .filter((p) => !vehicleId || p.vehicle_id === vehicleId)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
          </select>
        </div>
      </div>

      <div className="space-y-1">
        <div className="flex items-center justify-between">
          <label className="text-xs font-medium" htmlFor="rsa-location">
            Current Location / Landmark
          </label>
          <Button type="button" size="sm" variant="ghost" onClick={handleGetLocation}>
            Attach GPS (Optional)
          </Button>
        </div>
        <Input
          id="rsa-location"
          placeholder="Enter highway, street, or landmark..."
          value={locationAddress}
          onChange={(e) => setLocationAddress(e.target.value)}
          required
          minLength={5}
        />
        {locNotice ? <p className="text-[11px] text-muted-foreground">{locNotice}</p> : null}
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <div className="space-y-1">
          <label className="text-xs font-medium" htmlFor="rsa-phone">
            Contact Phone
          </label>
          <Input
            id="rsa-phone"
            placeholder="+919876543210"
            value={contactPhone}
            onChange={(e) => setContactPhone(e.target.value)}
            required
            minLength={6}
          />
        </div>
        <label className="flex items-center gap-2 pt-5 text-xs">
          <input
            type="checkbox"
            checked={obstructingTraffic}
            onChange={(e) => setObstructingTraffic(e.target.checked)}
          />
          Vehicle is obstructing traffic
        </label>
      </div>

      <div className="space-y-1">
        <label className="text-xs font-medium" htmlFor="rsa-issue">
          Issue Description
        </label>
        <textarea
          id="rsa-issue"
          className="min-h-[72px] w-full rounded-md border bg-background p-2 text-xs"
          placeholder="Describe what happened (e.g. engine stalled, battery dead, flat rear tyre)..."
          value={issueDescription}
          onChange={(e) => setIssueDescription(e.target.value)}
          required
          minLength={5}
        />
      </div>

      <Button type="submit" disabled={isSubmitting || vehicles.length === 0}>
        {isSubmitting ? "Submitting Request..." : "Submit Assistance Request"}
      </Button>
    </form>
  );
}

export function AssistanceTrackingCard({
  request,
  onCancel,
  isCancelling,
}: {
  request: RoadsideRequestItem;
  onCancel?: (id: string) => void;
  isCancelling?: boolean;
}) {
  const cancellable = [
    "draft",
    "submitted",
    "eligibility_check",
    "pending_dispatch",
    "provider_assigned",
    "accepted",
  ].includes(request.request_status);

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-sm">{request.public_request_reference}</CardTitle>
          <Badge variant="outline" className="capitalize">
            {request.request_status.replaceAll("_", " ")}
          </Badge>
        </div>
        <CardDescription className="text-xs capitalize">
          {request.assistance_type.replaceAll("_", " ")} · Eligibility:{" "}
          {request.coverage_eligibility_status.replaceAll("_", " ")}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2 text-xs">
        <p className="text-muted-foreground">{request.location_address}</p>
        {request.eligibility_explanation ? (
          <p className="rounded bg-muted/40 p-2 text-muted-foreground">
            {request.eligibility_explanation}
          </p>
        ) : null}
        {request.assignment ? (
          <div className="rounded border p-2">
            <p className="font-medium">Provider: {request.assignment.provider_name}</p>
            {request.assignment.estimated_arrival_at ? (
              <p>
                Provider ETA:{" "}
                {new Date(request.assignment.estimated_arrival_at).toLocaleTimeString("en-IN")}
              </p>
            ) : (
              <p className="text-muted-foreground">ETA not yet provided by dispatch partner.</p>
            )}
          </div>
        ) : null}
        {cancellable && onCancel ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isCancelling}
            onClick={() => onCancel(request.id)}
          >
            Cancel Request
          </Button>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function AssistanceTimeline({ events }: { events: RoadsideServiceEvent[] }) {
  return (
    <ol className="space-y-2 border-l-2 border-border pl-4 text-xs">
      {events.map((e) => (
        <li key={e.id} className="space-y-0.5">
          <p className="font-semibold capitalize">{e.event_type.replaceAll("_", " ")}</p>
          <p className="text-muted-foreground">{e.description}</p>
          <p className="text-[11px] text-muted-foreground">
            {new Date(e.created_at).toLocaleString("en-IN")} · {e.source}
          </p>
        </li>
      ))}
    </ol>
  );
}

export function EmergencyContactCard({
  disclaimer,
  contacts,
}: {
  disclaimer: string;
  contacts: EmergencyContactItem[];
}) {
  const [copied, setCopied] = useState<string | null>(null);
  return (
    <Card className="border-amber-500/40">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-base">
          <AlertTriangle className="h-4 w-4 text-amber-600" />
          Verified Emergency & Support Contacts
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <Alert>
          <AlertTitle>Emergency Notice</AlertTitle>
          <AlertDescription className="text-xs">{disclaimer}</AlertDescription>
        </Alert>
        <div className="grid gap-2 md:grid-cols-3">
          {contacts.map((c) => (
            <div key={c.label} className="space-y-1 rounded border p-3 text-xs">
              <p className="font-semibold">{c.label}</p>
              <p className="font-mono text-sm text-primary">{c.phone}</p>
              <p className="text-[11px] text-muted-foreground">Source: {c.source}</p>
              <div className="flex gap-2 pt-1">
                {!c.phone.startsWith("Support") ? (
                  <a
                    href={`tel:${c.phone}`}
                    className="inline-flex items-center gap-1 text-primary hover:underline"
                  >
                    <PhoneCall className="h-3 w-3" /> Call
                  </a>
                ) : null}
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"
                  onClick={() => {
                    void navigator.clipboard?.writeText(c.phone);
                    setCopied(c.phone);
                    setTimeout(() => setCopied(null), 1500);
                  }}
                >
                  {copied === c.phone ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                  {copied === c.phone ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

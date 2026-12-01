import { lazy, Suspense } from "react";
import { MapPin, Phone, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { RouteLookupResponse } from "@/types/location";
import type { GarageSummary } from "@/types/services";

const LazyMapLibreMap = lazy(() =>
  import("@/components/maps/MapLibreMap").then((m) => ({ default: m.MapLibreMap }))
);

export function NetworkVerificationBadge({
  garage,
}: {
  garage: GarageSummary;
}) {
  const verifiedCashless = garage.network_affiliations.some((n) => n.cashless_verified_now);
  if (verifiedCashless) {
    return (
      <Badge className="bg-emerald-600 text-white">
        <ShieldCheck className="mr-1 h-3 w-3" />
        Cashless Verified
      </Badge>
    );
  }
  if (garage.verification_status === "business_verified" || garage.verification_status === "network_affiliated") {
    return <Badge variant="secondary">Business Verified</Badge>;
  }
  return <Badge variant="outline">Directory Listed (Non-Cashless)</Badge>;
}

export function GarageCard({
  garage,
  onSelect,
}: {
  garage: GarageSummary;
  onSelect?: (g: GarageSummary) => void;
}) {
  return (
    <Card className="transition-colors hover:border-primary/50">
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="text-base">{garage.name}</CardTitle>
            <CardDescription>
              {garage.address}, {garage.city}, {garage.state} {garage.postal_code}
            </CardDescription>
          </div>
          <NetworkVerificationBadge garage={garage} />
        </div>
      </CardHeader>
      <CardContent className="space-y-2 text-xs text-muted-foreground">
        <div className="flex flex-wrap items-center gap-3">
          {garage.distance_km !== null ? (
            <span className="flex items-center gap-1 font-medium text-foreground">
              <MapPin className="h-3.5 w-3.5 text-primary" />
              {garage.distance_km} km away
            </span>
          ) : null}
          {garage.verified_phone ? (
            <a
              href={`tel:${garage.verified_phone}`}
              className="flex items-center gap-1 text-primary hover:underline"
            >
              <Phone className="h-3.5 w-3.5" />
              {garage.verified_phone}
            </a>
          ) : (
            <span>Phone not verified</span>
          )}
        </div>
        {garage.opening_hours_text ? <p>Hours: {garage.opening_hours_text}</p> : null}
        <p className="text-[11px]">
          Source: {garage.data_source} · Verified:{" "}
          {garage.last_verified_at
            ? new Date(garage.last_verified_at).toLocaleDateString("en-IN")
            : "Not yet verified"}
        </p>
        {onSelect ? (
          <Button type="button" size="sm" variant="outline" onClick={() => onSelect(garage)}>
            View Garage & Network Details
          </Button>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function GarageSearchFilters({
  query,
  postalCode,
  cashlessOnly,
  onQueryChange,
  onPostalChange,
  onCashlessToggle,
  onUseLocation,
  onSearch,
}: {
  query: string;
  postalCode: string;
  cashlessOnly: boolean;
  onQueryChange: (v: string) => void;
  onPostalChange: (v: string) => void;
  onCashlessToggle: (v: boolean) => void;
  onUseLocation: () => void;
  onSearch: () => void;
}) {
  return (
    <div className="grid gap-3 rounded-lg border bg-card p-4 md:grid-cols-4">
      <Input
        placeholder="Search garage name or city..."
        value={query}
        onChange={(e) => onQueryChange(e.target.value)}
        aria-label="Search garage name or city"
      />
      <Input
        placeholder="PIN code (e.g. 560001)"
        value={postalCode}
        onChange={(e) => onPostalChange(e.target.value)}
        aria-label="PIN code"
      />
      <label className="flex items-center gap-2 text-xs font-medium">
        <input
          type="checkbox"
          checked={cashlessOnly}
          onChange={(e) => onCashlessToggle(e.target.checked)}
        />
        Verified Cashless Network Only
      </label>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="outline" onClick={onUseLocation}>
          Use My Location
        </Button>
        <Button type="button" size="sm" onClick={onSearch}>
          Search
        </Button>
      </div>
    </div>
  );
}

export function GarageMap({
  garages,
  mapAvailable,
  attribution,
  selectedRoute,
}: {
  garages: GarageSummary[];
  mapAvailable: boolean;
  attribution: string | null;
  selectedRoute?: RouteLookupResponse | null;
}) {
  const withCoords = garages.filter((g) => g.latitude !== null && g.longitude !== null);
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">Garage Map View</CardTitle>
        <CardDescription>
          {mapAvailable
            ? `Coordinates plotted from verified directory (${withCoords.length} geolocated garages).`
            : "Map tile provider is currently unavailable. Use the list view below."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {selectedRoute ? (
          <div className="rounded-md border border-primary/40 bg-primary/5 p-3 text-xs space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold">
                Estimated Road Route: {(selectedRoute.distance_metres / 1000).toFixed(1)} km ·{" "}
                {Math.max(1, Math.round(selectedRoute.duration_seconds / 60))} min
              </span>
              <Badge variant="outline">Routing Estimate (No Live Traffic)</Badge>
            </div>
            <p className="text-muted-foreground">
              GeoJSON LineString ({selectedRoute.geometry.coordinates.length} points) ·{" "}
              {selectedRoute.attribution}
            </p>
            {selectedRoute.instructions.length > 0 && (
              <ol className="list-decimal pl-4 space-y-0.5 text-[11px] text-muted-foreground">
                {selectedRoute.instructions.slice(0, 5).map((step, i) => (
                  <li key={i}>
                    {step.instruction} ({Math.round(step.distance_metres)} m)
                  </li>
                ))}
              </ol>
            )}
          </div>
        ) : null}

        {withCoords.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            No garages with verified coordinates match the current filter.
          </p>
        ) : (
          <div className="space-y-3">
            {mapAvailable ? (
              <Suspense
                fallback={
                  <div className="flex h-72 items-center justify-center rounded-lg border bg-muted/20 text-xs text-muted-foreground">
                    Initializing MapLibre view...
                  </div>
                }
              >
                <LazyMapLibreMap
                  markers={withCoords.map((g) => ({
                    id: g.id,
                    label: g.name,
                    description: `${g.city}${g.distance_km !== null ? ` · ${g.distance_km} km` : ""}`,
                    latitude: g.latitude as number,
                    longitude: g.longitude as number,
                  }))}
                  routeCoordinates={selectedRoute?.geometry.coordinates}
                />
              </Suspense>
            ) : null}
            <div className="grid gap-2 sm:grid-cols-2">
              {withCoords.map((g) => (
                <div key={g.id} className="rounded border bg-muted/30 p-2 text-xs">
                  <p className="font-semibold">{g.name}</p>
                  <p className="text-muted-foreground">
                    Lat {g.latitude?.toFixed(4)}, Lon {g.longitude?.toFixed(4)}
                    {g.distance_km !== null ? ` · ${g.distance_km} km` : ""}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}
        {attribution ? (
          <p className="text-[11px] text-muted-foreground">{attribution}</p>
        ) : null}
      </CardContent>
    </Card>
  );
}

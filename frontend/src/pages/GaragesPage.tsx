import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { List, Map as MapIcon } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PincodeInput } from "@/components/location/PincodeInput";
import {
  GarageCard,
  GarageMap,
  GarageSearchFilters,
} from "@/components/services/GarageComponents";
import { ServiceEmptyState, ServiceErrorState } from "@/components/services/ServiceShared";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiRequest } from "@/lib/api";
import type {
  NearbyPoiFacility,
  NearbyServicesResponse,
  RouteLookupResponse,
  RouteMatrixResponse,
} from "@/types/location";
import type { GarageSearchResponse, GarageSummary } from "@/types/services";

export function GaragesPage() {
  const [queryText, setQueryText] = useState("");
  const [postalCode, setPostalCode] = useState("");
  const [cashlessOnly, setCashlessOnly] = useState(false);
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [locNotice, setLocNotice] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<"list" | "map">("list");
  const [selectedGarage, setSelectedGarage] = useState<GarageSummary | null>(null);
  const [selectedRoute, setSelectedRoute] = useState<RouteLookupResponse | null>(null);
  const [osmRadius, setOsmRadius] = useState<number>(5000);
  const [osmCategory, setOsmCategory] = useState<string>("car_repair");
  const [osmSearchEnabled, setOsmSearchEnabled] = useState<boolean>(false);
  const [selectedOsmPoi, setSelectedOsmPoi] = useState<NearbyPoiFacility | null>(null);

  const searchQuery = useQuery({
    queryKey: ["garages-search", queryText, postalCode, cashlessOnly, coords?.lat, coords?.lon],
    queryFn: () => {
      const params = new URLSearchParams();
      if (queryText.trim()) params.set("q", queryText.trim());
      if (postalCode.trim()) params.set("postal_code", postalCode.trim());
      if (cashlessOnly) params.set("cashless_only", "true");
      if (coords) {
        params.set("latitude", String(coords.lat));
        params.set("longitude", String(coords.lon));
        return apiRequest<GarageSearchResponse>(`/customer/garages/nearby?${params.toString()}`);
      }
      return apiRequest<GarageSearchResponse>(`/customer/garages?${params.toString()}`);
    },
  });

  const handleUseLocation = () => {
    if (!navigator.geolocation) {
      setLocNotice("Browser geolocation unavailable. Use PIN code or city search instead.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude });
        setLocNotice("Using your approximate location to sort nearby garages.");
      },
      () => {
        setLocNotice(
          "Location permission denied. You can still search by PIN code, city, or garage name."
        );
      }
    );
  };

  const data = searchQuery.data;

  const matrixQuery = useQuery({
    queryKey: [
      "garages-osrm-matrix",
      coords?.lat,
      coords?.lon,
      data?.items.map((g) => g.id).join(","),
    ],
    enabled: Boolean(
      coords &&
        data?.items.some((g) => g.latitude !== null && g.longitude !== null)
    ),
    queryFn: () => {
      const destinations = (data?.items ?? [])
        .filter((g) => g.latitude !== null && g.longitude !== null)
        .slice(0, 10)
        .map((g) => ({
          garage_id: g.id,
          lon: g.longitude as number,
          lat: g.latitude as number,
        }));
      return apiRequest<RouteMatrixResponse>("/location/route-matrix", {
        method: "POST",
        body: JSON.stringify({
          origin: { lon: coords!.lon, lat: coords!.lat },
          destinations,
        }),
      });
    },
  });

  const handleSelectGarage = async (garage: GarageSummary) => {
    setSelectedGarage(garage);
    setSelectedRoute(null);
    if (coords && garage.latitude !== null && garage.longitude !== null) {
      try {
        const params = new URLSearchParams({
          origin_lon: String(coords.lon),
          origin_lat: String(coords.lat),
          dest_lon: String(garage.longitude),
          dest_lat: String(garage.latitude),
          steps: "true",
        });
        const route = await apiRequest<RouteLookupResponse>(`/location/route?${params.toString()}`);
        setSelectedRoute(route);
      } catch {
        setSelectedRoute(null);
      }
    }
  };

  const matrixById = new Map(
    (matrixQuery.data?.results ?? []).map((r) => [r.garage_id, r])
  );

  const osmLat = coords?.lat ?? 13.0827;
  const osmLon = coords?.lon ?? 80.2707;

  const osmQuery = useQuery({
    queryKey: ["overpass-nearby-services", osmLat, osmLon, osmRadius, osmCategory],
    enabled: osmSearchEnabled,
    queryFn: () =>
      apiRequest<NearbyServicesResponse>(
        `/location/nearby-services?latitude=${osmLat}&longitude=${osmLon}&radius=${osmRadius}&category=${osmCategory}&limit=20`
      ),
  });

  const handleRouteToOsmPoi = async (poi: NearbyPoiFacility) => {
    setSelectedOsmPoi(poi);
    setSelectedRoute(null);
    try {
      const params = new URLSearchParams({
        origin_lon: String(osmLon),
        origin_lat: String(osmLat),
        dest_lon: String(poi.longitude),
        dest_lat: String(poi.latitude),
        steps: "true",
      });
      const route = await apiRequest<RouteLookupResponse>(`/location/route?${params.toString()}`);
      setSelectedRoute(route);
      setViewMode("map");
    } catch {
      setSelectedRoute(null);
    }
  };

  return (
    <AppShell title="Garage Locator">
      <div className="space-y-4">
        <GarageSearchFilters
          query={queryText}
          postalCode={postalCode}
          cashlessOnly={cashlessOnly}
          onQueryChange={setQueryText}
          onPostalChange={setPostalCode}
          onCashlessToggle={setCashlessOnly}
          onUseLocation={handleUseLocation}
          onSearch={() => void searchQuery.refetch()}
        />

        <div className="max-w-sm">
          <PincodeInput
            id="garage-pincode-lookup"
            label="Postal Area Lookup (optional)"
            compact
            value={postalCode}
            onChange={setPostalCode}
            onResolved={({ district, state, office }) => {
              if (office?.latitude && office?.longitude) {
                setCoords({ lat: office.latitude, lon: office.longitude });
              }
              if (district && state) {
                setLocNotice(`Postal area: ${district}, ${state} (India Pincode API, CC BY-NC 4.0).`);
              }
            }}
          />
        </div>

        {locNotice ? (
          <Alert>
            <AlertDescription className="text-xs">{locNotice}</AlertDescription>
          </Alert>
        ) : null}

        <div className="flex items-center justify-between">
          <p className="text-xs text-muted-foreground">
            {data ? `${data.total} garage(s) found` : "Searching verified garage directory..."}
          </p>
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              variant={viewMode === "list" ? "default" : "outline"}
              onClick={() => setViewMode("list")}
            >
              <List className="mr-1 h-3.5 w-3.5" /> List
            </Button>
            <Button
              type="button"
              size="sm"
              variant={viewMode === "map" ? "default" : "outline"}
              onClick={() => setViewMode("map")}
            >
              <MapIcon className="mr-1 h-3.5 w-3.5" /> Map
            </Button>
          </div>
        </div>

        {searchQuery.isError ? (
          <ServiceErrorState message="Could not query the garage directory." />
        ) : data && !data.directory_available ? (
          <ServiceErrorState
            title="Garage Directory Unavailable"
            message={data.message || "Verified garage directory is currently unavailable."}
          />
        ) : data && data.items.length === 0 ? (
          <ServiceEmptyState
            title="No garages match your search"
            description={
              data.message ||
              "Try clearing filters or searching another PIN code. AutoInsure AI only displays verified directory records."
            }
          />
        ) : data ? (
          <>
            {viewMode === "map" ? (
              <GarageMap
                garages={data.items}
                mapAvailable={data.map_available}
                attribution={data.map_attribution}
                selectedRoute={selectedRoute}
              />
            ) : null}

            <div className="grid gap-3 md:grid-cols-2">
              {data.items.map((g) => {
                const mat = matrixById.get(g.id);
                return (
                  <div key={g.id} className="space-y-1">
                    <GarageCard garage={g} onSelect={(item) => void handleSelectGarage(item)} />
                    {mat && mat.status === "ok" && mat.distance_metres !== null && mat.duration_seconds !== null ? (
                      <p className="px-1 text-[11px] text-muted-foreground">
                        OSRM Road Estimate: {(mat.distance_metres / 1000).toFixed(1)} km ·{" "}
                        {Math.max(1, Math.round(mat.duration_seconds / 60))} min (no live traffic)
                      </p>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </>
        ) : null}

        {selectedGarage ? (
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">
                {selectedGarage.name} — Insurer Network Verification
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {selectedGarage.network_affiliations.length === 0 ? (
                <p className="text-muted-foreground">
                  No insurer cashless network affiliations recorded for this garage.
                </p>
              ) : (
                selectedGarage.network_affiliations.map((n) => (
                  <div key={n.id} className="rounded border p-2">
                    <p className="font-semibold">
                      {n.insurer_name} ({n.insurer_code}) —{" "}
                      {n.cashless_verified_now ? "Cashless Verified" : n.network_status}
                    </p>
                    <p className="text-muted-foreground">
                      Source: {n.verification_source} · Verified:{" "}
                      {new Date(n.last_verified_at).toLocaleDateString("en-IN")}
                    </p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        ) : null}

        <Card>
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-base">
                  Nearby OpenStreetMap Workshops (Unverified Directory)
                </CardTitle>
                <p className="text-xs text-muted-foreground">
                  Community-mapped facilities via Overpass API. Distinct from verified insurer cashless garages.
                </p>
              </div>
              <Badge variant="outline">OpenStreetMap (ODbL)</Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="OSM Service Category"
                className="rounded border bg-background px-2 py-1.5 text-xs"
                value={osmCategory}
                onChange={(e) => setOsmCategory(e.target.value)}
              >
                <option value="car_repair">Car Repair</option>
                <option value="motorcycle_repair">Motorcycle Repair</option>
                <option value="tyres">Tyre Shops</option>
                <option value="vehicle_inspection">Vehicle Inspection</option>
                <option value="car_parts">Car Parts</option>
              </select>
              <select
                aria-label="OSM Search Radius"
                className="rounded border bg-background px-2 py-1.5 text-xs"
                value={osmRadius}
                onChange={(e) => setOsmRadius(Number(e.target.value))}
              >
                <option value={2000}>2 km</option>
                <option value={5000}>5 km</option>
                <option value={10000}>10 km</option>
              </select>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => {
                  setOsmSearchEnabled(true);
                  void osmQuery.refetch();
                }}
              >
                Discover Nearby OSM Workshops
              </Button>
            </div>

            {osmQuery.isLoading && <p className="text-muted-foreground">Searching OpenStreetMap...</p>}
            {osmQuery.isError && (
              <p className="text-amber-700 dark:text-amber-400">
                OpenStreetMap Overpass discovery is temporarily unavailable.
              </p>
            )}
            {osmQuery.data && (
              <div className="space-y-2">
                {osmQuery.data.warnings.map((w, i) => (
                  <p key={i} className="text-[11px] text-amber-700 dark:text-amber-400">
                    {w}
                  </p>
                ))}
                <div className="grid gap-2 md:grid-cols-2">
                  {osmQuery.data.items.map((poi) => (
                    <div key={`${poi.osm_type}-${poi.osm_id}`} className="rounded border p-2.5 space-y-1">
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-semibold">{poi.name}</span>
                        <Badge variant="outline">Unverified (OSM)</Badge>
                      </div>
                      <p className="text-muted-foreground">
                        Straight-line: {(poi.distance_metres / 1000).toFixed(2)} km ·{" "}
                        {poi.category.replace("_", " ")}
                      </p>
                      {poi.contact.phone && <p>Phone: {poi.contact.phone}</p>}
                      {poi.opening_hours && <p>Hours: {poi.opening_hours}</p>}
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        onClick={() => void handleRouteToOsmPoi(poi)}
                      >
                        Estimate Road Route (OSRM)
                      </Button>
                    </div>
                  ))}
                </div>
                {selectedOsmPoi && (
                  <p className="text-[11px] text-muted-foreground">
                    Selected OSM facility: {selectedOsmPoi.name} ({selectedOsmPoi.osm_type}/{selectedOsmPoi.osm_id})
                  </p>
                )}
                <p className="text-[11px] text-muted-foreground">
                  Data ©{" "}
                  <a
                    href="https://www.openstreetmap.org/copyright"
                    target="_blank"
                    rel="noreferrer"
                    className="underline"
                  >
                    OpenStreetMap contributors (ODbL)
                  </a>
                </p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}

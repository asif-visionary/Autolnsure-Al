import { lazy, Suspense, useState } from "react";
import { MapPin } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { requestBrowserLocation } from "@/services/map/locationService";
import { isValidCoordinate } from "@/services/map/mapConfig";

const LazyMapLibreMap = lazy(() =>
  import("@/components/maps/MapLibreMap").then((m) => ({ default: m.MapLibreMap }))
);

export interface LocationPickerProps {
  label?: string;
  latitude: number | null;
  longitude: number | null;
  onChange: (coords: { latitude: number; longitude: number }) => void;
}

export function LocationPicker({
  label = "Selected Location",
  latitude,
  longitude,
  onChange,
}: LocationPickerProps) {
  const [latInput, setLatInput] = useState(latitude !== null ? String(latitude) : "");
  const [lonInput, setLonInput] = useState(longitude !== null ? String(longitude) : "");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const hasValid =
    latitude !== null && longitude !== null && isValidCoordinate(latitude, longitude);

  const handleApplyManual = () => {
    const parsedLat = Number(latInput);
    const parsedLon = Number(lonInput);
    if (!isValidCoordinate(parsedLat, parsedLon)) {
      setErrorMsg("Enter valid coordinates: latitude (-90 to 90) and longitude (-180 to 180).");
      return;
    }
    setErrorMsg(null);
    setStatusMsg("Location coordinates updated.");
    onChange({ latitude: parsedLat, longitude: parsedLon });
  };

  const handleUseCurrentLocation = async () => {
    setErrorMsg(null);
    try {
      const coords = await requestBrowserLocation();
      setLatInput(String(coords.latitude));
      setLonInput(String(coords.longitude));
      setStatusMsg("Approximate browser location applied.");
      onChange(coords);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to access browser location.");
    }
  };

  return (
    <div className="space-y-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Label className="flex items-center gap-1.5 text-sm font-medium">
          <MapPin className="h-4 w-4 text-primary" />
          {label}
        </Label>
        <Button type="button" size="sm" variant="outline" onClick={handleUseCurrentLocation}>
          Use My Current Location
        </Button>
      </div>

      {errorMsg && (
        <Alert variant="destructive">
          <AlertDescription className="text-xs">{errorMsg}</AlertDescription>
        </Alert>
      )}
      {statusMsg && !errorMsg && (
        <p className="text-xs text-muted-foreground">{statusMsg}</p>
      )}

      <div className="grid gap-2 sm:grid-cols-3">
        <Input
          aria-label="Latitude"
          placeholder="Latitude (e.g. 13.0827)"
          value={latInput}
          onChange={(e) => setLatInput(e.target.value)}
        />
        <Input
          aria-label="Longitude"
          placeholder="Longitude (e.g. 80.2707)"
          value={lonInput}
          onChange={(e) => setLonInput(e.target.value)}
        />
        <Button type="button" size="sm" variant="secondary" onClick={handleApplyManual}>
          Set Coordinates
        </Button>
      </div>

      {hasValid && (
        <Suspense
          fallback={
            <div className="flex h-56 items-center justify-center rounded-md border bg-muted/20 text-xs text-muted-foreground">
              Loading MapLibre location preview...
            </div>
          }
        >
          <LazyMapLibreMap
            heightClassName="h-56"
            markers={[
              {
                id: "picked-location",
                label,
                latitude: latitude as number,
                longitude: longitude as number,
              },
            ]}
          />
        </Suspense>
      )}
    </div>
  );
}

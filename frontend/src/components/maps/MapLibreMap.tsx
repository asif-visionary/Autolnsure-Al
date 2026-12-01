import { useEffect, useMemo, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { env } from "@/lib/env";

export interface MapMarkerItem {
  id: string;
  label: string;
  description?: string;
  latitude: number;
  longitude: number;
}

export interface MapLibreMapProps {
  markers: MapMarkerItem[];
  routeCoordinates?: number[][];
  heightClassName?: string;
  onSelectMarker?: (marker: MapMarkerItem) => void;
}

export function isValidCoordinate(lat: number, lon: number): boolean {
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lon) &&
    lat >= -90 &&
    lat <= 90 &&
    lon >= -180 &&
    lon <= 180
  );
}

const DEFAULT_INDIA_CENTER: [number, number] = [78.9629, 20.5937];

export function MapLibreMap({
  markers,
  routeCoordinates,
  heightClassName = "h-72 sm:h-80",
  onSelectMarker,
}: MapLibreMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markerInstancesRef = useRef<maplibregl.Marker[]>([]);

  const [isLoaded, setIsLoaded] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);

  const validMarkers = useMemo(
    () => markers.filter((m) => isValidCoordinate(m.latitude, m.longitude)),
    [markers]
  );

  useEffect(() => {
    const container = containerRef.current;
    if (!container || mapRef.current) return;

    let map: maplibregl.Map;
    try {
      const firstMarker = validMarkers[0];
      const initialCenter: [number, number] = firstMarker
        ? [firstMarker.longitude, firstMarker.latitude]
        : DEFAULT_INDIA_CENTER;

      map = new maplibregl.Map({
        container,
        style: env.maplibreStyleUrl,
        center: initialCenter,
        zoom: validMarkers.length > 0 ? 11 : 4,
        attributionControl: { compact: true },
      });

      map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");

      map.on("load", () => {
        setIsLoaded(true);
        setMapError(null);
      });

      map.on("error", () => {
        setMapError("Map tiles are temporarily unavailable. Use the verified list below.");
      });

      mapRef.current = map;
    } catch {
      setMapError("Interactive map preview is unavailable in this browser environment.");
      return;
    }

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      resizeObserver = new ResizeObserver(() => {
        mapRef.current?.resize();
      });
      resizeObserver.observe(container);
    }

    return () => {
      resizeObserver?.disconnect();
      markerInstancesRef.current.forEach((m) => m.remove());
      markerInstancesRef.current = [];
      map.remove();
      mapRef.current = null;
      setIsLoaded(false);
    };
    // Initialize map once per mount; markers/routes sync in separate effects.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Sync markers and fit bounds when marker dataset changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    markerInstancesRef.current.forEach((m) => m.remove());
    markerInstancesRef.current = [];

    if (validMarkers.length === 0) return;

    const bounds = new maplibregl.LngLatBounds();
    validMarkers.forEach((item) => {
      const popup = new maplibregl.Popup({ offset: 18 }).setText(
        item.description ? `${item.label} — ${item.description}` : item.label
      );

      const marker = new maplibregl.Marker({ color: "#0f766e" })
        .setLngLat([item.longitude, item.latitude])
        .setPopup(popup)
        .addTo(map);

      if (onSelectMarker) {
        marker.getElement().addEventListener("click", () => onSelectMarker(item));
      }

      markerInstancesRef.current.push(marker);
      bounds.extend([item.longitude, item.latitude]);
    });

    const firstMarker = validMarkers[0];
    if (validMarkers.length === 1 && firstMarker) {
      map.setCenter([firstMarker.longitude, firstMarker.latitude]);
      map.setZoom(13);
    } else {
      map.fitBounds(bounds, { padding: 48, maxZoom: 14, duration: 0 });
    }
  }, [validMarkers, onSelectMarker]);

  // Sync OSRM GeoJSON route overlay when loaded
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !isLoaded) return;

    const sourceId = "autoinsure-route";
    const layerId = "autoinsure-route-line";

    if (map.getLayer(layerId)) {
      map.removeLayer(layerId);
    }
    if (map.getSource(sourceId)) {
      map.removeSource(sourceId);
    }

    if (!routeCoordinates || routeCoordinates.length < 2) return;

    map.addSource(sourceId, {
      type: "geojson",
      data: {
        type: "Feature",
        properties: {},
        geometry: {
          type: "LineString",
          coordinates: routeCoordinates,
        },
      },
    });

    map.addLayer({
      id: layerId,
      type: "line",
      source: sourceId,
      layout: { "line-join": "round", "line-cap": "round" },
      paint: { "line-color": "#2563eb", "line-width": 4, "line-opacity": 0.85 },
    });
  }, [routeCoordinates, isLoaded]);

  if (validMarkers.length === 0) {
    return (
      <div className="rounded-md border bg-muted/30 p-4 text-xs text-muted-foreground">
        No valid coordinates available to display on the map.
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {mapError && (
        <Alert>
          <AlertDescription className="text-xs">{mapError}</AlertDescription>
        </Alert>
      )}
      <div className="relative overflow-hidden rounded-lg border bg-muted/20">
        <div
          ref={containerRef}
          aria-label="Interactive MapLibre garage and route map"
          className={`w-full ${heightClassName}`}
        />
        {!isLoaded && !mapError && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-background/50 text-xs text-muted-foreground">
            Loading OpenFreeMap tiles...
          </div>
        )}
      </div>
    </div>
  );
}

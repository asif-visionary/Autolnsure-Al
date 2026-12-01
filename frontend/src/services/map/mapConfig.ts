import { env } from "@/lib/env";

export const MAP_CONFIG = {
  styleUrl: env.maplibreStyleUrl,
  attribution: "Tiles by OpenFreeMap · Map data © OpenStreetMap contributors (ODbL)",
  defaultCenter: [80.2707, 13.0827] as [number, number],
  defaultZoom: 10,
} as const;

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

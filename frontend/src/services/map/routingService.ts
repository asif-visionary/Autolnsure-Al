import { apiRequest } from "@/lib/api";
import type { NearbyServicesResponse, RouteLookupResponse } from "@/types/location";

export async function fetchRoadRoute(params: {
  originLat: number;
  originLon: number;
  destLat: number;
  destLon: number;
}): Promise<RouteLookupResponse> {
  return apiRequest<RouteLookupResponse>(
    `/location/route?origin_lat=${params.originLat}&origin_lon=${params.originLon}&dest_lat=${params.destLat}&dest_lon=${params.destLon}`
  );
}

export async function fetchNearbyOsmServices(params: {
  lat: number;
  lon: number;
  radius?: number;
  category?: string;
}): Promise<NearbyServicesResponse> {
  const sp = new URLSearchParams({
    lat: String(params.lat),
    lon: String(params.lon),
    radius: String(params.radius ?? 5000),
    category: params.category ?? "car_repair",
  });
  return apiRequest<NearbyServicesResponse>(`/location/nearby-services?${sp.toString()}`);
}

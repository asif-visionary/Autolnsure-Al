export interface PostOfficeInfo {
  name: string;
  type: string | null;
  delivery_status: string | null;
  circle_name: string | null;
  region_name: string | null;
  division_name: string | null;
  latitude: number | null;
  longitude: number | null;
}

export interface PincodeSourceInfo {
  name: string;
  url: string;
  licence: string;
  attribution_note: string;
}

export interface PincodeLookupResponse {
  pincode: string;
  state: string | null;
  district: string | null;
  offices: PostOfficeInfo[];
  cached: boolean;
  source: PincodeSourceInfo;
}


export interface RouteLookupResponse {
  distance_metres: number;
  duration_seconds: number;
  geometry: {
    type: string;
    coordinates: number[][];
  };
  waypoints: Array<{ lon: number; lat: number }>;
  instructions: Array<{
    instruction: string;
    road_name: string | null;
    distance_metres: number;
    duration_seconds: number;
  }>;
  cached: boolean;
  is_estimate: boolean;
  live_traffic_included: boolean;
  attribution: string;
}

export interface NearestRoadResponse {
  original_lon: number;
  original_lat: number;
  matches: Array<{
    snapped_lon: number;
    snapped_lat: number;
    distance_metres: number;
    road_name: string | null;
  }>;
  cached: boolean;
  verification_note: string;
  attribution: string;
}

export interface RouteMatrixResponse {
  origin: { lon: number; lat: number };
  results: Array<{
    garage_id: string;
    distance_metres: number | null;
    duration_seconds: number | null;
    status: string;
  }>;
  cached: boolean;
  is_estimate: boolean;
  live_traffic_included: boolean;
  attribution: string;
}


export interface NearbyPoiFacility {
  osm_type: string;
  osm_id: number;
  name: string;
  category: string;
  latitude: number;
  longitude: number;
  distance_metres: number;
  address: {
    street: string | null;
    locality: string | null;
    postcode: string | null;
    city: string | null;
  };
  contact: {
    phone: string | null;
    website: string | null;
  };
  opening_hours: string | null;
  operator: string | null;
  source: string;
  verification_status: string;
}

export interface NearbyServicesResponse {
  items: NearbyPoiFacility[];
  total_count: number;
  osm_timestamp: string | null;
  retrieved_at: string;
  cached: boolean;
  warnings: string[];
  attribution: string;
}

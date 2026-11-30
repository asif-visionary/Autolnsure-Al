"""Pydantic v2 schemas for India PIN Code Lookup API."""

from pydantic import BaseModel, Field


class PostOfficeInfo(BaseModel):
    name: str
    type: str | None = None
    delivery_status: str | None = None
    circle_name: str | None = None
    region_name: str | None = None
    division_name: str | None = None
    latitude: float | None = None
    longitude: float | None = None


class PincodeSourceInfo(BaseModel):
    name: str = "India Pincode API"
    url: str = "https://aniket-thapa.github.io/india-pincode-api"
    licence: str = "CC BY-NC 4.0"
    attribution_note: str = (
        "Postal data sourced from India Pincode API (CC BY-NC 4.0). "
        "Informational only; does not independently verify residential or vehicle ownership."
    )


class PincodeLookupResponse(BaseModel):
    pincode: str = Field(..., pattern=r"^\d{6}$")
    state: str | None = None
    district: str | None = None
    offices: list[PostOfficeInfo] = Field(default_factory=list)
    cached: bool = False
    source: PincodeSourceInfo = Field(default_factory=PincodeSourceInfo)


# ---------------------------------------------------------------------------
# OSRM Routing, Nearest Road & Route Matrix Schemas
# ---------------------------------------------------------------------------
class GeoCoordinate(BaseModel):
    lon: float
    lat: float


class RouteStepInstruction(BaseModel):
    instruction: str
    road_name: str | None = None
    distance_metres: float
    duration_seconds: float


class RouteGeometry(BaseModel):
    type: str = "LineString"
    coordinates: list[list[float]] = Field(default_factory=list)


class RouteLookupResponse(BaseModel):
    distance_metres: float
    duration_seconds: float
    geometry: RouteGeometry
    waypoints: list[GeoCoordinate] = Field(default_factory=list)
    instructions: list[RouteStepInstruction] = Field(default_factory=list)
    cached: bool = False
    is_estimate: bool = True
    live_traffic_included: bool = False
    attribution: str = "Routing by OSRM · Map data © OpenStreetMap contributors"


class NearestRoadMatch(BaseModel):
    snapped_lon: float
    snapped_lat: float
    distance_metres: float
    road_name: str | None = None


class NearestRoadResponse(BaseModel):
    original_lon: float
    original_lat: float
    matches: list[NearestRoadMatch] = Field(default_factory=list)
    cached: bool = False
    verification_note: str = (
        "Road-snapped coordinate is an informational routing reference, not an independently verified accident location."
    )
    attribution: str = "Routing by OSRM · Map data © OpenStreetMap contributors"


class RouteMatrixDestination(BaseModel):
    garage_id: str = Field(..., min_length=1, max_length=128)
    lon: float
    lat: float


class RouteMatrixRequest(BaseModel):
    origin: GeoCoordinate
    destinations: list[RouteMatrixDestination] = Field(..., min_length=1, max_length=25)


class RouteMatrixEntry(BaseModel):
    garage_id: str
    distance_metres: float | None = None
    duration_seconds: float | None = None
    status: str = "ok"


class RouteMatrixResponse(BaseModel):
    origin: GeoCoordinate
    results: list[RouteMatrixEntry]
    cached: bool = False
    is_estimate: bool = True
    live_traffic_included: bool = False
    attribution: str = "Routing by OSRM · Map data © OpenStreetMap contributors"


# ---------------------------------------------------------------------------
# Overpass API (OpenStreetMap Nearby Vehicle Services)
# ---------------------------------------------------------------------------
class PoiAddressInfo(BaseModel):
    street: str | None = None
    locality: str | None = None
    postcode: str | None = None
    city: str | None = None


class PoiContactInfo(BaseModel):
    phone: str | None = None
    website: str | None = None


class NearbyPoiFacility(BaseModel):
    osm_type: str
    osm_id: int
    name: str
    category: str
    latitude: float
    longitude: float
    distance_metres: float
    address: PoiAddressInfo = Field(default_factory=PoiAddressInfo)
    contact: PoiContactInfo = Field(default_factory=PoiContactInfo)
    opening_hours: str | None = None
    operator: str | None = None
    source: str = "OpenStreetMap"
    verification_status: str = "unverified"


class NearbyServicesResponse(BaseModel):
    items: list[NearbyPoiFacility]
    total_count: int
    osm_timestamp: str | None = None
    retrieved_at: str
    cached: bool = False
    warnings: list[str] = Field(default_factory=list)
    attribution: str = "Data © OpenStreetMap contributors (ODbL) · https://www.openstreetmap.org/copyright"

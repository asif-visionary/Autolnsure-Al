"""Location, India PIN Code Lookup & OSRM Routing API Routes (/api/v1/location/*)."""

from fastapi import APIRouter, Query, Request

from app.core.rate_limit import rate_limiter
from app.modules.location.poi_discovery_service import PoiDiscoveryService
from app.modules.location.routing_service import RoutingService
from app.modules.location.schemas import (
    NearbyServicesResponse,
    NearestRoadResponse,
    PincodeLookupResponse,
    RouteLookupResponse,
    RouteMatrixRequest,
    RouteMatrixResponse,
)
from app.modules.location.service import LocationService

router = APIRouter(prefix="/location", tags=["Location, PIN Code & OSRM Routing"])


@router.get("/pincodes/{pincode}", response_model=PincodeLookupResponse)
async def lookup_indian_pincode(
    pincode: str,
    request: Request,
) -> PincodeLookupResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"pincode_lookup:{client_ip}", limit=60, window_seconds=60)
    return await LocationService().lookup_pincode(pincode)


@router.get("/route", response_model=RouteLookupResponse)
async def get_osrm_route(
    request: Request,
    origin_lon: float = Query(...),
    origin_lat: float = Query(...),
    dest_lon: float = Query(...),
    dest_lat: float = Query(...),
    alternatives: bool = Query(default=False),
    steps: bool = Query(default=False),
) -> RouteLookupResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"osrm_route:{client_ip}", limit=30, window_seconds=60)
    return await RoutingService().get_route(
        origin_lon=origin_lon,
        origin_lat=origin_lat,
        dest_lon=dest_lon,
        dest_lat=dest_lat,
        alternatives=alternatives,
        steps=steps,
    )


@router.get("/nearest-road", response_model=NearestRoadResponse)
async def get_osrm_nearest_road(
    request: Request,
    lon: float = Query(...),
    lat: float = Query(...),
    number: int = Query(default=1, ge=1, le=5),
) -> NearestRoadResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"osrm_nearest:{client_ip}", limit=30, window_seconds=60)
    return await RoutingService().get_nearest_road(lon=lon, lat=lat, number=number)


@router.post("/route-matrix", response_model=RouteMatrixResponse)
async def post_osrm_route_matrix(
    payload: RouteMatrixRequest,
    request: Request,
) -> RouteMatrixResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"osrm_matrix:{client_ip}", limit=20, window_seconds=60)
    return await RoutingService().get_route_matrix(payload)


@router.get("/nearby-services", response_model=NearbyServicesResponse)
async def discover_nearby_services(
    request: Request,
    latitude: float = Query(...),
    longitude: float = Query(...),
    radius: int = Query(default=5000, ge=100, le=10000),
    category: list[str] | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
) -> NearbyServicesResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check_and_consume(f"overpass_nearby:{client_ip}", limit=20, window_seconds=60)
    return await PoiDiscoveryService().discover_nearby_services(
        latitude=latitude,
        longitude=longitude,
        radius=radius,
        categories=category,
        limit=limit,
    )

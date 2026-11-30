# Overpass API Integration — OpenStreetMap Vehicle Service Discovery

## 1. Provider Configuration
- Configured via `backend/app/core/config.py` (`OVERPASS_PROVIDER=dresel_asia`, `OVERPASS_BASE_URL=https://ovp.dresel.systems/api-as/interpreter`, `OVERPASS_TIMEOUT_SECONDS=30`, `OVERPASS_MAX_PARALLEL_REQUESTS=2`, `OVERPASS_CACHE_TTL_SECONDS=86400`, `OVERPASS_USER_AGENT=AutoInsureAI/1.0`).
- Replaceable with Overpass.ch or a self-hosted Overpass interpreter by changing `OVERPASS_BASE_URL` without code changes.

## 2. Controlled Overpass QL Categories
- `car_repair` (`shop=car_repair`)
- `motorcycle_repair` (`shop=motorcycle_repair`)
- `tyres` (`shop=tyres`)
- `vehicle_inspection` (`amenity=vehicle_inspection`)
- `car_parts` (`shop=car_parts`)
- Arbitrary Overpass QL from clients is strictly disallowed.

## 3. Response Normalization, Cache & Verification Boundaries
- Normalizes `node`, `way` (`center`), and `relation` (`center`), deduplicates by `(osm_type, osm_id)`, and computes straight-line Haversine distance (`distance_metres`).
- Road driving estimates are computed separately via OSRM (`/api/v1/location/route`).
- All Overpass items carry `source="OpenStreetMap"` and `verification_status="unverified"`, and are visually separated from verified insurer cashless garages.
- **Licensing:** Overpass software is `AGPL-3.0`; OpenStreetMap map/POI data is `ODbL` ([https://www.openstreetmap.org/copyright](https://www.openstreetmap.org/copyright)).

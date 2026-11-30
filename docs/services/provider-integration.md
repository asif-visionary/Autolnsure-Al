# Phase 7 Provider Integrations & Configuration

## Abstractions (`backend/app/modules/services/providers.py`)
- **`GeocodingProvider`**: `UnavailableGeocodingProvider` (default) or `NominatimGeocodingProvider` (bounded 1 req/sec rate limit + required `User-Agent`, `countrycodes=in`).
- **`MapConfiguration`**: Returns `openstreetmap` tile URL + attribution or `unavailable`.
- **`RoadsideAssistanceProvider`**: `UnavailableRoadsideProvider` (default; queues requests honestly without fake dispatch).
- **Provider Webhooks (`POST /api/v1/webhooks/services/{provider}`)**: Verifies `HMAC-SHA256` (`X-Provider-Signature`) over raw request bytes (`ROADSIDE_WEBHOOK_SECRET` / `REPAIR_WEBHOOK_SECRET`), enforces IP rate limiting (`300 req / 60s`), and deduplicates via `service_integration_events` (`uq_service_integration_provider_ref`).

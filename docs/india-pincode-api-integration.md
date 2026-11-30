# India PIN Code Lookup API Integration

## 1. Overview
- **Upstream Source:** [India Pincode API](https://aniket-thapa.github.io/india-pincode-api) ([GitHub](https://github.com/aniket-thapa/india-pincode-api))
- **Licence & Attribution:** Published under **CC BY-NC 4.0** (non-commercial hackathon/demonstration use only). Attribution is preserved in API responses (`source`) and UI components. Replace `IndiaPincodeAPIProvider` via `PINCODE_PROVIDER` before commercial release.
- **No False Verification:** A successful PIN code lookup provides informational postal metadata only; it never marks residential addresses, vehicle ownership, or accident locations as independently verified.

## 2. Backend Architecture (`backend/app/modules/location/`)
- `PincodeProvider` protocol + `IndiaPincodeAPIProvider` (uses shared `httpx.AsyncClient` closed in FastAPI `lifespan`).
- `PincodeCache`: Bounded in-memory TTL cache (`PINCODE_CACHE_TTL_SECONDS=2592000`, `max_entries=2000`) with per-PIN `asyncio.Lock` singleflight coalescing; upstream errors are never cached.
- Endpoint: `GET /api/v1/location/pincodes/{pincode}` (`400` invalid 6-digit format, `404` not found, `429` rate limited, `502`/`503` upstream error/timeout/unavailable).

## 3. Frontend Integration & Manual Fallback
- Reusable `<PincodeInput />` (`frontend/src/components/location/PincodeInput.tsx`) integrated into:
  - Customer Onboarding (`OnboardingPage.tsx`)
  - Claim Accident Location (`ClaimWizardPage.tsx` — strictly separate from home address)
  - Garage Locator (`GaragesPage.tsx`)
- Manual entry of city, state, and PIN code remains available at all times if the upstream API is unavailable.

# Garage Directory & Cashless Network Verification (`M09`)

## Trust Distinction
AutoInsure AI enforces four distinct states:
1. `directory_listed` — General workshop listing.
2. `business_verified` — Operational business verified against a named `data_source` and `last_verified_at`.
3. `network_affiliated` — Affiliated with an insurer (`insurer_garage_networks`), not necessarily cashless.
4. `cashless_verified` — Verified cashless eligibility (`network_status = 'cashless_verified'` AND `effective_from <= now <= effective_to`).

## Search & Location Handling
- Supports search by name/city, PIN code, service type, insurer code, `cashless_only`, and nearby Haversine distance (`GET /customer/garages/nearby`).
- Browser geolocation is strictly optional; manual city/PIN search works when location permission is denied.
- Zero fabricated garages: if `garage_directory_mode = "unavailable"` or no verified records exist, the UI displays an honest unavailable/empty state.

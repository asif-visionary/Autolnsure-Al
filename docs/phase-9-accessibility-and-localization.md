# Phase 9 — Accessibility & Localization

## Customer Settings (`customer_settings`)
- Endpoints: `GET /api/v1/customer/settings`, `PATCH /api/v1/customer/settings`.
- Controls:
  - `preferred_language`: `"en"` (English) or `"ta"` (Tamil), synced to `customer_profiles.preferred_language`.
  - `text_size`: `"standard"`, `"large"`, `"extra_large"`.
  - `high_contrast`: boolean toggle.
  - `reduced_motion`: boolean toggle.
  - `screen_reader_hints`: boolean toggle.
  - `date_format`: `"DD/MM/YYYY"` or `"YYYY-MM-DD"`.
- Frontend `PreferencesPage` (`/preferences`) applies `lang`, `data-text-size`, `.high-contrast`, and `.reduced-motion` directly to `document.documentElement`.

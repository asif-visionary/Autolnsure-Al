# AutoInsure AI — External Services & Environment Setup Guide (Phase 1)

**Last Updated:** 2026-11-30  
**Scope:** Supabase Auth, Google OAuth, GitHub OAuth, Microsoft OAuth (Optional), SMTP Email, SMS OTP (India TRAI/DLT), Redirect URLs, Local/Staging/Production Environments

---

## 1. Environment Configuration Overview

Never commit `.env` files. Copy `.env.example` in `backend/` and `frontend/` (or root) and populate values from your secure secret manager / provider dashboards.

### Frontend Public Variables (`frontend/.env.example`)
- `VITE_SUPABASE_URL` — Project URL (`https://<project-ref>.supabase.co`)
- `VITE_SUPABASE_PUBLISHABLE_KEY` — Supabase Publishable Key (`sb_publishable_...` or legacy anon key for public client use only)
- `VITE_API_BASE_URL` — FastAPI base URL (e.g., `http://localhost:8000/api/v1`)
- `VITE_APP_URL` — Canonical frontend origin (e.g., `http://localhost:5173`)
- `VITE_ENABLE_GOOGLE_OAUTH` — `true` / `false`
- `VITE_ENABLE_GITHUB_OAUTH` — `true` / `false`
- `VITE_ENABLE_MICROSOFT_OAUTH` — `true` / `false` (Keep `false` unless Azure Entra credentials are configured in Supabase)
- `VITE_ENABLE_IDENTITY_LINKING` — `true` / `false` (Enabled only when Supabase Manual Linking is enabled)

### Backend Variables (`backend/.env.example`)
- `APP_ENV` — `local` | `staging` | `production`
- `DATABASE_URL` — Async PostgreSQL DSN (`postgresql+asyncpg://...`)
- `SYNC_DATABASE_URL` — Sync PostgreSQL DSN for Alembic (`postgresql+psycopg://...`)
- `SUPABASE_URL` — Project URL
- `SUPABASE_JWKS_URL` — `https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json`
- `SUPABASE_JWT_ISSUER` — `https://<project-ref>.supabase.co/auth/v1`
- `SUPABASE_JWT_AUDIENCE` — `authenticated`
- `SUPABASE_PUBLISHABLE_KEY` — Public publishable key
- `SUPABASE_SERVICE_ROLE_KEY` — **Server-only** secret key (only for privileged admin ops like deleting/revoking sessions server-side; never expose to frontend)
- `POLICY_REF_HMAC_KEY` — Server-side 32+ byte secret for deterministic HMAC hashing of `policy_link_requests`
- `POLICY_REF_ENCRYPTION_KEY` — Fernet/AES key for encrypting stored policy references at rest
- `ALLOWED_ORIGINS` — Comma-separated strict CORS origins (e.g., `http://localhost:5173`)
- `POLICY_VERIFICATION_PROVIDER` — `unavailable` (prod safe default until contracted) | `sandbox_fixture` (local dev/test only)
- `LOG_LEVEL` — `INFO` | `DEBUG`

---

## 2. Supabase Project & Redirect URLs

1. Create a Supabase project (choose `ap-south-1` Mumbai for India residency; **Pro Plan required for Staging/Production** to avoid 7-day inactivity pause and enable custom SMTP + higher rate limits).
2. In **Authentication -> Sign In / Up**:
   - Enable **Email** provider with **Confirm email** turned ON.
   - Enable **Manual Linking** ONLY if tested and desired for Module 12 (`VITE_ENABLE_IDENTITY_LINKING=true`); keep disabled otherwise.
   - Enable **TOTP (App Authenticator)** under **Authentication -> Multi-Factor**.
   - **Important:** Use asymmetric JWT signing keys (`RS256` / `ES256`) so FastAPI verifies JWTs locally via `SUPABASE_JWKS_URL` (`/.well-known/jwks.json`) with zero shared JWT secrets.
3. In **Authentication -> URL Configuration**:
   - **Site URL:** `http://localhost:5173` (local) / `https://app.autoinsure.ai` (prod)
   - **Redirect URLs (Explicit Allowlist — never use wildcards in production):**
     - `http://localhost:5173/auth/callback`
     - `http://localhost:5173/reset-password`
     - `http://localhost:5173/verify-email`
     - `http://localhost:5173/settings/security`
     - *(Mirror exact `https://...` URLs for staging and production)*

---

## 3. OAuth Providers Setup Checklist

### 3.1 Google OAuth
1. Go to Google Cloud Console -> APIs & Services -> Credentials -> Create OAuth 2.0 Client ID (Web Application).
2. Authorized JavaScript origins: `https://<project-ref>.supabase.co` and your app origin.
3. Authorized Redirect URI: `https://<project-ref>.supabase.co/auth/v1/callback`.
4. Paste Client ID & Client Secret into **Supabase Dashboard -> Authentication -> Providers -> Google**.
5. Set `VITE_ENABLE_GOOGLE_OAUTH=true`. Never place the Google Client Secret in `.env` or frontend code.

### 3.2 GitHub OAuth
1. Go to GitHub -> Settings -> Developer settings -> OAuth Apps -> New OAuth App.
2. Authorization callback URL: `https://<project-ref>.supabase.co/auth/v1/callback`.
3. Paste Client ID & Client Secret into **Supabase Dashboard -> Authentication -> Providers -> GitHub**.
4. Note: GitHub users may have private or unverified emails. FastAPI `/auth/session-sync` explicitly checks `email` presence and `email_verified` before onboarding (`EC-AUTH-13`).

### 3.3 Microsoft / Azure OAuth (Optional)
1. Register an app in Microsoft Entra ID (Azure Portal -> App Registrations).
2. Set Supported Account Types carefully (`Accounts in any organizational directory and personal Microsoft accounts` or restricted tenant).
3. Add Redirect URI: `https://<project-ref>.supabase.co/auth/v1/callback`.
4. Create Client Secret -> configure **Supabase -> Providers -> Azure (Microsoft)** with Client ID, Secret, and Tenant URL (`common` or tenant-specific).
5. Keep `VITE_ENABLE_MICROSOFT_OAUTH=false` until configured and verified.

---

## 4. Production Email (SMTP) & Deliverability

Supabase's built-in default mailer is strictly rate-limited (intended for development only) and unsuitable for production verification/recovery emails.
1. Configure **Custom SMTP** in Supabase (e.g., Amazon SES `ap-south-1`, Resend, or Postmark).
2. Verify sender domain (`noreply@mail.autoinsure.ai`) with DNS records:
   - **SPF** TXT record authorizing SMTP provider
   - **DKIM** CNAME/TXT cryptographic signing keys
   - **DMARC** TXT policy (`p=quarantine` -> `p=reject`)
3. Customize Supabase Email Templates (Confirm Signup, Reset Password, Magic Link, Email Change) so redirect links use PKCE / token_hash routes cleanly without leaking tokens in logs.

---

## 5. SMS OTP Provider & India TRAI/DLT Requirements

Phone ownership verification (`updateUser({ phone })` + `verifyOtp({ type: 'phone_change' })`) is handled by Supabase Auth's configured SMS provider—never invent custom plaintext OTP tables.

| Aspect | Specification / Requirement |
| :--- | :--- |
| **Recommended India Provider** | Twilio Verify / Programmable SMS, MSG91, or Vonage (configured in Supabase Auth -> Providers -> Phone) |
| **Credentials** | Stored exclusively inside Supabase Auth provider settings (never in React or git) |
| **India TRAI / DLT Rules** | Mandatory Entity Registration on DLT portal (Jio/Airtel/Vodafone-Idea DLT), Sender ID (Header, e.g., `AUTINS`), and Pre-Approved OTP SMS Template (`"Your AutoInsure AI verification code is {#var#}. Valid for 5 minutes. Do not share."`) |
| **Country Support** | Default `+91` (India); E.164 international format supported (`libphonenumber` validation) |
| **Rate Limits & Abuse** | Supabase OTP rate limit + frontend 60s resend cooldown + CAPTCHA (Turnstile/hCaptcha) recommended in production + max 5 failed attempts |
| **Estimated Cost** | India DLT domestic transactional SMS ~₹0.12–₹0.25/SMS via Indian aggregators (or ~$0.03–$0.08/SMS via global providers like Twilio); budget alerts mandatory |
| **Local Dev / Testing** | Use Supabase **Test Phone Numbers & OTPs** configuration in Auth settings for non-prod test numbers only; **never** deploy fixed OTPs to staging/production |

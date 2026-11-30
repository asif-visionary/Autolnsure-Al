# UI/UX Design System & Customer Portal Experience — AutoInsure AI

**Document Version:** 1.0.0  
**Primary UI Foundation:** React + TypeScript + Tailwind CSS + `shadcn/ui` (Radix Primitives)  
**Secondary Selective Registries:** `Kibo UI` (file dropzone, AI chat blocks, status pills), `Motion.dev` + `Animate UI` (restrained transitions), `Lucide React` (icons), `TanStack Table`, `Recharts`  
**Last Updated:** 2026-11-30  

---

## 1. Brand Identity & Design Principles

- **Brand Personality:** Calm, authoritative, transparent, financial-grade clarity. AutoInsure AI feels like a dependable modern fintech/insurtech partner—never loud, gamified, or cluttered.
- **Core Principles:**
  1. **Clarity Under Stress:** Customers filing an accident claim or resolving a failed UPI payment are stressed. Key actions, amounts, and status next-steps must stand out immediately.
  2. **Honest Provenance:** Visually distinguish `Verified Existing`, `Partner Live`, `Demo Sandbox`, and `Unverified Manual` data with explicit semantic badges—never disguise mock/unverified data as binding policies.
  3. **Advisory Transparency:** AI estimates and InsureMate answers carry subtle, unmistakable advisory labels.
  4. **Zero Competing Design Systems:** Strictly `shadcn/ui` CSS variables + Tailwind tokens; no MUI/AntD/Chakra mixing.
  5. **Inclusive Accessibility:** WCAG 2.1 AA contrast, Tamil (`ta`) & English (`en`) typographic resilience, text-scaling up to 150%, keyboard-first navigation.

---

## 2. Color Palette & Semantic Design Tokens

### 2.1 Light & Dark Mode Palette (CSS Variables)
| Token | Light Mode (`:root`) | Dark Mode (`.dark`) | Usage |
| :--- | :--- | :--- | :--- |
| `--background` | `#F8FAFC` (Slate 50) | `#0B1120` (Deep Navy Slate) | App canvas |
| `--surface / --card` | `#FFFFFF` | `#111827` (Slate 900) | Cards, panels, tables |
| `--surface-elevated` | `#F1F5F9` | `#1E293B` (Slate 800) | Nested banners, table headers |
| `--foreground` | `#0F172A` (Slate 900) | `#F8FAFC` (Slate 50) | Primary text (≥ 12:1 contrast) |
| `--muted-foreground` | `#475569` (Slate 600) | `#94A3B8` (Slate 400) | Labels, secondary metadata (≥ 4.5:1) |
| `--primary` | `#0F4C81` (Trust Cobalt) | `#3B82F6` (Bright Cobalt) | Primary CTAs, active nav |
| `--primary-foreground` | `#FFFFFF` | `#0B1120` | Text on primary buttons |
| `--accent` | `#0D9488` (Teal 600) | `#2DD4BF` (Teal 400) | InsureMate AI & verified accents |
| `--border` | `#E2E8F0` | `#1E293B` | 1px subtle hairlines |
| `--success` | `#15803D` / bg `#DCFCE7` | `#4ADE80` / bg `#052E16` | Paid, Verified, Approved, Clean |
| `--warning` | `#B45309` / bg `#FEF3C7` | `#FBBF24` / bg `#451A03` | Expiring Soon, Low OCR, Action Needed |
| `--destructive` | `#B91C1C` / bg `#FEE2E2` | `#F87171` / bg `#450A0A` | Failed, Quarantined, Rejected |
| `--info` | `#1D4ED8` / bg `#DBEAFE` | `#60A5FA` / bg `#172554` | Under Review, Surveyor Assigned |

---

## 3. Typography, Fonts, Spacing & Elevation

- **Font Stack:**
  - **UI & Headings:** `Plus Jakarta Sans` (fallback `Inter`, `system-ui`, sans-serif) for clean geometric authority.
  - **Tamil Support:** `Noto Sans Tamil` loaded cleanly via `@fontsource` / Google Fonts subset so Tamil labels never fall back to mismatched OS glyphs.
  - **Monospace / IDs / Currency:** `JetBrains Mono` (`tabular-nums`) for policy numbers, `CLM-2026-XXXXXX`, INR currency columns, and OTP inputs.
- **Type Scale (Base `16px`, supports `100%` / `112.5%` / `125%` / `150%` user root scaling):**
  - `Display / Page Title`: `24px–28px` (`1.5rem–1.75rem`), weight `700`, line-height `1.25`
  - `Section Heading (H2)`: `18px–20px`, weight `600`
  - `Card Title (H3)`: `16px`, weight `600`
  - `Body`: `14px–16px`, weight `400`, line-height `1.5`
  - `Caption / Helper`: `12px–13px`, weight `500`
- **Spacing Scale:** `4px` base grid (`4, 8, 12, 16, 24, 32, 48, 64`). Card padding `20px–24px` desktop, `16px` mobile.
- **Border Radius:** `--radius-sm: 6px` (badges/inputs), `--radius-md: 10px` (buttons/cards), `--radius-lg: 14px` (modals/drawers).
- **Shadows:** Minimalist hairline borders in light & dark modes; subtle `0 1px 3px rgba(15,23,42,0.06)` on elevated cards, `0 10px 30px rgba(15,23,42,0.14)` on InsureMate popover & dialogs.

---

## 4. Responsive Breakpoints, Layout Grid & Navigation

- **Breakpoints (Tailwind Standard):**
  - `mobile`: `< 768px` (single column, bottom/drawer nav, full-width sticky bottom CTAs in wizards/checkout)
  - `tablet`: `768px – 1023px` (2-column grid, collapsible icon-rail sidebar)
  - `desktop`: `>= 1024px` (`260px` persistent left sidebar + `max-w-7xl` 12-column content canvas, `24px` gutters)

- **Navigation Structure & Sidebar Behavior:**
  - **Primary Left Sidebar (Desktop) / Slide-out Sheet (Mobile):**
    1. Overview: `Dashboard` (`/dashboard`)
    2. Protection: `Vehicles` (`/vehicles`), `Policies` (`/policies`), `Claims` (`/claims`), `Documents` (`/documents`)
    3. Financial & Services: `Payments & Receipts` (`/payments`), `Repair & Roadside` (`/services`)
    4. Help & Tools: `Utilities` (`/utilities`), `Support & Grievances` (`/support`)
    5. Account: `Profile` (`/profile`), `Settings & Privacy` (`/settings`)
  - **Top Utility Bar:** Contextual breadcrumb/page title, Language toggle (`EN | தமிழ்`), Notification Bell (with unread count popover), Theme toggle, User avatar menu (MFA badge + Logout).
  - **Sidebar Collapse:** Desktop supports collapsing `260px` -> `72px` icon rail with tooltips; state persisted in `localStorage`.
  - **Mobile Bottom Quick-Bar (Optional 4-item):** Dashboard, Claims, Pay, InsureMate.

---

## 5. Reusable Component Specifications

| Component | Foundation | Required Variants & States |
| :--- | :--- | :--- |
| **Buttons** | `shadcn/ui Button` | `primary`, `secondary`, `outline`, `ghost`, `destructive`; mandatory `loading` spinner with `disabled` lock during mutations to block double-clicks |
| **Form Fields & Dropdowns** | `shadcn/ui Input/Select/Combobox` + `RHF` + `Zod` | Inline field error below input (`aria-describedby`), helper text, character counter on descriptions, INR currency prefix (`₹`) |
| **Status Badges** | `Kibo UI Pill` / `shadcn Badge` | Strict semantic mapping for Claim, Policy Provenance, Document Scan, Payment, and Assistance statuses (paired with icon + text—never color alone) |
| **Data Tables** | `TanStack Table` | Sortable headers, search/status filters, server-side pagination, horizontal scroll wrapper or stacked card fallback on `< 768px` mobile |
| **Claim Timeline** | Custom vertical stepper | Completed (check), Current (pulsing dot unless reduced-motion), Pending (muted), Action-Required (amber highlight with direct CTA) |
| **File Uploader** | `Kibo UI Dropzone` | Drag-and-drop + mobile camera capture (`accept` + size hint), per-file progress bar, `Scanning -> Clean/OCR -> Verified` live badges, retry button |
| **Payment States Card** | Custom composite | Handles `Select Method -> Processing -> Dynamic QR Countdown -> Pending Verification -> Confirmed Receipt -> Failed/Retry` |
| **Empty / Error / Offline States** | Reusable state components | Clear illustration/icon, plain-language explanation, primary recovery CTA ("Retry", "Add Your First Vehicle", "Offline banner") |
| **Dialogs & Confirmations** | `shadcn AlertDialog` | Destructive confirmations (withdraw claim, unlink OAuth, delete account) requiring explicit confirmation |
| **InsureMate Chat Widget** | `Kibo UI AI Chat` + Drawer | Floating bottom-right launcher (`z-40`), expandable side panel desktop / full-screen sheet mobile, streaming indicator, EN/TA badge, feedback thumbs, Escalate CTA |

---

## 6. Screen-by-Screen Specifications (Desktop / Tablet / Mobile + All UI States)

### 6.1 Login, Registration & Forgot Password (`/login`, `/register`, `/forgot-password`)
- **Layout:** Centered split card on Desktop (left brand trust summary + security assurances; right auth form); single clean card on Tablet/Mobile.
- **Controls:** Google, GitHub, optional Microsoft OAuth buttons; Email/Password with show/hide toggle; Magic Link tab; TOTP MFA 6-digit OTP step.
- **States:** Loading button locks; invalid credentials generic message; unverified email banner with "Resend verification"; OAuth provider error fallback toast; offline warning.

### 6.2 First-Time Onboarding (`/onboarding`)
- **Layout:** 3-step focused stepper (1. Contact & Mobile OTP -> 2. Address & Language `EN/TA` -> 3. Optional Vehicle / Link Existing Policy).
- **Responsive:** Top progress bar on all viewports; sticky Next/Back bar on Mobile.
- **States:** OTP timer countdown (`60s` resend cooldown); skip-for-now option on step 3; session-recovery if refreshed mid-step.

### 6.3 Customer Dashboard (`/dashboard`)
- **Desktop:** Welcome header + quick action pills (`File Claim`, `Add Vehicle`, `Link Policy`, `Pay Renewal`), 4 KPI summary cards, 2-column split (Upcoming Renewals & Active Claims left; Recent Payments & Notifications right), Recent Activity feed at bottom.
- **Tablet:** 2-column KPI grid, stacked split panels.
- **Mobile:** Horizontal scrollable quick actions, stacked summary cards, compact claim & renewal cards.
- **States:** Skeleton card loaders; zero-data onboarding empty state ("Link your first policy or add a vehicle"); partial widget error isolation (if payments widget fails, policies still render with local retry button).

### 6.4 Customer Profile (`/profile`)
- **Layout:** Two-column Desktop (Avatar & Connected Providers left; Personal Details, Verified Phone/Email badges, Address, Language form right); single column Tablet/Mobile.
- **Behavior:** Changing phone triggers inline OTP verification modal; unsaved-changes prompt on navigation away.

### 6.5 Vehicle Management (`/vehicles`, `/vehicles/new`, `/vehicles/:id`)
- **Layout:** Card grid (Mobile/Tablet) or toggleable Table/Card view (Desktop). Detail page shows vehicle specs, RC preview/OCR status badge, linked policies, and claim history.
- **Validation UX:** Live uppercase formatting of registration number (`TN09AB1234`), vehicle deletion disabled with tooltip/reason if claims exist.

### 6.6 Policy Pages (`/policies`, `/policies/link`, `/policies/quotes`, `/policies/:id`)
- **Layout:** Policy cards showing Vehicle, Policy #, Insurer, **Provenance Badge**, IDV, Expiry Countdown, and `Renew` / `View Details` CTA.
- **Detail Page:** Tabbed sections (`Coverages & Add-ons`, `Exclusions & Deductibles`, `Documents`, `Linked Claims`).
- **Quote Comparison:** Side-by-side 3-column comparison table desktop / swipeable comparison cards mobile; if partner quoting unavailable, displays clean informational banner + "Request Callback" CTA.

### 6.7 Claim Submission Wizard (`/claims/new`)
- **Layout:** 5-step horizontal stepper desktop (`Step 1: Policy & Vehicle` -> `2: Incident` -> `3: Damage & FIR` -> `4: Evidence` -> `5: Review & Declare`). Compact `Step X of 5` bar on Mobile.
- **Resilience:** Auto-saves draft (`is_draft = true`) to backend + `sessionStorage` backup on step transitions; warns on browser back/refresh (`beforeunload`) if dirty; `Submit` button locks immediately with `Idempotency-Key` to prevent duplicate claims.

### 6.8 Claim Tracking (`/claims`, `/claims/:id`)
- **List:** Filter chips (`All`, `Action Required`, `In Progress`, `Settled/Closed`) + TanStack Table (Desktop) / Status Cards (Mobile).
- **Detail:** Top status header + next-expected-action callout (`additional_info_requested` shows highlighted upload CTA at top); 2-column desktop: Left = Vertical Customer Timeline + Surveyor & Repair Card; Right = Documents list + Advisory AI Estimate Card (with uncertainty band & clear non-binding disclaimer).

### 6.9 Document Management (`/documents`)
- **Layout:** Filterable table/grid by type (`RC`, `DL`, `Policy`, `Claim Evidence`), `Kibo UI` dropzone upload drawer, status pills (`Scanning`, `Verified`, `Needs Clearer Photo`, `Quarantined`).
- **Preview:** Secure modal viewer fetching short-lived signed URL (PDF iframe/canvas or Zoomable image) — blocked cleanly if quarantined.

### 6.10 Payment Checkout & History (`/payments/checkout`, `/payments`)
- **Checkout Layout (Desktop 2-col: Order & Policy Breakdown left; Payment Method Selector right; Mobile single-col with sticky amount bar):**
  - Method tabs: `UPI Intent` (mobile prominent), `Dynamic UPI QR` (desktop prominent with live MM:SS expiry countdown & regenerate button), `Cards / NetBanking / Wallets / EMI`.
  - **Verification Overlay:** After checkout return or QR scan, displays *"Verifying payment with bank/gateway — do not refresh or pay again"* spinner until server confirmation completes.
- **History:** Tabbed `Transactions & Receipts` and `Refunds`, one-click PDF receipt download.

### 6.11 Repair Tracking & Roadside Assistance (`/services`)
- **Layout:** Two tabs: `Active Repairs & Garage Locator` (step bar from drop-off to delivery + searchable garage list with `Verified Cashless` badge) and `Roadside Assistance` (emergency quick-request form + live status tracker).

### 6.12 InsureMate AI Assistant (Global Floating Widget)
- **Desktop:** `400px x 580px` docked bottom-right card (expandable to `600px`).
- **Mobile/Tablet:** Full-screen bottom sheet (`100dvh`) avoiding virtual keyboard overlap.
- **UX Elements:** Language toggle (`EN`/`தமிழ்`), starter prompt chips ("Check my claim status", "What documents are missing?"), streaming markdown bubbles, entity link chips (`CLM-2026-...`), persistent disclaimer footer, thumbs up/down, and "Talk to Human Support" button.

### 6.13 Notifications (`/notifications` + Header Popover)
- **Behavior:** Header popover shows latest 5 unread items + "Mark all read"; full `/notifications` page supports filter by category (`Claims`, `Payments`, `Renewals`, `Support`) and jump-to-preferences.

### 6.14 Customer Support & Grievances (`/support`)
- **Layout:** Searchable FAQ accordion at top; `My Tickets` & `Formal Grievances` tabs; New Ticket / Callback modal; Grievance detail showing SLA timer and `Escalate` button when eligible.

### 6.15 Settings, Privacy & Accessibility (`/settings`)
- **Sections (Sidebar tabs Desktop / Accordion Mobile):** `Security & MFA`, `Linked Accounts & Sessions` ("Log out all devices"), `Notifications & Consent` (granular DPDP toggles), `Display & Accessibility` (Light/Dark/System, Language `EN/TA`, Text Size `100%–150%`), `Delete Account` (danger zone with re-auth gate and legal-hold explanation).

---

## 7. Animation & Accessibility Standards

- **Motion Rules:** Use `Motion.dev` / `Animate UI` exclusively for subtle `150ms–220ms` opacity/slide transitions (dialogs, drawers, wizard step swaps) and skeleton shimmers. Wrap app in `<MotionConfig reducedMotion="user">`. **Never** animate numbers misleadingly or delay critical error/payment banners.
- **Keyboard & Screen Reader:** Visible `2px` `--primary` focus rings (`:focus-visible`), skip-to-content link, semantic landmarks (`<nav>`, `<main>`, `<aside>`), `aria-live="polite"` for notifications/AI streaming/payment polling updates, and `aria-live="assertive"` for critical validation/error alerts.

---

## 8. Phase 2 Implemented Dashboard & Profile Components

- **Shell & Navigation (`frontend/src/components/AppShell.tsx`, `dashboard/CustomerHeader.tsx`):** Persistent collapsible desktop sidebar (`256px <-> 72px` stored cleanly in `localStorage`), mobile/tablet slide-out drawer, theme toggle, notification popover showing unread badge & latest items, and customer profile menu (`My Profile`, `Security & MFA`, `Sign out`).
- **Dashboard Composition (`frontend/src/pages/DashboardPage.tsx`):** Wrapped globally in `<MotionConfig reducedMotion="user">` (`App.tsx`), displays `DashboardSkeletonLayout`, `MetricCard` (with distinct `Unavailable` state vs `0`), `AccountOverviewCard`, `ProfileCompletionCard`, `ActivePolicyCard` (provenance badges), `RenewalReminderCard`, `QuickActionCard` (disables Phase 3–9 routes honestly), `RecentActivityFeed` (cursor Load More), and `NotificationPreview` (API-backed Mark Read).
- **Profile & Avatar (`frontend/src/pages/ProfilePage.tsx`, `profile/ProfileForm.tsx`, `profile/AvatarUploader.tsx`, `CustomerAvatar.tsx`):** Two-column desktop / stacked mobile layout; RHF + Zod validation matching backend rules; read-only auth-controlled email/phone badges with verification links; `beforeunload` dirty guard; client SVG/size pre-check + signed upload progress bar + `AlertDialog` removal confirmation + automatic initials fallback on broken/expired image URLs.
- **Claims Submission Wizard & Tracking (`frontend/src/pages/ClaimsPage.tsx`, `ClaimWizardPage.tsx`, `ClaimDetailPage.tsx`):** Responsive 7-step motor claim wizard (`Vehicle & Policy` -> `Accident Details` -> `Circumstances` -> `Damage Details` -> `Evidence Upload` -> `Review & Declaration` -> `Confirmation`) with draft save/resume, consented optional GPS capture, honest vehicle/policy empty states, and `Idempotency-Key` submission; claim detail workspace showing separated `CLM-YYYY-...` vs insurer registration notices, chronological customer-visible timeline, signed private evidence downloads, two-way additional information responses, `Indicative AI Only` vs authorized assessment badges, authorized decisions, settlement breakdown, and withdrawal/correction workflows.
- **Phase 7 Services & Support Pages (`RepairsPage.tsx`, `GaragesPage.tsx`, `RoadsidePage.tsx`, `SupportPage.tsx`):** Reusable `RepairStatusCard`, `RepairTimeline`, `SurveyorAppointmentCard`, `SurveyorInformation`, `GarageCard`, `GarageMap`, `GarageSearchFilters`, `NetworkVerificationBadge`, `RoadsideServiceCard`, `AssistanceRequestForm`, `AssistanceTrackingCard`, `AssistanceTimeline`, `EmergencyContactCard` (with `112` emergency disclaimer), `SupportTicketCard`, `SupportTicketConversation`, `SupportAttachmentUploader`, `ServiceEmptyState`, and `ServiceErrorState`.

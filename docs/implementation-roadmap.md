# AutoInsure AI — Implementation Roadmap

| Phase | Scope | Status | Verification Criteria |
|---|---|---|---|
| Phase 0–3 | Repository Audit, Core Auth/RBAC, Onboarding, Motor Vehicles & Policies | **Existing and verified** | Auth, RLS, vehicle & policy pytest + Vitest suites |
| Phase 4–5 | Motor Claims, Document Intelligence (PaddleOCR), ML Claim Prediction | **Existing and verified** | Claims lifecycle, OCR, ML prediction tests |
| Phase 6–7 | Razorpay Payments/Webhooks, Garage/Roadside/Geo Services | **Existing and verified** | 23 payment gateway tests, location & roadside tests |
| Phase 8–9 | InsureMate AI (Gemma 3 4B/Ollama, EN/TA), Comms, Grievances, Privacy | **Existing and verified** | Assistant safety & Phase 9 privacy tests |
| Staff & Guides | 5-Role Navigation, `IsolationForest` Fraud, Reserves, 10 Motor Guides, Lighthouse | **Existing and verified** | Staff ML tests, SEO & Lighthouse build checks |
| Health Module | Health Products, Quotes, Compare, `demo_issued` Policies, Claims, 80D/80C, AI | **Existing and verified** | `test_health_insurance.py` + `health-insurance.test.tsx` |
| Life Module | Life Products, Term/PV Calculators, Nominees, Death Claims, 80C/10(10D), AI | **Implemented & verified** | `test_life_insurance.py` + `life-insurance.test.tsx` |
| External Go-Live | Live Insurer APIs, Live Razorpay KYC, ClamAV Daemon, Managed Gemma 3 Hosting | **Requires external integration** | Production smoke, DAST, IRDAI/DPDP sign-off |

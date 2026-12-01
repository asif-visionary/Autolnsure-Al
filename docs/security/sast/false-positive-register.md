# False Positive & Accepted Risk Register

| ID | Package / Rule | Classification | Technical Justification | Owner & Review Date |
|---|---|---|---|---|
| `AR-01` | `vitest` / `vite` / `esbuild` (`npm audit`) | Accepted Dev-Only Risk | Dev server & test runner dependencies are excluded from `frontend/dist` production static assets on Vercel. | Security Lead — 2027-01-15 |

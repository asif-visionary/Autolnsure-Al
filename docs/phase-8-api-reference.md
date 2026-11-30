# Phase 8 — InsureMate API Reference (`/api/v1/customer/assistant/`)

| Method | Endpoint | Purpose | Guards |
|---|---|---|---|
| `GET` | `/capabilities` | Live Ollama & model availability check | Customer JWT |
| `GET` | `/suggestions` | Context-aware starting prompts (`en`/`ta`) | Customer JWT |
| `POST` | `/conversations` | Create conversation | Customer JWT, `20/10min` rate limit |
| `GET` | `/conversations` | List active/archived conversations | `customer_id == principal.user_id` |
| `GET` | `/conversations/{id}` | Get conversation + messages + sources | `404` on IDOR |
| `PATCH` | `/conversations/{id}` | Rename, switch language, archive | `404` on IDOR |
| `DELETE` | `/conversations/{id}` | Soft-delete conversation | `404` on IDOR |
| `POST` | `/conversations/{id}/messages` | Send message (`?stream=true` for SSE) | `Idempotency-Key`, `30/10min` rate limit |
| `GET` | `/conversations/{id}/messages` | List messages with sources | `404` on IDOR |
| `POST` | `/messages/{id}/feedback` | Submit/update `helpful`/`not_helpful` feedback | `404` on IDOR |
| `POST` | `/conversations/{id}/handoff/preview` | Preview minimal handover summary | `404` on IDOR |
| `POST` | `/conversations/{id}/handoff/confirm` | Create Phase 7 `SupportTicket` with consent | `consent_confirmed=true`, `Idempotency-Key` |
| `GET`/`PATCH` | `/preferences` | Read/update `ai_preferences` | Customer JWT |

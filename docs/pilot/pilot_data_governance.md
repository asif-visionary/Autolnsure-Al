# Pilot Data Governance — AutoInsure AI

- **Data Scope:** Use synthetic/anonymised data until explicit legal/privacy authorization is granted for live participant data.
- **Protection Controls:** PostgreSQL RLS + column least-privilege grants, private Storage buckets (`customer-avatars`, `customer-documents`), encrypted VIN/chassis/policy references, and recursive PII log redaction.
- **Retention & External Processing:** Any external LLM (`Gemini`), OCR, or notification (`Brevo`) processing of pilot data requires approved DPA/privacy notice review before live customer participation.

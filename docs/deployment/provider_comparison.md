# Cloud & Hosting Provider Comparison

| Component | Recommended Option | Alternative | Key Considerations & Limits |
|---|---|---|---|
| **Frontend (React SPA)** | Vercel (`vercel.json` already present) | Cloudflare Pages / Nginx Container (`frontend/Dockerfile`) | `vercel.json` already configures security headers and `frontend/dist`. Check Vercel Hobby vs Pro commercial terms before production launch. |
| **Backend (FastAPI)** | Google Cloud Run (`asia-south1`) / Render / Railway (`backend/Dockerfile`) | Vercel Serverless (`api/index.py` 30s limit) | Dedicated container (`backend/Dockerfile`) avoids serverless cold starts and 30s timeouts for ML/OCR/PDF export workloads. |
| **Database, Auth & Storage** | Supabase Managed PostgreSQL + Auth + Storage | Self-managed PostgreSQL + S3 | Separate Supabase projects per environment. Free tier pauses inactive projects and has no PITR; Pro+ required for Production PITR & SLA. |
| **Ollama / LLM Runtime** | Dedicated private GPU/CPU VM (`OLLAMA_BASE_URL`) | External LLM API (e.g. Gemini) | 4B+ local models require 4–8+ GB RAM; do not co-locate inside a small 512 MB–1 GB API container. |

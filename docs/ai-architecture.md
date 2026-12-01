# AutoInsure AI — AI, ML & Document Intelligence Architecture

---

## 1. InsureMate AI Orchestration (`backend/app/modules/assistant/`)
- **Model & Runtime:** Ollama (`OLLAMA_BASE_URL=http://127.0.0.1:11434`), chat model `gemma3:4b`, embedding model `embeddinggemma`.
- **Safety & Grounding (`orchestrator.py`, `safety.py`, `retrieval.py`):**
  1. Prompt-injection detection (`contains_prompt_injection`) and untrusted-text sanitization.
  2. Language detection (`en` English, `ta` Tamil/Tanglish).
  3. Intent classification and bounded tool execution (`insuremate_max_tool_calls = 2`).
  4. Domain-specific grounded retrieval (Motor, Health, Life, Tax, Support) with source citations and verification dates.
  5. Graceful fallback when Ollama is offline (`provider_unavailable` / deterministic grounded fallback).
- **Hard Guardrails:** InsureMate never invents premiums, coverage, or policy numbers, never approves/rejects claims, and never exposes internal staff/fraud/reserve fields.

---

## 2. Motor Machine Learning (`backend/app/modules/intelligence/` & `staff/`)
- **Claim Amount Prediction:** Feature extraction (`features.py`) + versioned predictor (`predictor.py`) returning estimated ranges and factor explanations.
- **Fraud Anomaly Detection:** `IsolationForest` anomaly scoring + rule indicators (`staff/service.py`), strictly advisory—never auto-labeling customers as fraudulent without human investigation.
- **Reserve Estimation:** Separate actuarial/ML estimate (`reserve_estimates`) accessible only to authorized staff roles (`claims_officer`, `investigator`, `underwriter`, `admin`).

---

## 3. Document Intelligence (`documents/`, `health/`, `life/`)
- **Upload Controls:** Extension, MIME/magic-byte validation, max file-size limits, SHA-256 duplicate detection (`409` on duplicate), and optional ClamAV scanning (`CLAMAV_ENABLED`).
- **OCR:** PaddleOCR integration (`OCR_PROVIDER_MODE=paddleocr`) with structured hint extraction (`extracted_for_verification`) requiring human verification before claim decisions.

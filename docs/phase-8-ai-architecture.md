# Phase 8 — InsureMate AI Architecture & Ollama Integration

## Provider Configuration
- `INSUREMATE_ENABLED=true`
- `INSUREMATE_PROVIDER=ollama`
- `OLLAMA_BASE_URL=http://127.0.0.1:11434` (never exposed to browser)
- `OLLAMA_CHAT_MODEL=gemma3:4b`
- `OLLAMA_EMBEDDING_MODEL=embeddinggemma`
- `INSUREMATE_REQUEST_TIMEOUT_SECONDS=45`
- `INSUREMATE_MAX_TOOL_CALLS=2`
- `INSUREMATE_HISTORY_WINDOW=12`

## Execution Flow
1. Browser sends authenticated request to FastAPI `/api/v1/customer/assistant/...`.
2. FastAPI persists the user message and **commits** before inference (no DB lock held during LLM call).
3. `AssistantOrchestrator.run_turn` checks for prompt injection, classifies intent deterministically, executes `<= 2` allowlisted read-only tools bound to `principal.user_id`, and retrieves approved knowledge chunks.
4. `OllamaProvider` calls `/api/chat` with `StructuredAssistantOutput` JSON schema.
5. `validate_structured_output` filters `used_source_ids` against retrieved sources and redacts any prohibited internal fields before persisting and returning.

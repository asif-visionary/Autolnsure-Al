"""Isolated LLM provider abstraction & Ollama (Gemma 3 4B) implementation."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings


@dataclass(frozen=True)
class ProviderHealth:
    healthy: bool
    model_available: bool
    provider: str
    model_name: str
    model_version: str | None = None
    error_reason: str | None = None


@dataclass(frozen=True)
class ChatCompletionResult:
    raw_text: str
    provider: str
    model_name: str
    model_version: str | None = None
    prompt_tokens: int | None = None
    eval_tokens: int | None = None


class LLMProvider(ABC):
    @property
    @abstractmethod
    def provider_name(self) -> str: ...

    @property
    @abstractmethod
    def model_name(self) -> str: ...

    @abstractmethod
    async def health_check(self) -> ProviderHealth: ...

    @abstractmethod
    async def chat_completion(
        self,
        *,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any] | None = None,
    ) -> ChatCompletionResult: ...

    @abstractmethod
    def stream_chat_completion(
        self,
        *,
        messages: list[dict[str, str]],
    ) -> AsyncIterator[str]: ...


class UnavailableLLMProvider(LLMProvider):
    def __init__(self, reason: str = "Assistant inference is disabled.") -> None:
        self._reason = reason

    @property
    def provider_name(self) -> str:
        return "unavailable"

    @property
    def model_name(self) -> str:
        return "none"

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            healthy=False,
            model_available=False,
            provider="unavailable",
            model_name="none",
            error_reason=self._reason,
        )

    async def chat_completion(
        self,
        *,
        messages: list[dict[str, str]],  # noqa: ARG002
        json_schema: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ChatCompletionResult:
        raise RuntimeError(self._reason)

    async def stream_chat_completion(
        self,
        *,
        messages: list[dict[str, str]],  # noqa: ARG002
    ) -> AsyncIterator[str]:
        if False:
            yield ""
        raise RuntimeError(self._reason)


class OllamaProvider(LLMProvider):
    """Local Ollama REST adapter targeting Gemma 3 4B (configurable)."""

    def __init__(
        self,
        *,
        base_url: str,
        chat_model: str,
        timeout_seconds: int = 45,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._chat_model = chat_model
        self._timeout = float(timeout_seconds)

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._chat_model

    async def health_check(self) -> ProviderHealth:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                tags_resp = await client.get(f"{self._base_url}/api/tags")
                if tags_resp.status_code != 200:
                    return ProviderHealth(
                        healthy=False,
                        model_available=False,
                        provider="ollama",
                        model_name=self._chat_model,
                        error_reason=f"Ollama returned HTTP {tags_resp.status_code}",
                    )
                data = tags_resp.json()
                models = data.get("models") or []
                names = [str(m.get("name") or "") for m in models if isinstance(m, dict)]
                target_prefix = self._chat_model.split(":")[0]
                found = next(
                    (
                        m
                        for m in models
                        if isinstance(m, dict)
                        and (
                            m.get("name") == self._chat_model
                            or str(m.get("name") or "").startswith(f"{target_prefix}:")
                        )
                    ),
                    None,
                )
                return ProviderHealth(
                    healthy=True,
                    model_available=found is not None,
                    provider="ollama",
                    model_name=self._chat_model,
                    model_version=str(found.get("digest") or "")[:16] if found else None,
                    error_reason=(
                        None
                        if found
                        else f"Configured model '{self._chat_model}' not found in Ollama ({len(names)} models installed)."
                    ),
                )
        except Exception as exc:
            return ProviderHealth(
                healthy=False,
                model_available=False,
                provider="ollama",
                model_name=self._chat_model,
                error_reason=f"Ollama connection unavailable: {type(exc).__name__}",
            )

    async def chat_completion(
        self,
        *,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any] | None = None,
    ) -> ChatCompletionResult:
        body: dict[str, Any] = {
            "model": self._chat_model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": 0.2,
                "num_ctx": 4096,
                "num_predict": 700,
            },
        }
        if json_schema is not None:
            body["format"] = json_schema

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(f"{self._base_url}/api/chat", json=body)
            if resp.status_code != 200:
                raise RuntimeError(f"Ollama inference failed with HTTP {resp.status_code}")
            payload = resp.json()
            msg = payload.get("message") or {}
            content = str(msg.get("content") or "").strip()
            if not content:
                raise RuntimeError("Ollama returned an empty response")
            return ChatCompletionResult(
                raw_text=content,
                provider="ollama",
                model_name=str(payload.get("model") or self._chat_model),
                prompt_tokens=payload.get("prompt_eval_count"),
                eval_tokens=payload.get("eval_count"),
            )

    async def stream_chat_completion(
        self,
        *,
        messages: list[dict[str, str]],
    ) -> AsyncIterator[str]:
        body: dict[str, Any] = {
            "model": self._chat_model,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": 0.2,
                "num_ctx": 4096,
                "num_predict": 700,
            },
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream("POST", f"{self._base_url}/api/chat", json=body) as resp:
                if resp.status_code != 200:
                    raise RuntimeError(f"Ollama streaming failed with HTTP {resp.status_code}")
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    delta = str((chunk.get("message") or {}).get("content") or "")
                    if delta:
                        yield delta
                    if chunk.get("done"):
                        break


def build_llm_provider(settings: Settings) -> LLMProvider:
    if not settings.insuremate_enabled or settings.insuremate_provider == "unavailable":
        return UnavailableLLMProvider("InsureMate AI is currently disabled by configuration.")
    if settings.insuremate_provider == "gemini":
        if not settings.gemini_api_key.strip():
            return UnavailableLLMProvider("Gemini API key is not configured on the backend.")
        from app.services.ai.gemini_service import GeminiProvider

        return GeminiProvider(
            api_key=settings.gemini_api_key,
            model_name=settings.gemini_model,
            timeout_seconds=settings.insuremate_request_timeout_seconds,
            max_output_tokens=settings.gemini_max_output_tokens,
            max_retries=settings.gemini_max_retries,
        )
    return OllamaProvider(
        base_url=settings.ollama_base_url,
        chat_model=settings.ollama_chat_model,
        timeout_seconds=settings.insuremate_request_timeout_seconds,
    )

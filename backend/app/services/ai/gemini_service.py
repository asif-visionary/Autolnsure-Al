"""Google Gemini Developer API provider using the official google-genai SDK."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.core.logging import get_logger
from app.modules.assistant.providers import ChatCompletionResult, LLMProvider, ProviderHealth

logger = get_logger(__name__)


class GeminiProvider(LLMProvider):
    """Server-side Google Gemini provider for InsureMate AI."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        timeout_seconds: int = 45,
        max_output_tokens: int = 700,
        max_retries: int = 2,
        client: genai.Client | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model_name = model_name.strip() or "gemini-2.5-flash"
        self._timeout = float(timeout_seconds)
        self._max_output_tokens = max_output_tokens
        self._max_retries = max(0, max_retries)
        self._client = client

    def _get_client(self) -> genai.Client:
        if self._client is None:
            self._client = genai.Client(
                api_key=self._api_key,
                http_options=genai_types.HttpOptions(
                    api_version="v1beta",
                    timeout=int(self._timeout * 1000),
                ),
            )
        return self._client

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    async def health_check(self) -> ProviderHealth:
        if not self._api_key:
            return ProviderHealth(
                healthy=False,
                model_available=False,
                provider="gemini",
                model_name=self._model_name,
                error_reason="GEMINI_API_KEY is not configured.",
            )
        try:
            client = self._get_client()
            model_info = await asyncio.wait_for(
                client.aio.models.get(model=self._model_name),
                timeout=min(10.0, self._timeout),
            )
            return ProviderHealth(
                healthy=True,
                model_available=model_info is not None,
                provider="gemini",
                model_name=self._model_name,
                model_version=getattr(model_info, "version", None),
            )
        except Exception as exc:
            logger.warning(
                "gemini_health_check_failed",
                model=self._model_name,
                error_type=type(exc).__name__,
            )
            return ProviderHealth(
                healthy=False,
                model_available=False,
                provider="gemini",
                model_name=self._model_name,
                error_reason=f"Gemini provider unavailable ({type(exc).__name__}).",
            )

    def _build_contents_and_system(
        self, messages: list[dict[str, str]]
    ) -> tuple[str | None, list[genai_types.Content]]:
        system_parts: list[str] = []
        contents: list[genai_types.Content] = []
        for msg in messages:
            role = msg.get("role", "user")
            text = msg.get("content", "")
            if not text:
                continue
            if role == "system":
                system_parts.append(text)
            else:
                mapped_role = "model" if role == "assistant" else "user"
                contents.append(
                    genai_types.Content(
                        role=mapped_role,
                        parts=[genai_types.Part.from_text(text=text)],
                    )
                )
        system_instruction = "\n\n".join(system_parts) if system_parts else None
        return system_instruction, contents

    async def chat_completion(
        self,
        *,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any] | None = None,
    ) -> ChatCompletionResult:
        if not self._api_key:
            raise RuntimeError("Gemini API key is not configured.")

        client = self._get_client()
        system_instruction, contents = self._build_contents_and_system(messages)

        config_kwargs: dict[str, Any] = {
            "temperature": 0.2,
            "max_output_tokens": self._max_output_tokens,
        }
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if json_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_json_schema"] = json_schema

        gen_config = genai_types.GenerateContentConfig(**config_kwargs)

        last_err: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=self._model_name,
                        contents=contents,
                        config=gen_config,
                    ),
                    timeout=self._timeout,
                )
                raw_text = (getattr(response, "text", None) or "").strip()
                if not raw_text:
                    raise RuntimeError("Gemini returned an empty response.")
                usage = getattr(response, "usage_metadata", None)
                return ChatCompletionResult(
                    raw_text=raw_text,
                    provider="gemini",
                    model_name=self._model_name,
                    prompt_tokens=getattr(usage, "prompt_token_count", None),
                    eval_tokens=getattr(usage, "candidates_token_count", None),
                )
            except genai_errors.APIError as exc:
                last_err = exc
                status_code = getattr(exc, "code", None)
                logger.warning(
                    "gemini_api_error",
                    status_code=status_code,
                    attempt=attempt + 1,
                    error_type=type(exc).__name__,
                )
                # Retry only transient 429 / 5xx errors
                if status_code not in {429, 500, 502, 503, 504}:
                    raise RuntimeError(f"Gemini request rejected (HTTP {status_code}).") from exc
            except TimeoutError as exc:
                last_err = exc
                logger.warning("gemini_timeout", attempt=attempt + 1)
            except RuntimeError:
                raise
            except Exception as exc:
                last_err = exc
                logger.warning("gemini_unexpected_error", error_type=type(exc).__name__)
                raise RuntimeError("Gemini inference failed.") from exc

            if attempt < self._max_retries:
                await asyncio.sleep(min(2.0, 0.3 * (2**attempt)))

        raise RuntimeError(f"Gemini unavailable after retries ({type(last_err).__name__}).")

    async def stream_chat_completion(
        self,
        *,
        messages: list[dict[str, str]],
    ) -> AsyncIterator[str]:
        if not self._api_key:
            raise RuntimeError("Gemini API key is not configured.")

        client = self._get_client()
        system_instruction, contents = self._build_contents_and_system(messages)
        gen_config = genai_types.GenerateContentConfig(
            temperature=0.2,
            max_output_tokens=self._max_output_tokens,
            system_instruction=system_instruction,
        )

        stream = await client.aio.models.generate_content_stream(
            model=self._model_name,
            contents=contents,
            config=gen_config,
        )
        async for chunk in stream:
            delta = getattr(chunk, "text", None)
            if delta:
                yield delta

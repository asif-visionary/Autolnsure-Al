"""Unit tests for Google Gemini InsureMate provider & provider selection."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai import errors as genai_errors

from app.core.config import Settings
from app.modules.assistant.providers import (
    OllamaProvider,
    UnavailableLLMProvider,
    build_llm_provider,
)
from app.services.ai.gemini_service import GeminiProvider


def test_build_llm_provider_selection() -> None:
    s_gemini = Settings(insuremate_enabled=True, insuremate_provider="gemini", gemini_api_key="test-key")  # noqa: S106
    p_gem = build_llm_provider(s_gemini)
    assert isinstance(p_gem, GeminiProvider)
    assert p_gem.provider_name == "gemini"
    assert p_gem.model_name == "gemini-2.5-flash"

    s_missing = Settings(insuremate_enabled=True, insuremate_provider="gemini", gemini_api_key="")
    assert isinstance(build_llm_provider(s_missing), UnavailableLLMProvider)

    s_ollama = Settings(insuremate_enabled=True, insuremate_provider="ollama")
    assert isinstance(build_llm_provider(s_ollama), OllamaProvider)


@pytest.mark.anyio
async def test_gemini_health_check_and_chat_completion() -> None:
    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                get=AsyncMock(return_value=SimpleNamespace(version="2.5")),
                generate_content=AsyncMock(
                    return_value=SimpleNamespace(
                        text='{"answer": "Hello from Gemini", "language": "en"}',
                        usage_metadata=SimpleNamespace(
                            prompt_token_count=42,
                            candidates_token_count=18,
                        ),
                    )
                ),
            )
        )
    )

    provider = GeminiProvider(
        api_key="test-key",  # noqa: S106
        model_name="gemini-2.5-flash",
        client=fake_client,  # type: ignore[arg-type]
    )

    health = await provider.health_check()
    assert health.healthy is True
    assert health.model_available is True
    assert health.provider == "gemini"

    res = await provider.chat_completion(
        messages=[
            {"role": "system", "content": "You are InsureMate."},
            {"role": "user", "content": "What is IDV?"},
        ],
        json_schema={"type": "object"},
    )
    assert res.provider == "gemini"
    assert res.prompt_tokens == 42
    assert res.eval_tokens == 18
    assert "Hello from Gemini" in res.raw_text


@pytest.mark.anyio
async def test_gemini_empty_response_and_transient_retry() -> None:
    calls = {"n": 0}

    async def flaky_generate(**_kwargs: object) -> object:
        calls["n"] += 1
        if calls["n"] == 1:
            raise genai_errors.APIError(429, {"error": {"message": "Rate limit"}})
        return SimpleNamespace(text="Recovered response", usage_metadata=None)

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                get=AsyncMock(side_effect=RuntimeError("network down")),
                generate_content=flaky_generate,
            )
        )
    )

    provider = GeminiProvider(
        api_key="test-key",  # noqa: S106
        model_name="gemini-2.5-flash",
        max_retries=2,
        client=fake_client,  # type: ignore[arg-type]
    )

    health = await provider.health_check()
    assert health.healthy is False
    assert health.model_available is False

    res = await provider.chat_completion(messages=[{"role": "user", "content": "Hi"}])
    assert res.raw_text == "Recovered response"
    assert calls["n"] == 2

    # Empty response raises RuntimeError
    fake_client.aio.models.generate_content = AsyncMock(
        return_value=SimpleNamespace(text="   ", usage_metadata=None)
    )
    with pytest.raises(RuntimeError, match="empty response"):
        await provider.chat_completion(messages=[{"role": "user", "content": "Hi"}])

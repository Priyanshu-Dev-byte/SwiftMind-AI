"""Unit tests for GeminiLLMProvider, defaults, error mapping, and key safety."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from google.genai import errors as genai_errors

from app.config import Settings
from app.embeddings import ServiceUnavailableError
from app.llm import GeminiLLMProvider, create_llm_provider
from app.schemas import ChatHistoryTurn


def _make_provider_with_mock_generate(mock_generate: AsyncMock, model: str = "gemini-3.8-flash") -> GeminiLLMProvider:
    provider = GeminiLLMProvider(
        api_key="fake-secret-key-for-unit-test",
        model=model,
        max_tokens=512,
        temperature=0.1,
        timeout_seconds=10.0,
    )
    fake_client = MagicMock()
    fake_client.aio.models.generate_content = mock_generate
    fake_client.aio.aclose = AsyncMock()
    provider._client = fake_client
    return provider


def test_default_provider_is_gemini_flash() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.llm_provider == "gemini"
    assert settings.gemini_model == "gemini-3.8-flash"
    provider = create_llm_provider(settings)
    assert isinstance(provider, GeminiLLMProvider)
    assert provider.provider_name == "gemini"
    assert provider.is_configured() is False


def test_gemini_provider_generates_with_system_instruction_and_history() -> None:
    mock_generate = AsyncMock(
        return_value=SimpleNamespace(
            text="Swift actors isolate mutable state to prevent data races [1]."
        )
    )
    provider = _make_provider_with_mock_generate(mock_generate)
    history = [
        ChatHistoryTurn(role="user", content="What is Swift concurrency?"),
        ChatHistoryTurn(role="assistant", content="Structured concurrency uses async/await [1]."),
    ]

    result = asyncio.run(
        provider.generate(
            system_prompt="Answer strictly from context.",
            user_prompt="Question: How do actors work?",
            history=history,
        )
    )
    assert "actors isolate mutable state" in result
    assert "[1]" in result

    kwargs = mock_generate.await_args.kwargs
    assert kwargs["model"] == "gemini-3.8-flash"
    assert kwargs["config"].system_instruction == "Answer strictly from context."
    assert kwargs["config"].max_output_tokens == 512
    # Assistant role must be mapped to Gemini's "model" role
    assert [c.role for c in kwargs["contents"]] == ["user", "model", "user"]


def test_gemini_missing_api_key_raises_503_error() -> None:
    provider = GeminiLLMProvider(api_key="", model="gemini-3.8-flash")
    assert provider.is_configured() is False
    with pytest.raises(ServiceUnavailableError) as exc_info:
        asyncio.run(provider.generate("sys", "user"))
    assert exc_info.value.service == "gemini"
    assert "GEMINI_API_KEY" in exc_info.value.detail


@pytest.mark.parametrize(
    ("code", "expected_fragment"),
    [
        (401, "Invalid or unauthorized"),
        (403, "Invalid or unauthorized"),
        (404, "unavailable or not found"),
        (429, "rate limit or free-tier quota exceeded"),
        (400, "rejected the request"),
    ],
)
def test_gemini_client_errors_map_safely_without_leaking_key(
    code: int,
    expected_fragment: str,
) -> None:
    err = genai_errors.ClientError(
        code=code,
        response_json={"error": {"message": "raw secret fake-secret-key-for-unit-test"}},
    )
    provider = _make_provider_with_mock_generate(AsyncMock(side_effect=err))
    with pytest.raises(ServiceUnavailableError) as exc_info:
        asyncio.run(provider.generate("sys", "user"))
    assert exc_info.value.service == "gemini"
    assert expected_fragment in exc_info.value.detail
    assert "fake-secret-key-for-unit-test" not in exc_info.value.detail


def test_gemini_server_error_maps_to_service_unavailable() -> None:
    err = genai_errors.ServerError(
        code=503,
        response_json={"error": {"message": "overloaded"}},
    )
    provider = _make_provider_with_mock_generate(AsyncMock(side_effect=err))
    with pytest.raises(ServiceUnavailableError) as exc_info:
        asyncio.run(provider.generate("sys", "user"))
    assert exc_info.value.service == "gemini"
    assert "503" in exc_info.value.detail


def test_gemini_timeout_and_network_errors_map_safely() -> None:
    provider_timeout = _make_provider_with_mock_generate(AsyncMock(side_effect=TimeoutError()))
    with pytest.raises(ServiceUnavailableError) as exc_info:
        asyncio.run(provider_timeout.generate("sys", "user"))
    assert "timed out" in exc_info.value.detail

    provider_net = _make_provider_with_mock_generate(
        AsyncMock(side_effect=httpx2.ConnectError("connection dropped"))
    )
    with pytest.raises(ServiceUnavailableError) as exc_info_net:
        asyncio.run(provider_net.generate("sys", "user"))
    assert "Failed to reach Gemini API" in exc_info_net.value.detail


def test_gemini_empty_response_raises_service_unavailable() -> None:
    provider = _make_provider_with_mock_generate(AsyncMock(return_value=SimpleNamespace(text="   ")))
    with pytest.raises(ServiceUnavailableError) as exc_info:
        asyncio.run(provider.generate("sys", "user"))
    assert "empty response" in exc_info.value.detail


def test_gemini_close_calls_aio_aclose() -> None:
    provider = _make_provider_with_mock_generate(AsyncMock())
    asyncio.run(provider.close())
    provider._client.aio.aclose.assert_awaited_once()  # type: ignore[union-attr]

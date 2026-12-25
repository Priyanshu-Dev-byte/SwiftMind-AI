"""Pluggable LLM provider abstraction supporting Google Gemini, Anthropic Claude, Ollama, and Mock."""

import asyncio
import logging
from abc import ABC, abstractmethod

import anthropic
import httpx
import httpx2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.config import Settings
from app.embeddings import ServiceUnavailableError
from app.schemas import ChatHistoryTurn

logger = logging.getLogger(__name__)


class LLMProvider(ABC):
    """Abstract interface for text generation providers."""

    provider_name: str
    model_name: str

    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[ChatHistoryTurn] | None = None,
    ) -> str:
        """Generate an answer grounded in the supplied prompts."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when required credentials/config are present."""

    async def close(self) -> None:
        """Optional cleanup hook."""


class GeminiLLMProvider(LLMProvider):
    """Cloud answer generation using Google Gemini API (google-genai SDK)."""

    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.8-flash",
        max_tokens: int = 1024,
        temperature: float = 0.1,
        timeout_seconds: float = 60.0,
    ) -> None:
        self.model_name = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout_seconds = timeout_seconds
        self._api_key = api_key
        self._client = (
            genai.Client(
                api_key=api_key,
                http_options=genai_types.HttpOptions(
                    timeout=int(timeout_seconds * 1000),
                ),
            )
            if api_key
            else None
        )

    def is_configured(self) -> bool:
        return bool(self._api_key and self._client is not None)

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[ChatHistoryTurn] | None = None,
    ) -> str:
        if not self.is_configured() or self._client is None:
            raise ServiceUnavailableError(
                "gemini",
                "GEMINI_API_KEY is not configured. Set it in .env or switch LLM_PROVIDER=ollama.",
            )

        contents: list[genai_types.Content] = []
        if history:
            for turn in history[-6:]:
                role = "model" if turn.role == "assistant" else "user"
                contents.append(
                    genai_types.Content(
                        role=role,
                        parts=[genai_types.Part.from_text(text=turn.content)],
                    )
                )
        contents.append(
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text=user_prompt)],
            )
        )

        config = genai_types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=self.temperature,
            max_output_tokens=self.max_tokens,
        )

        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=self.model_name,
                    contents=contents,
                    config=config,
                ),
                timeout=self.timeout_seconds,
            )
        except genai_errors.ClientError as exc:
            code = getattr(exc, "code", None)
            logger.error("Gemini client error (HTTP %s)", code)
            if code in (401, 403):
                raise ServiceUnavailableError("gemini", "Invalid or unauthorized Gemini API key") from exc
            if code == 404:
                raise ServiceUnavailableError(
                    "gemini",
                    f"Gemini model '{self.model_name}' is unavailable or not found. Check GEMINI_MODEL in .env.",
                ) from exc
            if code == 429:
                raise ServiceUnavailableError(
                    "gemini",
                    "Gemini API rate limit or free-tier quota exceeded (HTTP 429). Retry shortly or switch to Ollama.",
                ) from exc
            raise ServiceUnavailableError(
                "gemini",
                f"Gemini API rejected the request (HTTP {code})",
            ) from exc
        except genai_errors.ServerError as exc:
            code = getattr(exc, "code", None)
            logger.error("Gemini server error (HTTP %s)", code)
            raise ServiceUnavailableError(
                "gemini",
                f"Gemini API server error (HTTP {code}). Please retry shortly.",
            ) from exc
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            logger.error("Gemini API error (HTTP %s)", code)
            raise ServiceUnavailableError(
                "gemini",
                f"Gemini API error (HTTP {code})",
            ) from exc
        except (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException, httpx2.TimeoutException) as exc:
            logger.error("Gemini API request timed out after %.1fs", self.timeout_seconds)
            raise ServiceUnavailableError("gemini", "Gemini API request timed out") from exc
        except (httpx.RequestError, httpx2.RequestError) as exc:
            logger.error("Failed to reach Gemini API (%s)", exc.__class__.__name__)
            raise ServiceUnavailableError("gemini", "Failed to reach Gemini API") from exc

        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise ServiceUnavailableError("gemini", "Received empty response from Gemini API")
        return text

    async def close(self) -> None:
        if self._client is not None:
            try:
                await self._client.aio.aclose()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Error closing Gemini async client (%s)", exc.__class__.__name__)


class AnthropicLLMProvider(LLMProvider):
    """Cloud answer generation using Anthropic Claude API."""

    provider_name = "anthropic"

    def __init__(
        self,
        api_key: str,
        model: str,
        max_tokens: int = 1024,
        temperature: float = 0.1,
    ) -> None:
        self.model_name = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._api_key = api_key
        self._client = (
            anthropic.AsyncAnthropic(api_key=api_key, timeout=60.0, max_retries=2)
            if api_key
            else None
        )

    def is_configured(self) -> bool:
        return bool(self._api_key and self._client is not None)

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[ChatHistoryTurn] | None = None,
    ) -> str:
        if not self.is_configured() or self._client is None:
            raise ServiceUnavailableError(
                "anthropic",
                "ANTHROPIC_API_KEY is not configured. Set it in .env or switch LLM_PROVIDER=ollama.",
            )

        messages: list[dict[str, str]] = []
        if history:
            for turn in history[-6:]:
                messages.append({"role": turn.role, "content": turn.content})
        messages.append({"role": "user", "content": user_prompt})

        try:
            response = await self._client.messages.create(
                model=self.model_name,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                system=system_prompt,
                messages=messages,  # type: ignore[arg-type]
            )
        except anthropic.AuthenticationError as exc:
            logger.error("Anthropic authentication failed")
            raise ServiceUnavailableError("anthropic", "Invalid Anthropic API key") from exc
        except anthropic.RateLimitError as exc:
            raise ServiceUnavailableError("anthropic", "Anthropic API rate limit exceeded") from exc
        except (anthropic.APIConnectionError, anthropic.APITimeoutError) as exc:
            raise ServiceUnavailableError("anthropic", "Failed to reach Anthropic API") from exc
        except anthropic.APIStatusError as exc:
            raise ServiceUnavailableError(
                "anthropic",
                f"Anthropic API error (HTTP {exc.status_code})",
            ) from exc

        text_parts = [block.text for block in response.content if getattr(block, "type", None) == "text"]
        if not text_parts:
            raise ServiceUnavailableError("anthropic", "Received empty response from Claude API")
        return "\n".join(text_parts).strip()

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()


class OllamaLLMProvider(LLMProvider):
    """Offline local LLM generation using Ollama /api/chat."""

    provider_name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        max_tokens: int = 1024,
        temperature: float = 0.1,
        timeout_seconds: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=5.0),
        )

    def is_configured(self) -> bool:
        return bool(self.base_url and self.model_name)

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[ChatHistoryTurn] | None = None,
    ) -> str:
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if history:
            for turn in history[-6:]:
                messages.append({"role": turn.role, "content": turn.content})
        messages.append({"role": "user", "content": user_prompt})

        try:
            response = await self._client.post(
                "/api/chat",
                json={
                    "model": self.model_name,
                    "messages": messages,
                    "stream": False,
                    "options": {
                        "temperature": self.temperature,
                        "num_predict": self.max_tokens,
                    },
                },
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ServiceUnavailableError("ollama", "Local LLM generation timed out") from exc
        except httpx.HTTPStatusError as exc:
            detail = f"Ollama chat API returned HTTP {exc.response.status_code}"
            if exc.response.status_code == 404:
                detail = (
                    f"Model '{self.model_name}' not found in Ollama. "
                    "Set OLLAMA_PULL_LLM=true or pull it manually."
                )
            raise ServiceUnavailableError("ollama", detail) from exc
        except httpx.RequestError as exc:
            raise ServiceUnavailableError("ollama", "Unable to connect to Ollama service") from exc

        data = response.json()
        content = data.get("message", {}).get("content", "").strip()
        if not content:
            raise ServiceUnavailableError("ollama", "Received empty response from local Ollama LLM")
        return content

    async def close(self) -> None:
        await self._client.aclose()


class MockLLMProvider(LLMProvider):
    """Deterministic mock LLM provider for unit/integration tests and CI."""

    provider_name = "mock"
    model_name = "mock-swiftmind-v1"

    def is_configured(self) -> bool:
        return True

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[ChatHistoryTurn] | None = None,
    ) -> str:
        # Extract first context snippet reference cleanly for grounded test assertions
        lines = [line.strip() for line in user_prompt.splitlines() if line.strip()]
        question_line = next((line for line in lines if line.startswith("Question:")), "your question")
        return (
            f"Based on the official Swift documentation for {question_line.replace('Question:', '').strip()}, "
            "this is a deterministic mock response citing the top retrieved sources [1] [2]."
        )


def create_llm_provider(settings: Settings, provider_override: str | None = None) -> LLMProvider:
    """Factory creating the requested LLM provider."""
    name = (provider_override or settings.llm_provider).lower()
    if name == "gemini":
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
            timeout_seconds=settings.gemini_timeout_seconds,
        )
    if name == "anthropic":
        return AnthropicLLMProvider(
            api_key=settings.anthropic_api_key,
            model=settings.anthropic_model,
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
        )
    if name == "ollama":
        return OllamaLLMProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_llm_model,
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
            timeout_seconds=settings.ollama_timeout_seconds,
        )
    if name == "mock":
        return MockLLMProvider()
    raise ValueError(f"Unsupported LLM provider: {name}")

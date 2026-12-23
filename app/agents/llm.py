"""Single entry point for every AI call (Claude, or a local model through Ollama).

All model/key handling, refusal fallbacks, error translation and prompt loading live
here, so the rest of the app (and the tests, which monkeypatch `open_stream` and
`parse_structured`) never touch the SDK directly. LLM_PROVIDER=ollama sends the same
calls to a local model (see `app/agents/ollama.py`); callers don't change.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, TypeVar

import anthropic
from anthropic import AsyncAnthropic
from pydantic import BaseModel

from app.agents import ollama
from app.agents.errors import LLMError
from app.core.config import get_settings

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
T = TypeVar("T", bound=BaseModel)


@lru_cache
def get_client() -> AsyncAnthropic:
    """Shared async client (reads ANTHROPIC_API_KEY from settings/env)."""
    settings = get_settings()
    kwargs: dict[str, Any] = {
        "max_retries": 2,
        "timeout": anthropic.Timeout(180.0, connect=10.0),
    }
    if settings.anthropic_api_key:
        kwargs["api_key"] = settings.anthropic_api_key
    return AsyncAnthropic(**kwargs)


def uses_ollama() -> bool:
    return get_settings().llm_provider == "ollama"


def model_name() -> str:
    """CLAUDE_MODEL (default claude-opus-5-5), or OLLAMA_MODEL with LLM_PROVIDER=ollama."""
    settings = get_settings()
    return settings.ollama_model if uses_ollama() else settings.claude_model


def llm_configured() -> bool:
    """Whether AI features are on: a Claude key, or a local model via Ollama (no key)."""
    return uses_ollama() or bool(get_settings().anthropic_api_key)


@lru_cache
def load_prompt(name: str) -> str:
    """Load a versioned prompt file, e.g. `load_prompt("chatbot.v1")`."""
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8").strip()


def _fallback_params(model: str) -> dict[str, Any]:
    # Server-side refusal fallback: a declined request is re-run on Anthropic's
    # recommended model for that refusal category instead of failing.
    if model.startswith(("claude-opus-5", "claude-fable-5-1")) or model == "claude-sonnet-5-5":
        return {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    return {}


_SYSTEM_MESSAGE_MODELS = (
    "claude-opus-5",
    "claude-opus-4-8",
    "claude-fable-5",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
)


def supports_system_messages(model: str | None = None) -> bool:
    """Whether the model accepts `role: "system"` messages mid-conversation."""
    return (model or model_name()).startswith(_SYSTEM_MESSAGE_MODELS)


def friendly_error(exc: anthropic.APIError) -> str:
    if isinstance(exc, anthropic.AuthenticationError):
        return "The Claude API key was rejected. Check ANTHROPIC_API_KEY in your .env file."
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "This API key is not allowed to use the configured model (CLAUDE_MODEL)."
    if isinstance(exc, anthropic.NotFoundError):
        return "The configured model was not found. Check CLAUDE_MODEL in your .env file."
    if isinstance(exc, anthropic.RateLimitError):
        return "The AI service is busy right now. Please wait a minute and try again."
    if isinstance(exc, anthropic.APIStatusError):
        return f"The AI service returned an error ({exc.status_code}). Please try again."
    if isinstance(exc, anthropic.APIConnectionError):
        return "Could not reach the AI service. Check your internet connection."
    return "The AI request failed. Please try again."


def open_stream(**params: Any) -> Any:
    """Start a streaming Messages request; use as `async with open_stream(...) as s:`.

    With Ollama, a failure raises LLMError (its message is safe to show).
    """
    if uses_ollama():
        return ollama.open_stream(**params)
    model = model_name()
    return get_client().beta.messages.stream(model=model, **_fallback_params(model), **params)


async def parse_structured(
    schema: type[T],
    *,
    system: str,
    content: str,
    max_tokens: int = 16000,
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium",
) -> T:
    """One structured-output call, validated against a Pydantic schema."""
    if uses_ollama():  # raises OllamaError, a kind of LLMError
        return await ollama.parse_structured(
            schema, system=system, content=content, max_tokens=max_tokens
        )
    model = model_name()
    try:
        response = await get_client().beta.messages.parse(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_format=schema,
            output_config={"effort": effort},
            **_fallback_params(model),
        )
    except anthropic.APIError as exc:
        raise LLMError(friendly_error(exc)) from exc
    if response.stop_reason == "refusal":
        raise LLMError("The AI declined to process this request.")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise LLMError("The AI response was incomplete. Please try again.")
    return response.parsed_output

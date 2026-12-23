"""Local Llama (or any Ollama model) behind the same interface as the Claude calls.

`llm.open_stream` and `llm.parse_structured` hand over here when LLM_PROVIDER=ollama.
Callers keep speaking Anthropic's shapes: messages made of text / tool_use /
tool_result blocks in, `.type == "text"` stream events and a final message with
`stop_reason` and SDK content blocks out. So the chatbot, the career agent, the
saved chat history and every grounding check work unchanged.

Ollama's native `/api/chat` is used (no API key; nothing leaves the machine):
`format` takes a JSON schema for structured output, `tools` takes function
definitions, and streaming returns one JSON object per line.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any, TypeVar

import httpx
from anthropic.types import TextBlock, ToolUseBlock
from pydantic import BaseModel, ValidationError

from app.agents.errors import LLMError
from app.core.config import get_settings

T = TypeVar("T", bound=BaseModel)

# Tests swap this for an httpx.MockTransport.
_transport: httpx.AsyncBaseTransport | None = None


class OllamaError(LLMError):
    """A local-model call failed; `str(exc)` is safe to show to the user."""


def _client() -> httpx.AsyncClient:
    settings = get_settings()
    return httpx.AsyncClient(
        base_url=settings.ollama_base_url.rstrip("/"),
        timeout=httpx.Timeout(settings.ollama_timeout_seconds, connect=5.0),
        transport=_transport,
    )


def _options(max_tokens: int) -> dict[str, Any]:
    return {"num_ctx": get_settings().ollama_num_ctx, "num_predict": max_tokens}


def _friendly(exc: Exception) -> str:
    model = get_settings().ollama_model
    if isinstance(exc, httpx.ConnectError):
        return "The local AI (Ollama) isn't running. Start Ollama and try again."
    if isinstance(exc, httpx.TimeoutException):
        return "The local AI took too long to answer. Please try again."
    if isinstance(exc, httpx.HTTPStatusError):
        if exc.response.status_code == 404:
            return f"The local model isn't installed. Run: ollama pull {model}"
        return f"The local AI returned an error ({exc.response.status_code}). Please try again."
    return "The local AI request failed. Please try again."


# ---------------------------------------------------------------- message conversion
def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_text(b.get("text", "")) for b in content if isinstance(b, dict))
    return "" if content is None else str(content)


def to_ollama_messages(system: str | None, messages: list[dict[str, Any]]) -> list[dict]:
    """Anthropic-style messages -> Ollama chat messages.

    Thinking, fallback and server-tool blocks (from earlier Claude turns in saved
    history) are dropped; tool results become `tool` messages named after their call.
    """
    out: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
    names: dict[str, str] = {}
    for message in messages:
        role, content = message["role"], message["content"]
        if isinstance(content, str):
            out.append({"role": role, "content": content})
            continue
        if role == "assistant":
            text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
            calls = []
            for b in content:
                if b.get("type") == "tool_use":
                    names[b["id"]] = b["name"]
                    calls.append({"function": {"name": b["name"], "arguments": b.get("input")}})
            entry: dict[str, Any] = {"role": "assistant", "content": text}
            if calls:
                entry["tool_calls"] = calls
            out.append(entry)
            continue
        texts: list[str] = []
        for b in content:
            kind = b.get("type")
            if kind == "tool_result":
                body = _text(b.get("content"))
                if b.get("is_error"):
                    body = f"Error: {body}"
                name = names.get(b.get("tool_use_id", ""), "tool")
                out.append({"role": "tool", "tool_name": name, "content": body})
            elif kind == "text":
                texts.append(b.get("text", ""))
        if texts:
            out.append({"role": role, "content": "\n\n".join(texts)})
    return out


def to_ollama_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": t.get("input_schema", {"type": "object", "properties": {}}),
            },
        }
        for t in tools or []
    ]


# ---------------------------------------------------------------- streaming (chat + agent)
@dataclass
class TextEvent:
    text: str
    type: str = "text"


@dataclass
class FinalMessage:
    content: list[Any]
    stop_reason: str
    usage: dict[str, Any] = field(default_factory=dict)


class OllamaStream:
    """`async with` + `async for event` + `get_final_message()`, like the Anthropic stream."""

    def __init__(self, **params: Any) -> None:
        self.params = params
        self._client: httpx.AsyncClient | None = None
        self._final: FinalMessage | None = None

    async def __aenter__(self) -> OllamaStream:
        self._client = _client()
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._client is not None:
            await self._client.aclose()

    def _body(self) -> dict[str, Any]:
        p = self.params
        body: dict[str, Any] = {
            "model": get_settings().ollama_model,
            "messages": to_ollama_messages(p.get("system"), p.get("messages", [])),
            "stream": True,
            "options": _options(int(p.get("max_tokens", 4000))),
        }
        if p.get("tools"):
            body["tools"] = to_ollama_tools(p["tools"])
        return body

    async def __aiter__(self):  # type: ignore[no-untyped-def]
        assert self._client is not None, "use `async with`"
        text: list[str] = []
        calls: list[dict[str, Any]] = []
        done_reason = "stop"
        try:
            async with self._client.stream("POST", "/api/chat", json=self._body()) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        raise OllamaError(f"The local AI reported an error: {chunk['error']}")
                    message = chunk.get("message") or {}
                    if message.get("content"):
                        text.append(message["content"])
                        yield TextEvent(message["content"])
                    calls.extend(message.get("tool_calls") or [])
                    if chunk.get("done"):
                        done_reason = chunk.get("done_reason") or "stop"
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise OllamaError(_friendly(exc)) from exc

        blocks: list[Any] = []
        if "".join(text).strip():
            blocks.append(TextBlock(type="text", text="".join(text)))
        for call in calls:
            fn = call.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):  # some models return the arguments as a JSON string
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            blocks.append(
                ToolUseBlock(
                    type="tool_use",
                    id=f"toolu_local_{uuid.uuid4().hex[:20]}",
                    name=str(fn.get("name", "")),
                    input=args if isinstance(args, dict) else {},
                )
            )
        if calls:
            stop = "tool_use"
        elif done_reason == "length":
            stop = "max_tokens"
        else:
            stop = "end_turn"
        self._final = FinalMessage(content=blocks, stop_reason=stop)

    async def get_final_message(self) -> FinalMessage:
        if self._final is None:  # the caller didn't iterate (the career agent): drain it
            async for _ in self:
                pass
        assert self._final is not None
        return self._final


def open_stream(**params: Any) -> OllamaStream:
    return OllamaStream(**params)


# ---------------------------------------------------------------- structured output
async def parse_structured(schema: type[T], *, system: str, content: str, max_tokens: int) -> T:
    """Ask for JSON that matches the schema; validate it, retrying once if it doesn't."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system},
        {"role": "user", "content": content},
    ]
    body = {
        "model": get_settings().ollama_model,
        "messages": messages,
        "format": schema.model_json_schema(),
        "stream": False,
        "options": {**_options(max_tokens), "temperature": 0},
    }
    problem = ""
    async with _client() as client:
        for _ in range(2):
            try:
                resp = await client.post("/api/chat", json=body)
                resp.raise_for_status()
            except httpx.HTTPError as exc:
                raise OllamaError(_friendly(exc)) from exc
            data = resp.json()
            raw = (data.get("message") or {}).get("content", "")
            try:
                return schema.model_validate_json(raw)
            except ValidationError as exc:
                problem = str(exc.errors()[0].get("msg", "invalid JSON"))
                body["messages"] = [
                    *messages,
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": "That JSON did not match the schema "
                        f"({problem}). Reply again with only valid JSON.",
                    },
                ]
    raise OllamaError("The local AI response didn't match the expected format.")

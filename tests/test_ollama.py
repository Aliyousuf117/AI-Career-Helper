"""Local model through Ollama (LLM_PROVIDER=ollama), with Ollama's HTTP API faked."""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import BaseModel
from sqlalchemy import select

from app.agents import llm, ollama
from app.core.config import get_settings
from app.models import ChatMessage, Profile

pytestmark = pytest.mark.usefixtures("coach_on")  # off by default for now


class Answer(BaseModel):
    level: str
    score: int


@pytest.fixture
def local(monkeypatch):
    """Switch to Ollama and fake its server. Push responses; read the requests."""
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    replies: list = []
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        item = replies.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, httpx.Response):
            return item
        if isinstance(item, list):  # a stream: one JSON object per line
            return httpx.Response(200, content="\n".join(json.dumps(c) for c in item).encode())
        return httpx.Response(200, json=item)

    monkeypatch.setattr(ollama, "_transport", httpx.MockTransport(handler))
    return replies, seen


def _json_reply(content: str) -> dict:
    return {"message": {"role": "assistant", "content": content}, "done": True}


def _chunks(*texts: str, tool_calls=None, done_reason="stop") -> list[dict]:
    out = [{"message": {"role": "assistant", "content": t}, "done": False} for t in texts]
    last: dict = {"message": {"role": "assistant", "content": ""}, "done": True}
    if tool_calls:
        last["message"]["tool_calls"] = tool_calls
    last["done_reason"] = done_reason
    return [*out, last]


# ---------------------------------------------------------------- switch
def test_provider_switch(local):
    assert llm.uses_ollama() and llm.llm_configured()  # no key needed
    assert llm.model_name() == "llama3.1"
    assert not llm.supports_system_messages()  # the snapshot goes into the user turn


async def test_health_reports_the_local_model(client, local):
    data = (await client.get("/api/v1/health")).json()
    assert (data["llm_provider"], data["llm_model"]) == ("ollama", "llama3.1")


# ---------------------------------------------------------------- structured output
async def test_structured_output_uses_the_schema(local):
    replies, seen = local
    replies.append(_json_reply('{"level": "beginner", "score": 3}'))
    out = await llm.parse_structured(Answer, system="Grade it.", content="x = 1", max_tokens=500)
    assert out == Answer(level="beginner", score=3)
    body = seen[0]
    assert body["model"] == "llama3.1" and body["stream"] is False
    assert body["format"]["properties"].keys() == {"level", "score"}
    assert body["options"] == {"num_ctx": 8192, "num_predict": 500, "temperature": 0}
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


async def test_invalid_json_is_retried_once_then_fails(local):
    replies, seen = local
    replies += [_json_reply('{"level": "beginner"}'), _json_reply('{"level": "x", "score": 1}')]
    assert (await llm.parse_structured(Answer, system="s", content="c")).score == 1
    assert "did not match the schema" in seen[1]["messages"][-1]["content"]

    replies += [_json_reply("not json"), _json_reply("still not json")]
    with pytest.raises(llm.LLMError, match="expected format"):
        await llm.parse_structured(Answer, system="s", content="c")


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (httpx.ConnectError("refused"), "isn't running"),
        (httpx.Response(404, json={"error": "model not found"}), "ollama pull llama3.1"),
        (httpx.ReadTimeout("slow"), "took too long"),
    ],
)
async def test_failures_are_friendly_llm_errors(local, reply, message):
    local[0].append(reply)
    with pytest.raises(llm.LLMError, match=message):
        await llm.parse_structured(Answer, system="s", content="c")


# ---------------------------------------------------------------- streaming
async def test_stream_text_then_final_message(local):
    replies, seen = local
    replies.append(_chunks("Hello", " there"))
    async with llm.open_stream(max_tokens=100, system="sys", messages=[], tools=None) as s:
        texts = [e.text async for e in s if e.type == "text"]
        final = await s.get_final_message()
    assert texts == ["Hello", " there"]
    assert final.stop_reason == "end_turn"
    assert [b.model_dump() for b in final.content] == [
        {"type": "text", "text": "Hello there", "citations": None}
    ]
    assert seen[0]["stream"] is True and "tools" not in seen[0]


async def test_stream_tool_calls_become_tool_use_blocks(local):
    replies, seen = local
    calls = [
        {"function": {"name": "save_profile", "arguments": {"weekly_hours": 6}}},
        {"function": {"name": "record_skills", "arguments": '{"skills": []}'}},  # string args
    ]
    replies.append(_chunks(tool_calls=calls))
    tools = [{"name": "save_profile", "description": "d", "input_schema": {"type": "object"}}]
    async with llm.open_stream(max_tokens=100, system="s", messages=[], tools=tools) as s:
        final = await s.get_final_message()  # the agent drains without iterating
    assert final.stop_reason == "tool_use"
    names = [(b.type, b.name, b.input) for b in final.content]
    assert names == [
        ("tool_use", "save_profile", {"weekly_hours": 6}),
        ("tool_use", "record_skills", {"skills": []}),
    ]
    assert final.content[0].id != final.content[1].id
    assert seen[0]["tools"][0]["function"]["parameters"] == {"type": "object"}


async def test_cut_off_reply_reports_max_tokens(local):
    local[0].append(_chunks("partial", done_reason="length"))
    async with llm.open_stream(max_tokens=5, messages=[]) as s:
        assert (await s.get_final_message()).stop_reason == "max_tokens"


async def test_stream_failure_is_an_llm_error(local):
    local[0].append(httpx.ConnectError("refused"))
    with pytest.raises(llm.LLMError, match="isn't running"):
        async with llm.open_stream(max_tokens=5, messages=[]) as s:
            await s.get_final_message()


def test_history_conversion_keeps_tools_and_drops_claude_only_blocks():
    messages = [
        {"role": "user", "content": [{"type": "text", "text": "<app_note>n</app_note>"}]},
        {
            "role": "assistant",
            "content": [
                {"type": "thinking", "thinking": "hidden", "signature": "x"},
                {"type": "text", "text": "Saving."},
                {"type": "tool_use", "id": "t1", "name": "save_profile", "input": {"a": 1}},
            ],
        },
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "ok"},
                {"type": "tool_result", "tool_use_id": "t1", "content": "bad", "is_error": True},
            ],
        },
        {"role": "system", "content": "snapshot from an earlier Claude session"},
    ]
    assert ollama.to_ollama_messages("SYS", messages) == [
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "<app_note>n</app_note>"},
        {
            "role": "assistant",
            "content": "Saving.",
            "tool_calls": [{"function": {"name": "save_profile", "arguments": {"a": 1}}}],
        },
        {"role": "tool", "tool_name": "save_profile", "content": "ok"},
        {"role": "tool", "tool_name": "save_profile", "content": "Error: bad"},
        {"role": "system", "content": "snapshot from an earlier Claude session"},
    ]


# ---------------------------------------------------------------- whole chat turn
async def test_chat_turn_with_the_local_model(auth_client, seeded, db, local):
    replies, seen = local
    save = {"function": {"name": "save_profile", "arguments": {"target_role": "Data analyst"}}}
    replies += [_chunks("Noted.", tool_calls=[save]), _chunks("Saved your goal.")]

    resp = await auth_client.post("/api/v1/chat/messages", json={"message": "I want data"})
    assert resp.status_code == 200
    events = [json.loads(x[6:]) for x in resp.text.splitlines() if x.startswith("data: ")]
    assert events[-1]["type"] == "done"
    assert "Saved your goal." in "".join(e.get("text", "") for e in events)

    profile = (await db.execute(select(Profile))).scalar_one()
    assert profile.target_role == "Data analyst"
    second = seen[1]["messages"]
    assert (second[-1]["role"], second[-1]["tool_name"]) == ("tool", "save_profile")
    rows = (await db.execute(select(ChatMessage).order_by(ChatMessage.seq))).scalars().all()
    assert [r.role for r in rows] == ["user", "assistant", "user", "assistant"]


async def test_chat_turn_reports_ollama_down(auth_client, seeded, db, local):
    local[0].append(httpx.ConnectError("refused"))
    resp = await auth_client.post("/api/v1/chat/messages", json={"message": "hi"})
    events = [json.loads(x[6:]) for x in resp.text.splitlines() if x.startswith("data: ")]
    assert events[-1] == {
        "type": "error",
        "message": "The local AI (Ollama) isn't running. Start Ollama and try again.",
    }
    assert (await db.execute(select(ChatMessage))).first() is None  # nothing half-saved

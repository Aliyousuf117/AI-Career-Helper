"""Learning chatbot: SSE streaming, tool execution, append-only history (Claude mocked)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from anthropic.types.beta import BetaTextBlock, BetaToolUseBlock
from sqlalchemy import select

from app.agents import llm
from app.core.templating import md_lite
from app.models import ChatMessage, Profile, UserSkill

pytestmark = pytest.mark.usefixtures("coach_on")  # off by default for now


class FakeStream:
    def __init__(self, blocks, stop_reason="end_turn"):
        self.blocks, self.stop_reason = blocks, stop_reason

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def __aiter__(self):
        async def events():
            for b in self.blocks:
                if b.type == "text":
                    for word in b.text.split(" "):
                        yield SimpleNamespace(type="text", text=word + " ")

        return events()

    async def get_final_message(self):
        return SimpleNamespace(content=self.blocks, stop_reason=self.stop_reason)


def script(monkeypatch, *streams):
    """Make `llm.open_stream` return the given fake streams in order; record the requests."""
    calls: list[dict] = []
    queue = list(streams)

    def fake_open_stream(**params):
        calls.append(json.loads(json.dumps(params, default=str)))
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(llm, "llm_configured", lambda: True)
    monkeypatch.setattr(llm, "open_stream", fake_open_stream)
    return calls


def text(t):
    return BetaTextBlock(type="text", text=t)


def tool(name, args, id_="toolu_1"):
    return BetaToolUseBlock(type="tool_use", id=id_, name=name, input=args)


def events_of(resp) -> list[dict]:
    return [json.loads(line[6:]) for line in resp.text.splitlines() if line.startswith("data: ")]


async def send(client, message):
    return await client.post("/api/v1/chat/messages", json={"message": message})


async def test_tool_call_saves_profile_and_streams(auth_client, seeded, monkeypatch):
    calls = script(
        monkeypatch,
        FakeStream(
            [
                text("Great goal!"),
                tool(
                    "save_profile",
                    {"status": "job_seeker", "target_role": "Python developer", "weekly_hours": 6},
                ),
            ],
            stop_reason="tool_use",
        ),
        FakeStream([text("Saved. What do you already know about Python?")]),
    )
    resp = await send(auth_client, "I'm a job seeker aiming for Python developer, 6 h a week")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = events_of(resp)
    assert [e["type"] for e in events][-1] == "done"
    assert any(e["type"] == "tool" and "target role" in e["label"] for e in events)
    streamed = "".join(e["text"] for e in events if e["type"] == "text")
    assert "Great goal!" in streamed and "What do you already know" in streamed

    seeded.expire_all()
    profile = (await seeded.execute(select(Profile))).scalar_one()
    assert profile.status.value == "job_seeker" and profile.weekly_hours == 6
    assert profile.onboarding_step == 2  # goal + constraints

    rows = (await seeded.execute(select(ChatMessage).order_by(ChatMessage.seq))).scalars().all()
    assert [r.role for r in rows] == ["user", "system", "assistant", "user", "assistant"]
    assert [r.seq for r in rows] == [1, 2, 3, 4, 5]
    assert rows[3].content[0]["type"] == "tool_result" and not rows[3].visible

    # Request shape: stable system prompt with taxonomy, tools, snapshot as a system message.
    first = calls[0]
    assert "Learning Coach" in first["system"] and "python.syntax" in first["system"]
    assert {t["name"] for t in first["tools"]} == {
        "save_profile",
        "record_skills",
        "add_background_item",
    }
    assert first["messages"][-1]["role"] == "system"
    assert "Profile snapshot" in first["messages"][-1]["content"]
    assert calls[1]["messages"][-1]["content"][0]["type"] == "tool_result"


async def test_history_is_replayed_unchanged(auth_client, seeded, monkeypatch):
    calls = script(
        monkeypatch,
        FakeStream([text("Hello! Student or job seeker?")]),
        FakeStream([text("Nice.")]),
    )
    await send(auth_client, "hi")
    await send(auth_client, "student")
    first_turn = calls[0]["messages"] + [
        {
            "role": "assistant",
            "content": [{"type": "text", "text": "Hello! Student or job seeker?"}],
        }
    ]
    assert calls[1]["messages"][: len(first_turn)] == first_turn  # append-only prefix

    page = await auth_client.get("/dashboard")  # the coach lives on the dashboard
    assert "Hello! Student or job seeker?" in page.text and "Profile snapshot" not in page.text


async def test_record_skills_and_background_item(auth_client, seeded, monkeypatch):
    script(
        monkeypatch,
        FakeStream(
            [
                tool(
                    "record_skills",
                    {
                        "skills": [
                            {
                                "skill_key": "python.syntax",
                                "level": "beginner",
                                "evidence": "basics",
                            }
                        ]
                    },
                    "t1",
                ),
                tool(
                    "add_background_item",
                    {"item_type": "project", "title": "Todo API", "technologies": ["FastAPI"]},
                    "t2",
                ),
            ],
            stop_reason="tool_use",
        ),
        FakeStream([text("Got it.")]),
    )
    events = events_of(await send(auth_client, "I know basic Python and built a Todo API"))
    labels = [e["label"] for e in events if e["type"] == "tool"]
    assert any("Python syntax" in lb for lb in labels) and any("Todo API" in lb for lb in labels)
    projects = (await auth_client.get("/api/v1/me/projects")).json()
    assert projects[0]["name"] == "Todo API"
    seeded.expire_all()
    skill = (await seeded.execute(select(UserSkill))).scalar_one()
    assert skill.source.value == "self_reported"


async def test_invalid_tool_input_is_reported_not_saved(auth_client, seeded, monkeypatch):
    calls = script(
        monkeypatch,
        FakeStream([tool("save_profile", {"weekly_hours": 500})], stop_reason="tool_use"),
        FakeStream([text("Could you give a number between 1 and 80?")]),
    )
    await send(auth_client, "I can study 500 hours a week")
    result = calls[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True
    profile = (await auth_client.get("/api/v1/me/profile")).json()
    assert profile["weekly_hours"] is None


async def test_api_failure_reports_error_and_stores_nothing(auth_client, seeded, monkeypatch):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    script(monkeypatch, anthropic.APIConnectionError(request=request))
    events = events_of(await send(auth_client, "hello"))
    assert events == [
        {
            "type": "error",
            "message": llm.friendly_error(anthropic.APIConnectionError(request=request)),
        }
    ]
    seeded.expire_all()
    assert (await seeded.execute(select(ChatMessage))).scalars().all() == []


async def test_chat_without_api_key_returns_503(auth_client, seeded):
    resp = await send(auth_client, "hello")
    assert resp.status_code == 503 and "ANTHROPIC_API_KEY" in resp.json()["detail"]
    moved = await auth_client.get("/chat")
    assert moved.status_code == 303 and moved.headers["location"] == "/dashboard?show=coach#coach"
    page = await auth_client.get("/dashboard")
    assert page.status_code == 200 and "AI coach is off" in page.text


async def test_chat_requires_login(client):
    assert (await send(client, "hi")).status_code == 401


async def test_reset_clears_history(auth_client, seeded, monkeypatch):
    script(monkeypatch, FakeStream([text("Hi!")]))
    await send(auth_client, "hello")
    resp = await auth_client.post("/chat/reset", headers={"HX-Request": "true"})
    assert resp.status_code == 204
    seeded.expire_all()
    assert (await seeded.execute(select(ChatMessage))).scalars().all() == []


def test_md_lite_escapes_html():
    html = str(md_lite("**Bold** <script>alert(1)</script>\n- one\n- two"))
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<strong>Bold</strong>" in html and html.count("<li>") == 2

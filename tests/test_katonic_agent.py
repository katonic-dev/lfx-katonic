"""Tests for the Katonic Agent component, with Katonic faked by httpx.MockTransport."""

from __future__ import annotations

import json

import httpx
import pytest

from lfx_katonic import _sessions
from lfx_katonic.components.katonic import katonic_agent as mod
from lfx_katonic.components.katonic.katonic_agent import (
    KatonicAgentComponent,
    KatonicError,
    agent_id_from_choice,
    api_url,
)

AGENT = "2114d915-3b99-45a6-9d8f-c51801698a19"


class FakeGraph:
    def __init__(self, session_id: str):
        self.session_id = session_id


def make(handler, *, agent=f"Content Trends | {AGENT}", text="hello", session="s1"):
    transport = httpx.MockTransport(handler)
    real = httpx.AsyncClient

    def client(*args, **kwargs):
        kwargs["transport"] = transport
        return real(*args, **kwargs)

    comp = KatonicAgentComponent()
    comp.set(base_url="https://katonic.example.com/", api_key="kapi_test", agent=agent, input_value=text, timeout=5)
    comp._graph_for_test = FakeGraph(session)
    return comp, client


@pytest.fixture(autouse=True)
def _clear_sessions():
    _sessions.SESSIONS.clear()
    yield
    _sessions.SESSIONS.clear()


@pytest.fixture
def patch_client(monkeypatch):
    def apply(client, comp):
        monkeypatch.setattr(mod.httpx, "AsyncClient", client)
        monkeypatch.setattr(KatonicAgentComponent, "_session_key",
                            lambda self, agent_id: (agent_id, comp._graph_for_test.session_id))
    return apply


def test_api_url_strips_public_v1_and_slash():
    assert api_url("https://k.example.com/public/v1/", "/chat") == "https://k.example.com/public/v1/chat"
    assert api_url("https://k.example.com", "/agents") == "https://k.example.com/public/v1/agents"


def test_agent_id_from_choice():
    assert agent_id_from_choice(f"Name | {AGENT}") == AGENT
    assert agent_id_from_choice(f"  {AGENT} ") == AGENT


async def test_sends_message_and_keeps_session(patch_client):
    seen = []

    def handler(request: httpx.Request):
        body = json.loads(request.content)
        seen.append(body)
        assert request.headers["Authorization"] == "Bearer kapi_test"
        assert request.url.path == "/public/v1/chat"
        return httpx.Response(200, json={"session_id": "k-1", "message": {"role": "assistant", "content": "Hi there"}})

    comp, client = make(handler)
    patch_client(client, comp)
    result = await comp.send_message()
    assert result.text == "Hi there"
    assert seen[0]["agent_id"] == AGENT
    assert "session_id" not in seen[0]

    await comp.send_message()
    assert seen[1]["session_id"] == "k-1"


@pytest.mark.parametrize(
    ("status", "needle"),
    [(401, "rejected the API key"), (403, "not allowed"), (404, "was not found"), (429, "rate limit"), (500, r"error \(500")],
)
async def test_errors_are_plain(patch_client, status, needle):
    def handler(request):
        return httpx.Response(status, json={"detail": "nope"})

    comp, client = make(handler)
    patch_client(client, comp)
    with pytest.raises(KatonicError, match=needle):
        await comp.send_message()


async def test_timeout_message(patch_client):
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    comp, client = make(handler)
    patch_client(client, comp)
    with pytest.raises(KatonicError, match="did not answer within"):
        await comp.send_message()


async def test_missing_settings():
    comp = KatonicAgentComponent()
    comp.set(base_url="", api_key="", agent="", input_value="hi")
    with pytest.raises(KatonicError, match="Set the Katonic URL"):
        await comp.send_message()


async def test_agent_list_fills_dropdown(patch_client):
    def handler(request):
        assert request.url.path == "/public/v1/agents"
        return httpx.Response(200, json={"agents": [{"id": "b", "name": "Beta"}, {"id": "a", "name": "alpha"}]})

    comp, client = make(handler)
    patch_client(client, comp)
    config = {"agent": {"options": []}}
    await comp.update_build_config(config, None, "agent")
    assert config["agent"]["options"] == ["alpha | a", "Beta | b"]


async def test_agent_list_failure_leaves_dropdown_empty(patch_client):
    def handler(request):
        return httpx.Response(401, json={"detail": "bad key"})

    comp, client = make(handler)
    patch_client(client, comp)
    config = {"agent": {"options": ["old"]}}
    await comp.update_build_config(config, None, "agent")
    assert config["agent"]["options"] == []


async def test_session_survives_module_rebuild(patch_client):
    """Langflow rebuilds the component from its source code on every run."""
    import pathlib

    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"session_id": "k-9", "message": {"content": "ok"}})

    comp, client = make(handler)
    patch_client(client, comp)
    await comp.send_message()

    source = pathlib.Path(mod.__file__).read_text(encoding="utf-8")
    namespace: dict = {"__name__": "rebuilt_katonic_agent"}
    exec(compile(source, "rebuilt", "exec"), namespace)  # noqa: S102 - mimics Langflow's code loading
    rebuilt_cls = namespace["KatonicAgentComponent"]
    rebuilt_cls._session_key = lambda self, agent_id: (agent_id, "s1")
    rebuilt_cls_httpx = namespace["httpx"]
    assert rebuilt_cls_httpx is httpx
    second = rebuilt_cls(_code=source)
    second.set(base_url="https://katonic.example.com", api_key="kapi_test", agent=AGENT, input_value="again", timeout=5)
    await second.send_message()
    assert seen[1]["session_id"] == "k-9"

"""Katonic Agent: send a message to an agent published on a Katonic AI platform."""

from __future__ import annotations

from typing import Any

import httpx
from lfx.custom.custom_component.component import Component
from lfx.io import DropdownInput, IntInput, MessageTextInput, Output, SecretStrInput
from lfx.schema.message import Message

# The conversation map lives in a separate module of the installed package:
# Langflow rebuilds this module from its code on every run, which would empty
# a map kept here. A Langflow session is one Playground chat or one API
# caller's session, so each keeps its own conversation with the agent.
from lfx_katonic import _sessions

# Separator between an agent's name and its ID in the dropdown.
_SEP = " | "


class KatonicError(ValueError):
    """Raised with a message that is shown to the person building the flow."""


def api_url(base_url: str, path: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if base.endswith("/public/v1"):
        base = base[: -len("/public/v1")]
    return f"{base}/public/v1{path}"


def agent_id_from_choice(choice: str) -> str:
    """The dropdown shows 'Name | id'; a typed value may be the bare ID."""
    choice = (choice or "").strip()
    return choice.rsplit(_SEP, 1)[-1].strip() if _SEP in choice else choice


def _detail(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            detail = data.get("detail") or data.get("message") or data.get("error")
            if detail:
                return str(detail)
    except ValueError:
        pass
    return response.text[:200]


def error_text(response: httpx.Response, agent_id: str = "") -> str:
    status = response.status_code
    detail = _detail(response)
    if status == 401:
        return f"Katonic rejected the API key (401: {detail}). Check the Katonic API Key field."
    if status == 403:
        return (
            f"The Katonic API key is not allowed to do this (403: {detail}). "
            "The key needs the Chat scope, and its owner needs access to this agent."
        )
    if status == 404:
        if agent_id:
            return (
                f"Katonic agent {agent_id} was not found (404: {detail}). "
                "Check that it is published and that the key can see it."
            )
        return f"Katonic returned 404 ({detail}). Check the Katonic URL field."
    if status == 429:
        retry = response.headers.get("retry-after")
        wait = f" Try again in {retry} seconds." if retry else " Try again shortly."
        return f"Katonic rate limit or budget reached (429).{wait}"
    return f"Katonic returned an error ({status}: {detail})."


class KatonicAgentComponent(Component):
    display_name = "Katonic Agent"
    description = (
        "Send a message to an agent published on your Katonic AI platform and get its answer. "
        "The agent runs on Katonic with its own model, tools, knowledge and guardrails."
    )
    documentation = "https://github.com/katonic-dev/lfx-katonic"
    icon = "Bot"
    name = "KatonicAgent"

    inputs = [
        MessageTextInput(
            name="base_url",
            display_name="Katonic URL",
            info="Your Katonic platform address, for example https://katonic.example.com",
            required=True,
        ),
        SecretStrInput(
            name="api_key",
            display_name="Katonic API Key",
            info="A Katonic API key with the Chat scope. Add agents:read to list agents in the dropdown.",
            required=True,
        ),
        DropdownInput(
            name="agent",
            display_name="Agent",
            info="The published Katonic agent to talk to. Refresh to load your agents, or type an agent ID.",
            options=[],
            combobox=True,
            refresh_button=True,
            real_time_refresh=True,
            required=True,
        ),
        MessageTextInput(
            name="input_value",
            display_name="Message",
            info="The message to send to the agent.",
            tool_mode=True,
            required=True,
        ),
        IntInput(
            name="timeout",
            display_name="Timeout (seconds)",
            info="How long to wait for the agent's answer.",
            value=120,
            advanced=True,
        ),
    ]

    outputs = [
        Output(name="response", display_name="Response", method="send_message"),
    ]

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {(self.api_key or '').strip()}",
            "Content-Type": "application/json",
        }

    async def _list_agents(self, base_url: str) -> list[str]:
        if not base_url or not self.api_key:
            return []
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(api_url(base_url, "/agents"), headers=self._headers())
        if response.status_code != httpx.codes.OK:
            raise KatonicError(error_text(response))
        data = response.json()
        items = data.get("agents", data.get("data", [])) if isinstance(data, dict) else data
        choices = []
        for agent in items or []:
            if isinstance(agent, dict) and agent.get("id"):
                name = (agent.get("name") or agent["id"]).replace(_SEP, " / ")
                choices.append(f"{name}{_SEP}{agent['id']}")
        return sorted(choices, key=str.lower)

    async def update_build_config(self, build_config: dict, field_value: Any, field_name: str | None = None):
        if field_name in {"agent", "base_url", "api_key"}:
            base_url = field_value if field_name == "base_url" else self.base_url
            try:
                build_config["agent"]["options"] = await self._list_agents(base_url)
            except (KatonicError, httpx.HTTPError, ValueError):
                build_config["agent"]["options"] = []
        return build_config

    def _session_key(self, agent_id: str) -> tuple[str, str] | None:
        graph = getattr(self, "graph", None)
        session_id = getattr(graph, "session_id", None) if graph is not None else None
        return (agent_id, str(session_id)) if session_id else None

    async def send_message(self) -> Message:
        agent_id = agent_id_from_choice(self.agent)
        text = (self.input_value or "").strip() if isinstance(self.input_value, str) else str(self.input_value or "")
        if not self.base_url or not self.api_key:
            raise KatonicError("Set the Katonic URL and the Katonic API Key.")
        if not agent_id:
            raise KatonicError("Choose a Katonic agent, or type its ID.")
        if not text:
            raise KatonicError("The message is empty.")

        payload: dict[str, Any] = {"agent_id": agent_id, "messages": [{"role": "user", "content": text}]}
        key = self._session_key(agent_id)
        previous = _sessions.get(key) if key else None
        if previous:
            payload["session_id"] = previous

        try:
            async with httpx.AsyncClient(timeout=self.timeout or 120) as client:
                response = await client.post(api_url(self.base_url, "/chat"), headers=self._headers(), json=payload)
        except httpx.TimeoutException as exc:
            msg = f"The Katonic agent did not answer within {self.timeout} seconds. Try again, or raise the timeout."
            raise KatonicError(msg) from exc
        except httpx.HTTPError as exc:
            msg = f"Could not reach Katonic at {self.base_url}: {type(exc).__name__}."
            raise KatonicError(msg) from exc

        if response.status_code != httpx.codes.OK:
            raise KatonicError(error_text(response, agent_id))
        try:
            data = response.json()
        except ValueError as exc:
            msg = "Katonic returned a response that is not JSON."
            raise KatonicError(msg) from exc

        session_id = data.get("session_id")
        if key and session_id:
            _sessions.put(key, session_id)

        message = data.get("message") or {}
        content = message.get("content") if isinstance(message, dict) else None
        answer = content or "The Katonic agent returned an empty answer."
        self.status = answer
        return Message(text=answer)

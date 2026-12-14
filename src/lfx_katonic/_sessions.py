"""Conversation map kept between flow runs.

Langflow rebuilds a component's module from its code on every run, so state
kept in the component's own module is lost. This module is imported from the
installed package and stays loaded for the life of the Langflow process.
"""

# (agent id, Langflow session id) -> Katonic session id, kept in memory only.
SESSIONS: dict[tuple[str, str], str] = {}
LIMIT = 5000


def get(key: tuple[str, str]) -> str | None:
    return SESSIONS.get(key)


def put(key: tuple[str, str], session_id: str) -> None:
    if key not in SESSIONS and len(SESSIONS) >= LIMIT:
        SESSIONS.pop(next(iter(SESSIONS)))
    SESSIONS[key] = session_id

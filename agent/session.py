"""Saved sessions: one SDK session per chat, private to its owner, resumed only while the data is unchanged."""

import json
from pathlib import Path

STORE = Path(__file__).parent.parent / ".sessions.json"
RELOADED = "The warehouse was reloaded since this chat began, so this answer starts fresh."


class NotOwner(Exception):
    """Raised when someone opens a chat that another user started."""


def load() -> dict:
    """Read every saved chat, keyed by chat id."""
    return json.loads(STORE.read_text(encoding="utf-8")) if STORE.exists() else {}


def lookup(chat_id: str, user: str, loaded_at: str) -> tuple[str | None, float, str | None]:
    """Return the session to resume and what it has cost so far, or a fresh start with a note on why."""
    saved = load().get(chat_id)
    if not saved:
        return None, 0.0, None
    if saved["user"] != user:
        raise NotOwner(chat_id)
    if saved["loaded_at"] != loaded_at:
        return None, 0.0, RELOADED
    return saved["session_id"], saved["spent"], None


def save(chat_id: str, user: str, loaded_at: str, session_id: str, spent: float) -> None:
    """Record the chat's session, owner, the load it started on, and the session's running cost."""
    sessions = load()
    sessions[chat_id] = {"user": user, "loaded_at": loaded_at, "session_id": session_id, "spent": spent}
    STORE.write_text(json.dumps(sessions, indent=2), encoding="utf-8")

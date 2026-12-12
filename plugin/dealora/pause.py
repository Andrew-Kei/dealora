"""The boss's pause (/pause on Telegram): she finishes the turn she is in, then only answers the
boss until /resume. While paused no email goes out, no sub-agent is dispatched, and the scheduler
feeds her nothing but the boss's own words (other events wait in the inbox, none is lost)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

KEY = "paused_at"
FED = ("boss_message", "boss_followup")       # what still reaches her while paused
SAYS = ("老板让你暂停了（{since} 起）：不发信、不派子 agent、不开始新的工作。老板说继续以前，只回答老板的话。"
        "（继续的办法：Telegram 上发 /resume，或在终端运行 dealora resume。）")


def since(store: Any) -> str | None:
    """When she was paused (ISO time), or None."""
    return store.meta_get(KEY) or None


def pause(store: Any, at: str) -> bool:
    """Pause her; False when she already was."""
    if since(store):
        return False
    store.meta_set(KEY, at)
    return True


def resume(store: Any) -> bool:
    """Let her carry on; False when she was not paused."""
    if not since(store):
        return False
    store.meta_set(KEY, "")
    return True


def label(value: str) -> str:
    from .clock import TZ
    try:
        return datetime.fromisoformat(value).astimezone(TZ).strftime("%m-%d %H:%M")
    except ValueError:
        return value


def note(store: Any) -> str | None:
    """What she is told at the start of each turn while paused."""
    at = since(store)
    return SAYS.format(since=label(at)) if at else None

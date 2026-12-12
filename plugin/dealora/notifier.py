"""Where a report to the boss goes.

The workbench shows every stored report as a card in the conversation. The boss's phone gets only
what needs them: notices (a buyer is interested, something broke), the daily and weekly reports,
and every decision waiting for them, with a button per option. Today that phone is Telegram
(telegram.py); WhatsApp joins as one more channel. A channel is a name and a function that sends
one report and says whether it went out.

A push that fails (no network, the proxy down) is tried again by the scheduler for a day.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import Any, Callable

logger = logging.getLogger(__name__)

Channel = Callable[[dict[str, Any]], bool]
PUSHED = ("notice", "daily", "weekly")       # completion reports stay in the workbench
RETRY_HOURS = 24
TIMEOUT = 10                                  # a push never holds her up for long; what fails is retried
OUTBOX = "telegram_outbox"                    # her answers that did not go out yet


def telegram_target() -> tuple[str, str] | None:
    """(token, chat) when Telegram is bound, else None."""
    from . import core, telegram
    chat = str(core.setting("telegram_chat") or "").strip()
    if not chat:
        return None
    token = telegram.token_of(core.hermes_home())
    return (token, chat) if token else None


def _telegram_report(report: dict[str, Any]) -> bool:
    from . import telegram
    target = telegram_target()
    if target is None or report.get("kind") not in PUSHED:
        return False
    telegram.send(*target, telegram.text_of(report["title"], report.get("body") or ""), timeout=TIMEOUT)
    return True


CHANNELS: dict[str, Channel] = {
    "workbench": lambda report: True,      # the stored report is the delivery
    "telegram": _telegram_report,
}


def send(store: Any, report: dict[str, Any]) -> list[str]:
    """Send a stored report on every channel; returns the channels it went out on."""
    delivered = []
    for name, channel in CHANNELS.items():
        try:
            if channel(report):
                delivered.append(name)
        except Exception as exc:
            logger.warning("dealora: report #%s did not go out on %s: %s", report.get("id"), name, exc)
    store.report_delivered(report["id"], delivered)
    return delivered


# ---------------------------------------------------------------- decisions

def _decision_text(decision: dict[str, Any]) -> tuple[str, str, str]:
    from . import core, messages
    lang = str(core.setting("language"))
    lines = [str(decision.get("detail") or "").strip()]
    if decision.get("recommendation"):
        lines.append(messages.text("telegram.recommendation", lang, text=decision["recommendation"]))
    if decision.get("deadline"):
        lines.append(messages.text("telegram.deadline", lang, when=core.parse_when(decision["deadline"]).strftime("%m-%d %H:%M"),
                                   then=decision.get("default_action") or ""))
    return (messages.text("telegram.decision_title", lang, title=decision["title"]), "\n\n".join(l for l in lines if l),
            messages.text("telegram.decision_footer", lang))


def decision_asked(store: Any, decision: dict[str, Any]) -> bool:
    """A new decision for the boss: to their phone, a button per option. Recorded once sent."""
    from . import telegram
    target = telegram_target()
    if target is None:
        return False
    try:
        telegram.send(*target, telegram.text_of(*_decision_text(decision)),
                      telegram.decision_buttons(decision["id"], decision.get("options") or []), timeout=TIMEOUT)
    except Exception as exc:
        logger.warning("dealora: decision #%s did not go out on telegram: %s", decision.get("id"), exc)
        return False
    pushed = set(json.loads(store.meta_get("telegram_decisions") or "[]"))
    store.meta_set("telegram_decisions", json.dumps(sorted(pushed | {decision["id"]})[-500:]))
    return True


# ---------------------------------------------------------------- her answer, and what did not go out

def answer(store: Any, event: dict[str, Any], text: str) -> bool:
    """Her answer to what the boss wrote from a channel, back to the same chat. One that cannot go
    out now is kept and tried again (retry)."""
    from . import core, messages
    payload = event.get("payload") or {}
    if payload.get("channel") != "telegram" or telegram_target() is None:
        return False
    text = text.strip() or messages.text("telegram.no_words", str(core.setting("language")))
    return _send_answer(store, str(payload.get("chat") or ""), text, core.now().isoformat(timespec="seconds"))


def _send_answer(store: Any, chat: str, text: str, at: str) -> bool:
    from . import telegram
    target = telegram_target()
    try:
        if target is None:
            raise telegram.TelegramError("auth", "Telegram is no longer bound")
        telegram.send_answer(target[0], chat or target[1], text, timeout=TIMEOUT)
        return True
    except Exception as exc:
        logger.warning("dealora: her answer did not go out on telegram (kept to try again): %s", exc)
        waiting = json.loads(store.meta_get(OUTBOX) or "[]")
        if not any(item.get("text") == text and item.get("chat") == chat for item in waiting):
            store.meta_set(OUTBOX, json.dumps((waiting + [{"chat": chat, "text": text, "at": at}])[-20:], ensure_ascii=False))
        return False


def _keep(store: Any, item: dict[str, Any]) -> None:
    waiting = json.loads(store.meta_get(OUTBOX) or "[]")
    store.meta_set(OUTBOX, json.dumps((waiting + [item])[-20:], ensure_ascii=False))


MENU = ("status", "today", "decisions", "pause", "resume", "help")
_menu_set = False


def set_menu() -> None:
    """Telegram's command list for the boss's chat, once per start."""
    global _menu_set
    from . import core, messages, telegram
    target = telegram_target()
    if _menu_set or target is None:
        return
    lang = str(core.setting("language"))
    telegram.set_menu(*target, [(name, messages.text(f"telegram.menu.{name}", lang)) for name in MENU], timeout=TIMEOUT)
    _menu_set = True


def retry(store: Any) -> int:
    """Reports and decisions of the last day that did not reach the boss's phone: send them again.
    Only those made since the phone was bound (telegram_since), so binding sends no backlog."""
    from . import core
    if telegram_target() is None:
        return 0
    try:
        set_menu()
    except Exception as exc:
        logger.info("dealora: Telegram's command list not set yet: %s", exc)
    since_at = core.now() - timedelta(hours=RETRY_HOURS)
    try:
        bound = core.parse_when(str(core.setting("telegram_since") or "").strip() or None)
    except ValueError:
        bound = None
    if bound is not None and bound > since_at:
        since_at = bound
    since = since_at.astimezone(core.now().tzinfo).isoformat(timespec="seconds")   # how stored rows write time
    sent = 0
    waiting = json.loads(store.meta_get(OUTBOX) or "[]")
    if waiting:
        store.meta_set(OUTBOX, "[]")
        for index, item in enumerate(waiting):
            if str(item.get("at") or "") < since:
                continue                       # a day old: the workbench has it, the moment has passed
            if not _send_answer(store, str(item.get("chat") or ""), str(item.get("text") or ""), str(item.get("at") or "")):
                for rest in waiting[index + 1:]:   # still down: keep the rest for next time, in order
                    _keep(store, rest)
                return sent
            sent += 1
    for report in store.report_list(since=since, limit=50):
        delivered = report.get("delivered") if isinstance(report.get("delivered"), list) else []
        if report["kind"] in PUSHED and "telegram" not in delivered:
            try:
                if _telegram_report(report):
                    store.report_delivered(report["id"], delivered + ["telegram"])
                    sent += 1
            except Exception as exc:
                logger.info("dealora: report #%s still not out on telegram: %s", report["id"], exc)
                break                          # the network is still down: try the rest next time
    pushed = set(json.loads(store.meta_get("telegram_decisions") or "[]"))
    for decision in store.decision_list():
        if decision["id"] not in pushed and str(decision.get("created_at") or "") >= since:
            if not decision_asked(store, decision):
                break
            sent += 1
    return sent

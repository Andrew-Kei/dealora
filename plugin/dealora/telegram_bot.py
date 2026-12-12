"""What the boss writes to her on Telegram: words, commands and button taps.

The agent runtime receives: its Telegram adapter long-polls the bot whose token is in her
profile's .env and lets through only TELEGRAM_ALLOWED_USERS. Each message then passes the
plugin's pre_gateway_dispatch hook (on_message) before anything else of the runtime sees it, and
the plugin takes every one over:

- the boss's words go into her inbox as a "boss_message" event and reach her one conversation in
  turn; her answer at the end of that turn goes back to the chat (notifier.answer);
- /status, /today, /decisions, /pause, /resume and /help are answered here, from the database;
- any other command (the runtime's /new, /model, /stop…) is refused: the boss has one Dora with
  one conversation, and no runtime switches;
- a message from anyone else, or from another chat, is dropped.

A tap on a decision's button reaches the handler registered with register_telegram_handler and
becomes the boss's words "About X, my decision is: Y", as the workbench's decision card sends.

The hook and the handler run on the gateway's event loop: they read and write the database only,
and whatever goes back to Telegram is sent from a thread.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from . import core, inbox, messages, notifier, pause, telegram

logger = logging.getLogger(__name__)

BUSY_NOTE_SECONDS = 120            # "she reads it after what she is doing", at most this often
DECISIONS_SHOWN = 5
_last_busy_note = 0.0


def _say(key: str, **values: Any) -> str:
    return messages.text(f"telegram.{key}", str(core.setting("language")), **values)


def _later(fn: Callable[..., Any], *args: Any) -> None:
    """Off the gateway's event loop: network calls must never hold it up."""
    def run() -> None:
        try:
            fn(*args)
        except Exception:
            logger.warning("dealora: a Telegram reply did not go out", exc_info=True)
    threading.Thread(target=run, name="dealora-telegram", daemon=True).start()


def _reply(text: str) -> None:
    target = notifier.telegram_target()
    if target:
        telegram.send_plain(*target, text, timeout=notifier.TIMEOUT)


def _skip(reason: str) -> dict[str, str]:
    return {"action": "skip", "reason": f"dealora: {reason}"}


def _platform(source: Any) -> str:
    platform = getattr(source, "platform", None)
    return str(getattr(platform, "value", platform) or "")


# ---------------------------------------------------------------- messages

def on_message(event: Any) -> dict[str, str] | None:
    """pre_gateway_dispatch for Telegram. None leaves the message to the runtime: only when
    Telegram is not connected through Dealora (dealora telegram)."""
    source = getattr(event, "source", None)
    if _platform(source) != "telegram":
        return None
    chat = str(core.setting("telegram_chat") or "").strip()
    if not chat:
        return None
    if str(getattr(source, "chat_id", "") or "") != chat or str(getattr(source, "user_id", "") or "") != chat:
        return _skip("only the boss, in their own chat with the bot, writes to her")
    text = str(getattr(event, "text", "") or "").strip()
    if text.startswith("/"):
        name, _, rest = text[1:].partition(" ")
        _later(command, name.split("@", 1)[0].lower(), rest.strip())
        return _skip("a command for the plugin")
    if getattr(event, "media_urls", None):
        if not text:
            _later(_reply, _say("text_only"))
            return _skip("not text")
        text += "\n（老板还发了图片或文件，你看不到；需要的话请老板用文字说。）"
    if not text:
        _later(_reply, _say("text_only"))
        return _skip("not text")
    store = core.store()
    busy = bool(store.inbox_in_flight()) or store.turn_running() is not None
    inbox.boss_message(store, text, channel="telegram", chat=chat, message_id=getattr(event, "message_id", None))
    if busy:
        _busy_note()
    return _skip("the boss's words go to her inbox")


def _busy_note() -> None:
    global _last_busy_note
    if time.monotonic() - _last_busy_note >= BUSY_NOTE_SECONDS:
        _last_busy_note = time.monotonic()
        _later(_reply, _say("busy"))


# ---------------------------------------------------------------- commands

def command(name: str, rest: str = "") -> None:
    """A command from the boss, answered at once (in a thread: it sends)."""
    store = core.store()
    if name in ("start", "help"):
        _reply(_say("help"))
    elif name == "status":
        _reply(status(store))
    elif name == "today":
        _reply(today(store))
    elif name == "decisions":
        pending = store.decision_list()
        if not pending:
            _reply(_say("no_decisions"))
        for decision in pending[:DECISIONS_SHOWN]:
            notifier.decision_asked(store, decision)
        if len(pending) > DECISIONS_SHOWN:
            _reply(_say("more_decisions", n=len(pending) - DECISIONS_SHOWN))
    elif name == "pause":
        _reply(_say("paused" if pause.pause(store, core.now().isoformat(timespec="seconds")) else "already_paused"))
    elif name == "resume":
        _reply(_say("resumed" if pause.resume(store) else "not_paused"))
    else:
        _reply(_say("not_here"))


def status(store: Any) -> str:
    from . import mailer
    lines = []
    paused = pause.since(store)
    if paused:
        lines.append(_say("status.paused", since=pause.label(paused)))
    turn = store.turn_running()
    lines.append(_say("status.doing", what=" ".join(str(turn.get("preview") or "…").split())[:80]) if turn
                 else _say("status.idle"))
    workers = len(store.work_orders_running())
    if workers:
        lines.append(_say("status.workers", n=workers))
    queued = store.inbox_counts().get("pending", 0)
    if queued:
        lines.append(_say("status.queue", n=queued))
    decisions = len(store.decision_list())
    if decisions:
        lines.append(_say("status.decisions", n=decisions))
    engine = core.engine()
    spend = engine.spend_state() if engine else {}
    if spend.get("text"):
        lines.append(_say("status.spend", text=spend["text"]))
    if mailer.account() is None:
        lines.append(_say("status.no_mail"))
    return "\n".join(lines)


def today(store: Any) -> str:
    start = core.now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
    t = store.day_counts(start)
    return _say("today", found=t["companies_found"], researched=t["researched"], first=t["emails_first"],
                follow=t["emails_follow_up"], replies=t["replies"], demos=t["demos"])


# ---------------------------------------------------------------- decision buttons

def choose(data: str) -> tuple[str, str | None]:
    """A decision's button tapped: (what the tap shows, the option chosen or None). A chosen
    option goes to her as the boss's words, once per decision."""
    parsed = telegram.parse_decision_button(data)
    store = core.store()
    decision = store.decision_get(parsed[0]) if parsed else None
    options = (decision or {}).get("options") or []
    if decision is None or parsed is None or not 0 <= parsed[1] < len(options):
        return _say("button_gone"), None
    if decision["status"] != "pending":
        return _say("button_settled", answer=decision.get("answer") or decision["status"]), None
    option = options[parsed[1]]
    event = inbox.boss_message(store, _say("chosen", title=decision["title"], option=option), channel="telegram",
                               chat=str(core.setting("telegram_chat")), message_id=f"decision-{decision['id']}")
    if event.get("duplicate"):
        return _say("button_settled", answer=event["body"]), None
    return _say("button_ok"), option


def handlers(application: Any, adapter: Any = None) -> None:
    """register_telegram_handler's factory: the decision buttons, ahead of the runtime's own."""
    from telegram.ext import CallbackQueryHandler      # the runtime's python-telegram-bot
    application.add_handler(CallbackQueryHandler(on_button, pattern=r"^dealora:"))


async def on_button(update: Any, context: Any = None) -> None:
    query = getattr(update, "callback_query", None)
    if query is None:
        return
    chat = str(core.setting("telegram_chat") or "").strip()
    message = getattr(query, "message", None)
    if not chat or str(getattr(getattr(query, "from_user", None), "id", "")) != chat:
        _later(_tapped, str(query.id), "", None, None, None)     # not the boss: the spinner stops, nothing else
        return
    try:
        shown, option = choose(str(query.data or ""))
    except Exception:
        logger.exception("dealora: a decision button failed")
        shown, option = _say("button_gone"), None
    _later(_tapped, str(query.id), shown, chat, getattr(message, "message_id", None), option)


def _tapped(query_id: str, shown: str, chat: str | None, message_id: Any, option: str | None) -> None:
    target = notifier.telegram_target()
    if target is None:
        return
    telegram.answer_button(target[0], query_id, shown)
    if option is not None and chat and message_id is not None:
        picked = telegram.keyboard([[{"text": _say("picked", option=option)[:60], "callback_data": "dealora:picked"}]])
        try:
            telegram.call(target[0], "editMessageReplyMarkup", {"chat_id": chat, "message_id": message_id,
                                                                 "reply_markup": picked}, timeout=notifier.TIMEOUT)
        except telegram.TelegramError:
            logger.info("dealora: could not mark the chosen option on the decision's message", exc_info=True)

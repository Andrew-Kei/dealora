"""Telegram's decision buttons.

A decision reaches the boss's Telegram with a button per option (notifier). A tap reaches the
handler registered with register_telegram_handler, ahead of the runtime's own, and becomes the
boss's choice (phone.choose): their words "About X, I pick the option you gave: "Y"", as the
workbench's decision card sends. What the boss writes on Telegram is taken in with WhatsApp's, in phone.py.

The handler runs on the gateway's event loop: it reads and writes the database only, and the
answer to the tap is sent from a thread.
"""

from __future__ import annotations

import logging
from typing import Any

from . import core, messages, notifier, phone, telegram

logger = logging.getLogger(__name__)


def _say(key: str, **values: Any) -> str:
    return messages.text(f"telegram.{key}", str(core.setting("language")), **values)


def choose(data: str) -> tuple[str, str | None]:
    """A decision's button tapped: (what the tap shows, the option chosen or None)."""
    parsed = telegram.parse_decision_button(data)
    if parsed is None:
        return phone.say("gone"), None
    shown, option = phone.choose("telegram", *parsed)
    return (_say("button_ok") if option is not None else shown), option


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
        phone.later(_tapped, str(query.id), "", None, None, None)     # not the boss: the spinner stops, nothing else
        return
    try:
        shown, option = choose(str(query.data or ""))
    except Exception:
        logger.exception("dealora: a decision button failed")
        shown, option = phone.say("gone"), None
    phone.later(_tapped, str(query.id), shown, chat, getattr(message, "message_id", None), option)


def _tapped(query_id: str, shown: str, chat: str | None, message_id: Any, option: str | None) -> None:
    target = notifier.telegram_target()
    if target is None:
        return
    telegram.answer_button(target[0], query_id, shown)
    if option is not None and chat and message_id is not None:
        picked = telegram.keyboard([[{"text": telegram.label(_say("picked", option=option)), "callback_data": "dealora:picked"}]])
        try:
            telegram.call(target[0], "editMessageReplyMarkup", {"chat_id": chat, "message_id": message_id,
                                                                 "reply_markup": picked}, timeout=notifier.TIMEOUT)
        except telegram.TelegramError:
            logger.info("dealora: could not mark the chosen option on the decision's message", exc_info=True)

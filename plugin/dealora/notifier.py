"""Where a report to the boss goes.

The workbench shows every stored report as a card in the conversation. The boss's phone gets only
what needs them: notices (a buyer is interested, something broke), the daily and weekly reports,
and every decision waiting for them. The phone is Telegram (telegram.py: a button per option),
WhatsApp (whatsapp.py: the options numbered, answered with a number), or both. A channel is a name
and a function that sends one report and says whether it went out.

A push that fails (no network, the bridge down) is tried again by the scheduler for a day; an
answer of hers that could not go out waits in that app's outbox and goes in order.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import Any, Callable, Sequence

logger = logging.getLogger(__name__)

Channel = Callable[[dict[str, Any]], bool]
PUSHED = ("notice", "daily", "weekly")       # completion reports stay in the workbench
RETRY_HOURS = 24
TIMEOUT = 10                                  # a push never holds her up for long; what fails is retried


def telegram_target() -> tuple[str, str] | None:
    """(token, chat) when Telegram is bound, else None."""
    from . import core, telegram
    chat = str(core.setting("telegram_chat") or "").strip()
    if not chat:
        return None
    token = telegram.token_of(core.hermes_home())
    return (token, chat) if token else None


def _telegram() -> tuple[str, str]:
    target = telegram_target()
    if target is None:
        raise RuntimeError("Telegram is not bound")
    return target


def _decision_text(decision: dict[str, Any], channel: str) -> tuple[str, str, str, str]:
    """(title, detail, her suggestion and the deadline, footer)."""
    from . import core, messages
    lang = str(core.setting("language"))
    notes = []
    if decision.get("recommendation"):
        notes.append(messages.text("phone.recommendation", lang, text=decision["recommendation"]))
    if decision.get("deadline"):
        notes.append(messages.text("phone.deadline", lang, when=core.parse_when(decision["deadline"]).strftime("%m-%d %H:%M"),
                                   then=decision.get("default_action") or ""))
    return (messages.text("phone.decision_title", lang, title=decision["title"]), str(decision.get("detail") or "").strip(),
            "\n\n".join(notes), messages.text(f"{channel}.decision_footer", lang))


class Telegram:
    """The boss's Telegram: the plugin's own client for the Bot API."""

    name, since = "telegram", "telegram_since"

    @staticmethod
    def chat() -> str:
        from . import core
        return str(core.setting("telegram_chat") or "").strip()

    @staticmethod
    def bound() -> bool:
        return telegram_target() is not None

    @staticmethod
    def report(title: str, body: str) -> None:
        from . import telegram
        telegram.send(*_telegram(), telegram.text_of(title, body), timeout=TIMEOUT)

    @staticmethod
    def decision(decision: dict[str, Any]) -> None:
        from . import telegram
        title, detail, notes, footer = _decision_text(decision, "telegram")
        options = decision.get("options") or []
        body = "\n\n".join(p for p in (detail, telegram.options_in_full(options), notes) if p)
        telegram.send(*_telegram(), telegram.text_of(title, body, footer),
                      telegram.decision_buttons(decision["id"], options), timeout=TIMEOUT)

    @staticmethod
    def answer(chat: str, text: str) -> None:
        from . import telegram
        token, bound_chat = _telegram()
        telegram.send_answer(token, chat or bound_chat, text, timeout=TIMEOUT)

    @staticmethod
    def plain(text: str) -> None:
        from . import telegram
        telegram.send_plain(*_telegram(), text, timeout=TIMEOUT)


class WhatsApp:
    """The boss's WhatsApp: through the agent runtime, from the number dealora whatsapp linked."""

    name, since = "whatsapp", "whatsapp_since"

    @staticmethod
    def chat() -> str:
        from . import whatsapp
        return whatsapp.boss()

    @staticmethod
    def bound() -> bool:
        return bool(WhatsApp.chat())

    @staticmethod
    def report(title: str, body: str) -> None:
        from . import whatsapp
        whatsapp.send(whatsapp.text_of(title, body))

    @staticmethod
    def decision(decision: dict[str, Any]) -> None:
        from . import whatsapp
        title, detail, notes, footer = _decision_text(decision, "whatsapp")
        whatsapp.send(whatsapp.decision_text(title, detail, decision.get("options") or [], notes, footer),
                      decision=decision["id"])

    @staticmethod
    def answer(chat: str, text: str) -> None:
        from . import whatsapp
        whatsapp.send(whatsapp.from_markdown(text))

    @staticmethod
    def plain(text: str) -> None:
        from . import whatsapp
        whatsapp.send(text, reply=True)


PHONES: dict[str, Any] = {"telegram": Telegram, "whatsapp": WhatsApp}


def _report_on(phone: Any) -> Channel:
    def push(report: dict[str, Any]) -> bool:
        if report.get("kind") not in PUSHED or not phone.bound():
            return False
        phone.report(report["title"], report.get("body") or "")
        return True
    return push


CHANNELS: dict[str, Channel] = {
    "workbench": lambda report: True,      # the stored report is the delivery
    "telegram": _report_on(Telegram),
    "whatsapp": _report_on(WhatsApp),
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

def decision_asked(store: Any, decision: dict[str, Any], channels: Sequence[str] = tuple(PHONES)) -> bool:
    """A new decision for the boss: to each phone bound (or only *channels*), recorded there once
    sent. True when it reached one."""
    reached = False
    for name in channels:
        if PHONES[name].bound() and _decision_on(store, name, decision):
            reached = True
    return reached


def _decision_on(store: Any, name: str, decision: dict[str, Any]) -> bool:
    try:
        PHONES[name].decision(decision)
    except Exception as exc:
        logger.warning("dealora: decision #%s did not go out on %s: %s", decision.get("id"), name, exc)
        return False
    key = f"{name}_decisions"
    pushed = set(json.loads(store.meta_get(key) or "[]"))
    store.meta_set(key, json.dumps(sorted(pushed | {decision["id"]})[-500:]))
    return True


# ---------------------------------------------------------------- her answer, and what did not go out

def answer(store: Any, event: dict[str, Any], text: str) -> bool:
    """Her answer to what the boss wrote from a phone, back to the same app and chat, without the
    workbench's cards. One that cannot go out now is kept and tried again (retry)."""
    from . import core, messages, scrub
    payload = event.get("payload") or {}
    name = str(payload.get("channel") or "")
    if name not in PHONES or not PHONES[name].bound():
        return False
    text = scrub.without_cards(text) or messages.text("phone.no_words", str(core.setting("language")))
    return _send_answer(store, name, str(payload.get("chat") or ""), text, core.now().isoformat(timespec="seconds"))


def _outbox(name: str) -> str:
    return f"{name}_outbox"


def _send_answer(store: Any, name: str, chat: str, text: str, at: str) -> bool:
    try:
        if not PHONES[name].bound():
            raise RuntimeError(f"{name} is no longer bound")
        PHONES[name].answer(chat, text)
        return True
    except Exception as exc:
        logger.warning("dealora: her answer did not go out on %s (kept to try again): %s", name, exc)
        waiting = json.loads(store.meta_get(_outbox(name)) or "[]")
        if not any(item.get("text") == text and item.get("chat") == chat for item in waiting):
            store.meta_set(_outbox(name), json.dumps((waiting + [{"chat": chat, "text": text, "at": at}])[-20:],
                                                     ensure_ascii=False))
        return False


def _keep(store: Any, name: str, item: dict[str, Any]) -> None:
    waiting = json.loads(store.meta_get(_outbox(name)) or "[]")
    store.meta_set(_outbox(name), json.dumps((waiting + [item])[-20:], ensure_ascii=False))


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


def welcome(store: Any) -> bool:
    """WhatsApp's first message, once per binding (dealora whatsapp cannot send it: the bridge runs
    only with her). False while it has not gone out."""
    from . import core, messages, whatsapp
    bound = str(core.setting("whatsapp_since") or "")
    if store.meta_get("whatsapp_welcomed") == bound:
        return True
    try:
        whatsapp.send(messages.text("whatsapp.welcome", str(core.setting("language"))))
    except Exception as exc:
        logger.info("dealora: WhatsApp's first message not out yet: %s", exc)
        return False
    store.meta_set("whatsapp_welcomed", bound)
    return True


def retry(store: Any) -> int:
    """Reports and decisions of the last day that did not reach the boss's phone: send them again,
    app by app. Only those made since that app was bound (telegram_since, whatsapp_since), so
    binding sends no backlog."""
    return sum(_retry_on(store, name) for name in PHONES if PHONES[name].bound())


def _retry_on(store: Any, name: str) -> int:
    from . import core
    if name == "telegram":
        try:
            set_menu()
        except Exception as exc:
            logger.info("dealora: Telegram's command list not set yet: %s", exc)
    elif not welcome(store):
        return 0                               # the bridge is not up yet: the rest waits for it too
    since_at = core.now() - timedelta(hours=RETRY_HOURS)
    try:
        bound = core.parse_when(str(core.setting(PHONES[name].since) or "").strip() or None)
    except ValueError:
        bound = None
    if bound is not None and bound > since_at:
        since_at = bound
    since = since_at.astimezone(core.now().tzinfo).isoformat(timespec="seconds")   # how stored rows write time
    sent = 0
    waiting = json.loads(store.meta_get(_outbox(name)) or "[]")
    if waiting:
        store.meta_set(_outbox(name), "[]")
        for index, item in enumerate(waiting):
            if str(item.get("at") or "") < since:
                continue                       # a day old: the workbench has it, the moment has passed
            if not _send_answer(store, name, str(item.get("chat") or ""), str(item.get("text") or ""), str(item.get("at") or "")):
                for rest in waiting[index + 1:]:   # still down: keep the rest for next time, in order
                    _keep(store, name, rest)
                return sent
            sent += 1
    for report in store.report_list(since=since, limit=50):
        delivered = report.get("delivered") if isinstance(report.get("delivered"), list) else []
        if report["kind"] in PUSHED and name not in delivered:
            try:
                if CHANNELS[name](report):
                    store.report_delivered(report["id"], delivered + [name])
                    sent += 1
            except Exception as exc:
                logger.info("dealora: report #%s still not out on %s: %s", report["id"], name, exc)
                break                          # the network is still down: try the rest next time
    pushed = set(json.loads(store.meta_get(f"{name}_decisions") or "[]"))
    for decision in store.decision_list():
        if decision["id"] not in pushed and str(decision.get("created_at") or "") >= since:
            if not _decision_on(store, name, decision):
                break
            sent += 1
    return sent

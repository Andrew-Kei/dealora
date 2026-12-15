#!/usr/bin/env python3
"""Connect the boss's Telegram: she messages the boss there when something needs them, and the
boss can write to her from anywhere.

    telegrambind.py <profile home> --profile NAME [--lang zh-hant|zh|en]
    telegrambind.py <profile home> --profile NAME --check      ask Telegram once, change nothing (doctor)
    telegrambind.py <profile home> --profile NAME --remove     disconnect Telegram

It says how to make a bot with BotFather, asks for the bot's token and checks it (getMe), then
waits for the boss to press Start in a chat with the bot, to learn who the boss is: nobody else
may write to her. It sends a first message to that chat and saves the token in the profile's .env
as TELEGRAM_BOT_TOKEN, the boss's Telegram id as TELEGRAM_ALLOWED_USERS (the agent runtime lets
nobody else through), and the chat in the plugin's settings. A token in TELEGRAM_BOT_TOKEN is
used instead of asking (Docker, scripts). Where Telegram is blocked, run it with TELEGRAM_PROXY
set (http://host:port): it is saved too, for her to reach Telegram the same way. Standard library
only.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import subprocess  # noqa: E402

from bindkit import NEUTRAL, SETTINGS, Config, Terminal, language, make_terminal, phrase, plugin_part, runtime_has  # noqa: E402

telegram = plugin_part("telegram")
envfile = plugin_part("envfile")
TelegramError = telegram.TelegramError

ALLOWED_ENV = "TELEGRAM_ALLOWED_USERS"
WAIT_SECONDS = 300            # how long to wait for the boss to press Start
POLL_SECONDS = 25             # one long poll
NUDGE_SECONDS = 45            # nothing by then: say a message gets through where a Start may not
TOKEN = re.compile(r"\d{5,}:[A-Za-z0-9_-]{30,}")

TEXT: Dict[str, Dict[str, str]] = {
    "intro": {
        "zh-hant": "連接 Telegram：有事要你決定、客戶有意向、每日總結，她都在 Telegram 上告訴你；請示帶按鈕，點一下就答。你也可以隨時在 Telegram 上找她。",
        "zh": "连接 Telegram：有事要你决定、客户有意向、每日总结，她都在 Telegram 上告诉你；请示带按钮，点一下就答。你也可以随时在 Telegram 上找她。",
        "en": "Connect Telegram: she tells you there when something needs your decision (tap a button to answer), when a "
              "buyer is interested, and how the day went. You can write to her there any time.",
    },
    "make_bot": {
        "zh-hant": "先給她開一個 Telegram 機器人（免費，一分鐘）：",
        "zh": "先给她开一个 Telegram 机器人（免费，一分钟）：",
        "en": "First make her a Telegram bot (free, a minute):",
    },
    "bot_steps": {
        "zh-hant": "在 Telegram 裏打開 @BotFather，發送 /newbot\n給機器人起個名字（比如 Dora），再起一個以 bot 結尾的用戶名\n"
                   "BotFather 會回覆一串 token（像 123456789:AA…），把它複製下來",
        "zh": "在 Telegram 里打开 @BotFather，发送 /newbot\n给机器人起个名字（比如 Dora），再起一个以 bot 结尾的用户名\n"
              "BotFather 会回复一串 token（像 123456789:AA…），把它复制下来",
        "en": "In Telegram, open @BotFather and send /newbot\nGive the bot a name (say, Dora) and a username ending in bot\n"
              "BotFather answers with a token (like 123456789:AA…): copy it",
    },
    "ask_token": {"zh-hant": "機器人的 token", "zh": "机器人的 token", "en": "The bot's token"},
    "not_token": {
        "zh-hant": "這不像機器人的 token（一串數字、一個冒號，再一串字母），請再貼一次。",
        "zh": "这不像机器人的 token（一串数字、一个冒号，再一串字母），请再贴一次。",
        "en": "That does not look like a bot token (digits, a colon, then letters); paste it again.",
    },
    "checking": {"zh-hant": "向 Telegram 核對……", "zh": "向 Telegram 核对……", "en": "Checking with Telegram…"},
    "bad_token": {
        "zh-hant": "Telegram 不認這個 token。在 BotFather 裏 /mybots → 選你的機器人 → API Token，重新複製。",
        "zh": "Telegram 不认这个 token。在 BotFather 里 /mybots → 选你的机器人 → API Token，重新复制。",
        "en": "Telegram does not accept this token. In BotFather: /mybots → your bot → API Token, and copy it again.",
    },
    "no_network": {
        "zh-hant": "這台電腦連不上 Telegram（{detail}）。在中國大陸要經代理：執行 TELEGRAM_PROXY=http://主機:埠 dealora telegram（代理也會存下，她用同一個）。",
        "zh": "这台电脑连不上 Telegram（{detail}）。在中国大陆要经代理：运行 TELEGRAM_PROXY=http://主机:端口 dealora telegram（代理也会存下，她用同一个）。",
        "en": "This computer cannot reach Telegram ({detail}). Where Telegram is blocked it needs a proxy: run "
              "TELEGRAM_PROXY=http://host:port dealora telegram (it is saved for her too).",
    },
    "bot_ok": {"zh-hant": "機器人是 @{username}。", "zh": "机器人是 @{username}。", "en": "The bot is @{username}."},
    "keep_bot": {
        "zh-hant": "現在連着機器人 @{username}，給 {who}。", "zh": "现在连着机器人 @{username}，给 {who}。",
        "en": "Connected now: the bot @{username}, for {who}.",
    },
    "same_bot": {"zh-hant": "用這個機器人", "zh": "用这个机器人", "en": "Keep this bot"},
    "other_bot": {"zh-hant": "換一個機器人", "zh": "换一个机器人", "en": "Use another bot"},
    "open_chat": {
        "zh-hant": "現在在你要收她消息的手機上打開 https://t.me/{username} ，點「開始」（或給它發一句話）。等你 {minutes} 分鐘……",
        "zh": "现在在你要收她消息的手机上打开 https://t.me/{username} ，点「开始」（或给它发一句话）。等你 {minutes} 分钟……",
        "en": "Now, on the phone you want her messages on, open https://t.me/{username} and press Start (or send it "
              "anything). Waiting up to {minutes} min…",
    },
    "nudge": {
        "zh-hant": "還沒收到。已經點過「開始」的話，再給它發一句話（比如「你好」）：在你輸入 token 之前點的「開始」，可能不會傳到這裡。",
        "zh": "还没收到。已经点过「开始」的话，再给它发一句话（比如「你好」）：在你输入 token 之前点的「开始」，可能不会传到这里。",
        "en": "Nothing yet. If you already pressed Start, send it a message too (\"hi\" will do): a Start pressed before "
              "you gave the token may not reach this step.",
    },
    "in_use": {
        "zh-hant": "這個機器人正被另一個程式使用（她自己，或另一個 Hermes）。先停下它（dealora stop），再執行 dealora telegram。",
        "zh": "这个机器人正被另一个程序使用（她自己，或另一个 Hermes）。先停下它（dealora stop），再运行 dealora telegram。",
        "en": "Another program is using this bot right now (she is, or another Hermes). Stop it first (dealora stop), then "
              "run dealora telegram again.",
    },
    "hook_set": {
        "zh-hant": "這個機器人設了 webhook，收不到消息。在 BotFather 裏換一個新機器人，或先刪掉它的 webhook。",
        "zh": "这个机器人设了 webhook，收不到消息。在 BotFather 里换一个新机器人，或先删掉它的 webhook。",
        "en": "This bot has a webhook set, so messages do not reach it here. Use a new bot, or delete its webhook first.",
    },
    "waited": {
        "zh-hant": "{minutes} 分鐘內沒有收到消息。準備好了再執行 dealora telegram。",
        "zh": "{minutes} 分钟内没有收到消息。准备好了再运行 dealora telegram。",
        "en": "No message reached the bot within {minutes} min. Run dealora telegram again when you are ready.",
    },
    "group": {
        "zh-hant": "那是群組裏的消息；請在和機器人的單獨對話裏發。",
        "zh": "那是群组里的消息；请在和机器人的单独对话里发。",
        "en": "That came from a group; write to the bot in a private chat.",
    },
    "is_it_you": {"zh-hant": "收到 {who} 的消息。這是你嗎？", "zh": "收到 {who} 的消息。这是你吗？",
                  "en": "A message came from {who}. Is this you?"},
    "yes_me": {"zh-hant": "是我", "zh": "是我", "en": "Yes, me"},
    "not_me": {"zh-hant": "不是，再等", "zh": "不是，再等", "en": "No, keep waiting"},
    "welcome": {
        "zh-hant": "{name}你好，我是 Dora。有事要你決定、客戶有意向、每日總結，我都會在這裏告訴你。"
                   "有事隨時打字給我；/help 看我還能做甚麼。",
        "zh": "{name}你好，我是 Dora。有事要你决定、客户有意向、每日总结，我都会在这里告诉你。"
              "有事随时打字给我；/help 看我还能做什么。",
        "en": "Hello {name}, this is Dora. I will tell you here when something needs your decision, when a buyer is "
              "interested, and how the day went. Write to me any time; /help shows what else I can do.",
    },
    "welcome_failed": {
        "zh-hant": "第一條消息沒發出去（{detail}），先存下設定；她啟動後會再試。",
        "zh": "第一条消息没发出去（{detail}），先存下设置；她启动后会再试。",
        "en": "The first message did not go out ({detail}); saving anyway, she tries again once she runs.",
    },
    "saving": {"zh-hant": "保存……", "zh": "保存……", "en": "Saving…"},
    "bound": {
        "zh-hant": "Telegram 連好了：@{username} → {who}。", "zh": "Telegram 连好了：@{username} → {who}。",
        "en": "Telegram is connected: @{username} → {who}.",
    },
    "not_saved": {"zh-hant": "Telegram 沒有連上，甚麼也沒改。", "zh": "Telegram 没有连上，什么也没改。",
                  "en": "Telegram is not connected; nothing was changed."},
    "check_none": {"zh-hant": "還沒有連接 Telegram（dealora telegram）", "zh": "还没有连接 Telegram（dealora telegram）",
                   "en": "Telegram is not connected (dealora telegram)"},
    "check_ok": {"zh-hant": "Telegram：@{username} 可以給你發消息", "zh": "Telegram：@{username} 可以给你发消息",
                 "en": "Telegram: @{username} can message you"},
    "check_failed": {"zh-hant": "Telegram：{problem}", "zh": "Telegram：{problem}", "en": "Telegram: {problem}"},
    "blocked": {
        "zh-hant": "機器人給你發不了消息（你停用了它，或刪了對話）。在 Telegram 裏打開它點「開始」，或執行 dealora telegram。",
        "zh": "机器人给你发不了消息（你停用了它，或删了对话）。在 Telegram 里打开它点「开始」，或运行 dealora telegram。",
        "en": "The bot cannot message you (you stopped it or deleted the chat). Open it in Telegram and press Start, or run "
              "dealora telegram.",
    },
    "removed": {"zh-hant": "Telegram 已斷開。", "zh": "Telegram 已断开。", "en": "Telegram is disconnected."},
    "installing": {
        "zh-hant": "給她裝上 Telegram 要用的組件（python-telegram-bot，只裝這一次）……",
        "zh": "给她装上 Telegram 要用的组件（python-telegram-bot，只装这一次）……",
        "en": "Installing the part she needs for Telegram (python-telegram-bot, this once)…",
    },
    "installed": {"zh-hant": "裝好了。", "zh": "装好了。", "en": "Installed."},
    "install_failed": {
        "zh-hant": "沒裝上（{detail}）。她啟動時會自己再裝；也可以執行 dealora hermes pm install --extra telegram。",
        "zh": "没装上（{detail}）。她启动时会自己再装；也可以运行 dealora hermes pm install --extra telegram。",
        "en": "It did not install ({detail}). She tries again when she starts; or run dealora hermes pm install --extra "
              "telegram.",
    },
}


def say(key: str, lang: str, **values: Any) -> str:
    return phrase(TEXT, key, lang, **values)


def who(user: Dict[str, Any]) -> str:
    name = " ".join(str(user.get(part) or "").strip() for part in ("first_name", "last_name")).strip()
    handle = f"@{user['username']}" if user.get("username") else ""
    if name and handle:
        return f"{name} ({handle})"
    return name or handle or str(user.get("id"))


def explain(exc: Exception, lang: str) -> str:
    kind = getattr(exc, "kind", "")
    if kind == "auth":
        return say("bad_token", lang)
    if kind in ("connect", "timeout"):
        return say("no_network", lang, detail=getattr(exc, "detail", str(exc)))
    if kind == "conflict":
        return say("in_use", lang)
    if kind == "blocked":
        return say("blocked", lang)
    return str(getattr(exc, "detail", exc))


# ---------------------------------------------------------------- who the boss is

def wait_for_boss(token: str, lang: str, ui: Any, call: Callable[..., Any], wait: float,
                  clock: Callable[[], float] = time.monotonic) -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """The first private message to the bot that the person at the terminal says is theirs:
    (user, chat), or None when nobody wrote in time. Every message read is marked read, so the
    runtime does not answer the /start later."""
    try:
        call(token, "deleteWebhook", {})        # a bot with a webhook gets no messages by polling (the runtime polls too)
    except TelegramError as exc:
        if exc.kind in ("auth", "connect", "timeout"):
            raise
    began = clock()
    deadline, offset, nudged = began + wait, 0, False
    while clock() < deadline:
        if not nudged and clock() - began >= NUDGE_SECONDS:
            nudged = True                   # seen in acceptance: a Start pressed early never came, a message did
            ui.say("  " + say("nudge", lang))
        poll = max(1, min(POLL_SECONDS, int(deadline - clock())))
        try:
            updates = call(token, "getUpdates", {"offset": offset, "timeout": poll, "allowed_updates": ["message"]},
                           timeout=poll + 15)
        except TelegramError as exc:
            if exc.kind == "conflict" and "webhook" in exc.detail.lower():
                raise TelegramError("webhook", exc.detail) from None
            raise
        for update in updates or []:
            offset = max(offset, int(update.get("update_id", 0)) + 1)
            message = update.get("message") or {}
            user, chat = message.get("from") or {}, message.get("chat") or {}
            if not user or user.get("is_bot"):
                continue
            if chat.get("type") != "private":
                ui.warn(say("group", lang))
                continue
            if ui.choose(say("is_it_you", lang, who=who(user)), [say("yes_me", lang), say("not_me", lang)], 0) == 0:
                call(token, "getUpdates", {"offset": offset, "timeout": 0})       # mark it read
                return user, chat
    return None


# ---------------------------------------------------------------- connecting

def current(home: Path, config: Any) -> Tuple[str, str]:
    """(token, chat) as saved, either may be empty."""
    token = envfile.read_env_file(home / ".env").get(telegram.TOKEN_ENV, "").strip()
    return token, str(config.settings().get("telegram_chat") or "").strip()


def save(home: Path, config: Any, token: str, user: Dict[str, Any], chat: Dict[str, Any]) -> None:
    """The token and the one person allowed into the profile's .env (first: the step that can only
    fail locally), then the chat into the plugin's settings."""
    envfile.write_env_value(home / ".env", telegram.TOKEN_ENV, token)
    envfile.write_env_value(home / ".env", ALLOWED_ENV, str(user["id"]))
    if os.environ.get(telegram.PROXY_ENV, "").strip():
        envfile.write_env_value(home / ".env", telegram.PROXY_ENV, os.environ[telegram.PROXY_ENV].strip())
    config.set(SETTINGS + "telegram_chat", str(chat["id"]))
    config.set(SETTINGS + "telegram_since", datetime.now(timezone.utc).isoformat(timespec="seconds"))


def bind(home: Path, config: Any, lang: str, ui: Any, token: Optional[str] = None,
         call: Callable[..., Any] = telegram.call, wait: float = WAIT_SECONDS) -> bool:
    ui.say(say("intro", lang))
    ui.say()
    telegram.use_proxy(os.environ.get(telegram.PROXY_ENV) or telegram.proxy_of(home))
    saved, _ = current(home, config)
    given = token or os.environ.get(telegram.TOKEN_ENV, "").strip()
    bot = None
    if not given and saved:
        try:
            bot = call(saved, "getMe")
        except TelegramError:
            bot = None
        if bot and ui.choose(say("keep_bot", lang, username=bot.get("username"), who=saved_who(home)),
                             [say("same_bot", lang), say("other_bot", lang)], 0) == 0:
            given = saved
        else:
            bot = None
    if not given:
        ui.say("  " + say("make_bot", lang))
        for number, step in enumerate(say("bot_steps", lang).splitlines(), 1):
            ui.say(f"    {number}. {step}")
        ui.say()
    refused = 0
    while bot is None:
        if not given:
            given = re.sub(r"\s+", "", ui.secret(say("ask_token", lang)))
            if not given:
                ui.say("  " + say("not_saved", lang))
                return False
            if not TOKEN.fullmatch(given):
                ui.bad(say("not_token", lang))
                given = ""
                continue
        ui.say("  " + say("checking", lang))
        try:
            bot = call(given, "getMe")
        except TelegramError as exc:
            ui.bad(explain(exc, lang))
            refused += 1
            if exc.kind != "auth" or refused >= 3:
                ui.say("  " + say("not_saved", lang))
                return False
            given = ""
            continue
        ui.ok(say("bot_ok", lang, username=bot.get("username")))

    username = str(bot.get("username") or "")
    ui.say()
    ui.say("  " + say("open_chat", lang, username=username, minutes=max(1, round(wait / 60))))
    try:
        found = wait_for_boss(given, lang, ui, call, wait)
    except TelegramError as exc:
        ui.bad(say("hook_set", lang) if exc.kind == "webhook" else explain(exc, lang))
        ui.say("  " + say("not_saved", lang))
        return False
    if found is None:
        ui.bad(say("waited", lang, minutes=max(1, round(wait / 60))))
        ui.say("  " + say("not_saved", lang))
        return False
    user, chat = found
    try:
        call(given, "sendMessage", {"chat_id": chat["id"], "text": say("welcome", lang, name=user.get("first_name") or "")})
    except TelegramError as exc:
        ui.warn(say("welcome_failed", lang, detail=exc.detail))
    ui.say("  " + say("saving", lang))
    save(home, config, given, user, chat)
    _remember_who(home, who(user))
    ui.ok(say("bound", lang, username=username, who=who(user)))
    return True


def _who_file(home: Path) -> Path:
    return home / "plugin-data" / "dealora" / "telegram-boss.txt"


def _remember_who(home: Path, name: str) -> None:
    """The boss's Telegram name, for the next run to show (the id alone says nothing)."""
    path = _who_file(home)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name + "\n", encoding="utf-8")
    except OSError:
        pass


def saved_who(home: Path) -> str:
    try:
        return _who_file(home).read_text(encoding="utf-8").strip() or "?"
    except OSError:
        allowed = envfile.read_env_file(home / ".env").get(ALLOWED_ENV, "")
        return allowed or "?"


def check(home: Path, config: Any, lang: str, ui: Any, call: Callable[..., Any] = telegram.call) -> bool:
    """For dealora doctor: the token works and the bot can still reach the boss's chat."""
    token, chat = current(home, config)
    if not token or not chat:
        ui.warn(say("check_none", lang))
        return False
    telegram.use_proxy(os.environ.get(telegram.PROXY_ENV) or telegram.proxy_of(home))
    try:
        bot = call(token, "getMe")
        call(token, "getChat", {"chat_id": chat})
    except TelegramError as exc:
        ui.bad(say("check_failed", lang, problem=explain(exc, lang)))
        return False
    ui.ok(say("check_ok", lang, username=bot.get("username")))
    return True


def remove(home: Path, config: Any, lang: str, ui: Any) -> bool:
    envfile.write_env_value(home / ".env", telegram.TOKEN_ENV, "")
    envfile.write_env_value(home / ".env", ALLOWED_ENV, "")
    for key in ("telegram_chat", "telegram_since"):
        if key in config.settings():
            config.unset(SETTINGS + key)
    ui.ok(say("removed", lang))
    return True


def ensure_runtime(hermes: str, lang: str, ui: Any, has: Callable[[str, str], bool] = runtime_has,
                   run: Callable[..., Any] = subprocess.run) -> bool:
    """The runtime's Telegram adapter needs python-telegram-bot, an optional part it would otherwise
    fetch at her next start (and only use after one more). Installed now, through its own command."""
    if not hermes or has(hermes, "telegram"):
        return True
    ui.say("  " + say("installing", lang))
    try:
        done = run([hermes, "pm", "install", "--extra", "telegram"], cwd=NEUTRAL, capture_output=True, text=True,
                   timeout=900)
    except (OSError, subprocess.SubprocessError) as exc:
        ui.warn(say("install_failed", lang, detail=str(exc)[:200]))
        return False
    if done.returncode != 0:
        tail = " ".join((done.stderr or done.stdout or "").strip().splitlines()[-1:])[:200]
        ui.warn(say("install_failed", lang, detail=tail or f"exit {done.returncode}"))
        return False
    ui.ok(say("installed", lang))
    return True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("home", type=Path, help="the employee's profile home")
    parser.add_argument("--profile", required=True, help="the employee's profile name")
    parser.add_argument("--lang", help="zh-hant, zh or en (default: from the terminal's language)")
    parser.add_argument("--check", action="store_true", help="ask Telegram once with what is saved; change nothing")
    parser.add_argument("--remove", action="store_true", help="disconnect Telegram")
    args = parser.parse_args(argv)
    hermes = os.environ.get("HERMES") or ""
    if not hermes:
        print("telegrambind: HERMES (the agent runtime's command) is not set; run it as dealora telegram", file=sys.stderr)
        return 2
    home, lang = args.home.expanduser(), language(args.lang)
    config = Config(hermes, args.profile)
    if args.check:
        return 0 if check(home, config, lang, Terminal()) else 1
    if args.remove:
        return 0 if remove(home, config, lang, Terminal()) else 1
    ui = make_terminal(hermes)
    try:
        if not bind(home, config, lang, ui):
            return 1
        ensure_runtime(hermes, lang, ui)
        return 0
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())

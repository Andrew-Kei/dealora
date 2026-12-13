"""Connecting the boss's Telegram: the token is checked, the boss is found by the Start they press,
and the token, the one person allowed and the chat are saved. Telegram is a fake here."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

import telegrambind  # noqa: E402
from test_wizard import FakeConfig, Script  # noqa: E402

S = telegrambind.SETTINGS
TOKEN = "123456789:AAH" + "x" * 32
BOSS = {"id": 501, "is_bot": False, "first_name": "Leon", "last_name": "Xu", "username": "leonx"}


class FakeTelegram:
    """The Bot API: a good token, a bot called dora_bot, and messages that arrive on getUpdates."""

    def __init__(self, updates=(), fail=None):
        self.updates, self.fail, self.calls = list(updates), fail, []

    def __call__(self, token, method, params=None, timeout=20):
        self.calls.append((method, dict(params or {})))
        if self.fail is not None:
            raise self.fail
        if token != TOKEN:
            raise telegrambind.TelegramError("auth", "Unauthorized")
        if method == "getMe":
            return {"id": 9, "is_bot": True, "username": "dora_bot"}
        if method == "getUpdates":
            offset = params.get("offset", 0)
            waiting = [u for u in self.updates if u["update_id"] >= offset]
            if params.get("timeout"):
                self.updates = [u for u in self.updates if u not in waiting[:1]]
                return waiting[:1]
            return []
        return {"ok": True}

    def sent(self):
        return [params for method, params in self.calls if method == "sendMessage"]


def private(update_id, user, text="/start"):
    return {"update_id": update_id, "message": {"from": user, "chat": {"id": user["id"], "type": "private"}, "text": text}}


@pytest.fixture(autouse=True)
def no_env_token(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_PROXY", raising=False)
    yield
    telegrambind.telegram.use_proxy("")


def env(home):
    return telegrambind.envfile.read_env_file(home / ".env")


def test_the_boss_is_found_by_the_start_they_press_and_everything_is_saved(tmp_path):
    stranger = {"id": 77, "is_bot": False, "first_name": "Someone"}
    group = {"update_id": 11, "message": {"from": BOSS, "chat": {"id": -100, "type": "group"}, "text": "hi"}}
    fake = FakeTelegram([private(10, stranger), group, private(12, BOSS)])
    config, ui = FakeConfig(), Script(choices=[1, 0], answers=[])
    ui.secrets = ["not a token", " " + TOKEN + " "]
    ui.secret = lambda prompt: ui.secrets.pop(0)
    assert telegrambind.bind(tmp_path, config, "en", ui, call=fake, wait=60)

    assert env(tmp_path)["TELEGRAM_BOT_TOKEN"] == TOKEN and env(tmp_path)["TELEGRAM_ALLOWED_USERS"] == "501"
    assert config.values[S + "telegram_chat"] == "501" and config.values[S + "telegram_since"]
    shown = "\n".join(ui.lines)
    assert "@BotFather" in shown and "does not look like a bot token" in shown and "https://t.me/dora_bot" in shown
    assert "group" in shown and "Telegram is connected: @dora_bot → Leon Xu (@leonx)." in shown
    welcome = fake.sent()[-1]
    assert welcome["chat_id"] == 501 and welcome["text"].startswith("Hello Leon, this is Dora.")
    assert ("getUpdates", {"offset": 13, "timeout": 0}) in fake.calls      # the Start is marked read
    assert telegrambind.saved_who(tmp_path) == "Leon Xu (@leonx)"


def test_when_nothing_comes_the_boss_is_told_once_to_send_a_message(tmp_path):
    # In acceptance a Start pressed before the token was given never reached the wizard; a message did.
    now = [0.0]

    class Quiet(FakeTelegram):
        def __call__(self, token, method, params=None, timeout=20):
            if method == "getUpdates" and params.get("timeout"):
                now[0] += params["timeout"]
                if now[0] < 100:
                    return []
            return super().__call__(token, method, params, timeout)

    ui = Script(choices=[0])
    user, chat = telegrambind.wait_for_boss(TOKEN, "en", ui, Quiet([private(12, BOSS, "hi")]), 300, clock=lambda: now[0])
    assert user["id"] == 501 and chat["id"] == 501
    assert [line for line in ui.lines if "If you already pressed Start" in line] == [
        '  Nothing yet. If you already pressed Start, send it a message too ("hi" will do): a Start pressed before '
        "you gave the token may not reach this step."]


def test_a_refused_token_is_asked_again_and_nothing_is_saved_without_the_boss(tmp_path):
    fake = FakeTelegram([])
    config, ui = FakeConfig(), Script()
    secrets = ["999999:" + "y" * 35, TOKEN]
    ui.secret = lambda prompt: secrets.pop(0)
    assert not telegrambind.bind(tmp_path, config, "en", ui, call=fake, wait=1)
    shown = "\n".join(ui.lines)
    assert "does not accept this token" in shown and "No message reached the bot within 1 min." in shown
    assert "nothing was changed" in shown
    assert not (tmp_path / ".env").exists() and config.values == {}


def test_no_network_or_a_bot_in_use_stops_with_what_to_do(tmp_path):
    for error, words in ((telegrambind.TelegramError("connect", "timed out"), "TELEGRAM_PROXY=http://host:port"),):
        ui = Script()
        ui.secret = lambda prompt: TOKEN
        assert not telegrambind.bind(tmp_path, FakeConfig(), "en", ui, call=FakeTelegram(fail=error), wait=1)
        assert words in "\n".join(ui.lines)

    class InUse(FakeTelegram):
        def __call__(self, token, method, params=None, timeout=20):
            if method == "getUpdates":
                raise telegrambind.TelegramError("conflict", "Conflict: terminated by other getUpdates request")
            return super().__call__(token, method, params, timeout)

    ui = Script()
    ui.secret = lambda prompt: TOKEN
    assert not telegrambind.bind(tmp_path, FakeConfig(), "en", ui, call=InUse(), wait=30)
    assert "dealora stop" in "\n".join(ui.lines) and not (tmp_path / ".env").exists()


def test_a_bound_bot_is_kept_the_boss_found_again_and_the_check_says_so(tmp_path):
    config = FakeConfig()
    telegrambind.envfile.write_env_value(tmp_path / ".env", "TELEGRAM_BOT_TOKEN", TOKEN)
    config.set(S + "telegram_chat", "501")
    fake = FakeTelegram([private(20, BOSS, "hello")])
    ui = Script(choices=[0, 0])
    ui.secret = lambda prompt: pytest.fail("the kept bot needs no token")
    assert telegrambind.bind(tmp_path, config, "zh", ui, call=fake, wait=60)
    assert "现在连着机器人 @dora_bot" in "\n".join(ui.lines)

    ui = Script()
    assert telegrambind.check(tmp_path, config, "en", ui, call=fake)
    assert ui.lines[-1] == "Telegram: @dora_bot can message you" and fake.sent()[-1]["text"].startswith("你好") is False

    blocked = FakeTelegram(fail=telegrambind.TelegramError("blocked", "Forbidden: bot was blocked by the user"))
    ui = Script()
    assert not telegrambind.check(tmp_path, config, "en", ui, call=blocked)
    assert "press Start" in ui.lines[-1]

    assert telegrambind.remove(tmp_path, config, "en", Script())
    assert env(tmp_path)["TELEGRAM_BOT_TOKEN"] == "" and S + "telegram_chat" not in config.values
    ui = Script()
    assert not telegrambind.check(tmp_path, config, "en", ui)
    assert "not connected" in ui.lines[-1]


def test_a_token_in_the_environment_is_used_without_asking(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    ui = Script(choices=[0])
    ui.secret = lambda prompt: pytest.fail("the token was given")
    assert telegrambind.bind(tmp_path, FakeConfig(), "zh-hant", ui, call=FakeTelegram([private(1, BOSS)]), wait=60)
    assert "Telegram 連好了：@dora_bot → Leon Xu (@leonx)。" in "\n".join(ui.lines)


def test_a_proxy_given_for_telegram_is_used_and_saved_for_her(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_PROXY", "http://127.0.0.1:7890")
    ui = Script(choices=[0])
    ui.secret = lambda prompt: TOKEN
    assert telegrambind.bind(tmp_path, FakeConfig(), "en", ui, call=FakeTelegram([private(3, BOSS)]), wait=60)
    assert telegrambind.telegram.PROXY == "http://127.0.0.1:7890"
    assert env(tmp_path)["TELEGRAM_PROXY"] == "http://127.0.0.1:7890"


def test_the_runtimes_telegram_part_is_installed_once_through_its_own_command(tmp_path):
    ran = []

    class Done:
        returncode, stdout, stderr = 0, "", ""

    def run(command, **kw):
        ran.append(command)
        return Done()

    ui = Script()
    assert telegrambind.ensure_runtime("/x/hermes", "en", ui, has=lambda hermes, package: True, run=run) and ran == []
    assert telegrambind.ensure_runtime("/x/hermes", "en", ui, has=lambda hermes, package: False, run=run)
    assert ran == [["/x/hermes", "pm", "install", "--extra", "telegram"]] and ui.lines[-1] == "Installed."
    Done.returncode, Done.stderr = 1, "resolver failed\nno network"
    assert not telegrambind.ensure_runtime("/x/hermes", "en", ui, has=lambda hermes, package: False, run=run)
    assert "It did not install (no network)" in ui.lines[-1]

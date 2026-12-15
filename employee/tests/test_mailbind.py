"""Binding the owner's mailbox: which steps are shown, what is checked, what is saved, and what is not."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
sys.path.insert(0, str(HERE))

import mailbind  # noqa: E402
from mailbind import MailError, providers  # noqa: E402

S = mailbind.SETTINGS


class FakeConfig:
    def __init__(self, **settings):
        self.values = {S + key: value for key, value in settings.items()}

    def settings(self):
        return {key[len(S):]: value for key, value in self.values.items() if key.startswith(S)}

    def set(self, key, value):
        self.values[key] = str(value)

    def unset(self, key):
        self.values.pop(key, None)


class Script:
    """The terminal: answers come from lists; everything shown is kept."""

    def __init__(self, answers=(), secrets=()):
        self.answers, self.secrets, self.lines = list(answers), list(secrets), []

    def say(self, text=""):
        self.lines.append(text)

    ok = bad = warn = say

    def ask(self, prompt, default=""):
        self.lines.append(f"? {prompt} [{default}]")
        answer = self.answers.pop(0)
        return answer or default

    def secret(self, prompt):
        self.lines.append(f"? {prompt}")
        return self.secrets.pop(0)

    @property
    def text(self):
        return "\n".join(self.lines)


class Server:
    """Both mail servers. *refuse* holds the MailErrors the next sign-ins get."""

    def __init__(self, monkeypatch):
        self.refuse, self.sent, self.logins = [], [], []
        self.inbox_has_test = True
        client = mailbind.client
        monkeypatch.setattr(client, "smtp_check", self.smtp_check)
        monkeypatch.setattr(client, "imap_connect", self.imap_connect)
        monkeypatch.setattr(client, "imap_close", lambda conn: None)
        monkeypatch.setattr(client, "sent_folder", lambda conn: "[Gmail]/Sent Mail")
        monkeypatch.setattr(client, "send", lambda account, msg, to: self.sent.append((msg, to)))
        monkeypatch.setattr(client, "find_message_id",
                            lambda conn, folder, mid: self.inbox_has_test and folder == "INBOX"
                            and any(m["Message-ID"] == mid for m, _ in self.sent))

    def smtp_check(self, account):
        self.logins.append(("smtp", account.password))
        if self.refuse:
            raise self.refuse.pop(0)

    def imap_connect(self, account):
        self.logins.append(("imap", account.password))
        return object()


@pytest.fixture
def server(monkeypatch):
    monkeypatch.delenv("EMAIL_PASSWORD", raising=False)
    return Server(monkeypatch)


def bind(tmp_path, ui, config=None, **kwargs):
    config = config or FakeConfig()
    done = mailbind.bind(tmp_path, config, "zh", ui, wait=0, sleep=lambda s: None, **kwargs)
    return done, config


def env(tmp_path):
    return mailbind.mail.read_env_file(tmp_path / ".env")


def test_a_gmail_mailbox_is_checked_and_saved(tmp_path, server):
    ui = Script(answers=["boss@gmail.com"], secrets=["abcd efgh ijkl mnop"])
    done, config = bind(tmp_path, ui)
    assert done
    assert "Gmail" in ui.text and "https://myaccount.google.com/apppasswords" in ui.text and "应用专用密码" in ui.text
    assert server.logins == [("smtp", "abcdefghijklmnop"), ("imap", "abcdefghijklmnop")]   # spaces dropped
    [(test, to)] = server.sent
    assert to == ["boss@gmail.com"] and test["Subject"] == "Dealora 测试信"
    assert "在收件箱读到了这封测试信" in ui.text and "邮箱绑好了：boss@gmail.com" in ui.text
    assert env(tmp_path)["EMAIL_PASSWORD"] == "abcdefghijklmnop"
    assert os.name == "nt" or (tmp_path / ".env").stat().st_mode & 0o777 == 0o600   # POSIX modes
    assert config.values == {S + "mail_address": "boss@gmail.com", S + "mail_provider": "gmail",
                             "platforms.email.enabled": "false"}


def test_a_microsoft_mailbox_is_turned_away_before_any_password(tmp_path, server):
    ui = Script(answers=["boss@outlook.com"])
    done, config = bind(tmp_path, ui)
    assert not done and "这一版绑不上" in ui.text and "微软" in ui.text
    assert server.logins == [] and config.values == {} and not (tmp_path / ".env").exists()


def test_a_refused_password_says_what_the_service_wants_and_may_be_typed_again(tmp_path, server):
    server.refuse = [MailError("auth", "535 Login fail", "smtp")]
    ui = Script(answers=["boss@qq.com"], secrets=["my-qq-password", "abcdefghijklmnop"])
    done, _ = bind(tmp_path, ui)
    assert done and "服务器不接受这个授权码。这里要的是开启 IMAP/SMTP 时拿到的授权码" in ui.text
    assert env(tmp_path)["EMAIL_PASSWORD"] == "abcdefghijklmnop"


def test_three_refusals_stop_before_the_mailbox_gets_locked(tmp_path, server):
    server.refuse = [MailError("auth", "535", "smtp") for _ in range(3)]
    ui = Script(answers=["boss@163.com"], secrets=["a", "b", "c"])
    done, config = bind(tmp_path, ui)
    assert not done and "连续 3 次都不行" in ui.text and "没有保存" in ui.text
    assert config.values == {} and not (tmp_path / ".env").exists()


def test_a_network_problem_is_not_asked_again(tmp_path, server):
    server.refuse = [MailError("connect", "Connection refused", "smtp")]
    ui = Script(answers=["boss@gmail.com"], secrets=["abcdefghijklmnop"])
    done, _ = bind(tmp_path, ui)
    assert not done and "连不上（Connection refused）" in ui.text and "放行 465 端口" in ui.text
    assert len(server.logins) == 1


def test_a_company_domain_on_an_unknown_host_saves_its_servers(tmp_path, server, monkeypatch):
    monkeypatch.setattr(mailbind, "smtp_port_for", lambda host: 587)
    guess = providers.Guess("li@bakery.example", "bakery.example", None, ("mx.host.example",),
                            "mail.bakery.example", "mail.bakery.example")
    ui = Script(answers=["li@bakery.example", "", ""], secrets=["secret pass"])
    done, config = bind(tmp_path, ui, config=FakeConfig(mail_provider="gmail", mail_login="old"),
                        identify=lambda address: guess)
    assert done and "认不出 bakery.example" in ui.text
    assert config.values == {
        S + "mail_address": "li@bakery.example", S + "mail_imap_host": "mail.bakery.example", S + "mail_imap_port": "993",
        S + "mail_smtp_host": "mail.bakery.example", S + "mail_smtp_port": "587", S + "mail_smtp_security": "starttls",
        "platforms.email.enabled": "false"}
    assert env(tmp_path)["EMAIL_PASSWORD"] == "secret pass"           # only Google's spaces are dropped


def test_a_test_email_that_does_not_arrive_is_only_a_warning(tmp_path, server):
    server.inbox_has_test = False
    ui = Script(answers=["boss@gmail.com"], secrets=["abcdefghijklmnop"])
    done, _ = bind(tmp_path, ui)
    assert done and "一分钟内没在收件箱找到测试信" in ui.text


def test_binding_again_keeps_the_other_secrets(tmp_path, server):
    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=sk-1\nEMAIL_PASSWORD=old\n", encoding="utf-8")
    ui = Script(answers=[""], secrets=["abcdefghijklmnop"])
    done, _ = bind(tmp_path, ui, config=FakeConfig(mail_address="boss@gmail.com", mail_provider="gmail"))
    assert done and "? 你的邮箱地址 [boss@gmail.com]" in ui.text
    assert env(tmp_path) == {"DEEPSEEK_API_KEY": "sk-1", "EMAIL_PASSWORD": "abcdefghijklmnop"}


def test_check_signs_in_with_what_is_saved(tmp_path, server):
    ui = Script()
    assert not mailbind.check(tmp_path, FakeConfig(), "en", ui) and "no mailbox bound" in ui.text
    (tmp_path / ".env").write_text("EMAIL_PASSWORD=abcdefghijklmnop\n", encoding="utf-8")
    config = FakeConfig(mail_address="boss@gmail.com", mail_provider="gmail")
    assert mailbind.check(tmp_path, config, "en", ui) and "both servers accept the sign-in" in ui.text
    server.refuse = [MailError("auth", "535", "smtp")]
    assert not mailbind.check(tmp_path, config, "en", ui) and "The server refused this app password." in ui.text

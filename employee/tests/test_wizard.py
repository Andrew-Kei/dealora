"""The setup wizard: which steps it asks and in what order, what each saves, and what it leaves alone."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
sys.path.insert(0, str(HERE))

import onboard  # noqa: E402
import wizard  # noqa: E402

S = wizard.SETTINGS


class FakeConfig:
    """The runtime's settings as `config get/set/unset` treat them."""

    def __init__(self):
        self.values = {}

    def set(self, key, value):
        self.values[key] = str(value)

    def unset(self, key):
        for name in [k for k in self.values if k == key or k.startswith(key + ".")]:
            del self.values[name]

    def block(self, prefix):
        prefix = prefix.rstrip(".") + "."
        return {k[len(prefix):]: v for k, v in self.values.items() if k.startswith(prefix) and "." not in k[len(prefix):]}

    def settings(self):
        return self.block(S)


class Script:
    """The terminal: choices and answers from lists (None takes the default); all shown is kept."""

    def __init__(self, choices=(), answers=()):
        self.choices, self.answers, self.lines, self.steps, self.cards = list(choices), list(answers), [], [], []

    def say(self, text=""):
        self.lines.append(text)

    ok = bad = warn = hint = say

    def card(self, title, rows):
        self.cards.append((title, list(rows)))

    def step(self, number, total, title):
        self.steps.append((number, total, title))

    def ask(self, prompt, default="", edit=False):
        self.lines.append(f"? {prompt} [{default}]")
        answer = self.answers.pop(0)
        return default if answer is None else answer

    def secret(self, prompt):
        raise AssertionError("the wizard's own steps ask for no secret")

    def choose(self, prompt, options, default=0):
        self.lines.append(f"? {prompt}: " + " | ".join(options))
        picked = self.choices.pop(0)
        return default if picked is None else picked


class Fakes:
    """Her model, the mailbox and the service manager, as the wizard reaches them."""

    def __init__(self, home, config, root):
        self.home, self.config, self.calls, self.installed = home, config, [], []
        self.manager = type("Manager", (), {"kind": "launchd", "file": root / "agent.plist"})()

    def model_session(self, home, config, lang, ui):
        fakes = self

        class Session:
            def run(self):
                fakes.calls.append(("model", lang))
                config.set("model.provider", "deepseek")
                config.set("model.default", "deepseek-flash")
                wizard.modelbind.envfile.write_env_value(home / ".env", "DEEPSEEK_API_KEY", "sk-test")
                return True
        return Session()

    def bind_mail(self, home, config, lang, ui, address=None):
        self.calls.append(("mail", lang))
        config.set(S + "mail_address", "boss@gmail.com")
        config.set(S + "mail_provider", "gmail")
        wizard.modelbind.envfile.write_env_value(home / ".env", "EMAIL_PASSWORD", "abcdabcdabcdabcd")
        return True

    def bind_whatsapp(self, home, config, lang, ui, hermes):
        self.calls.append(("whatsapp", lang))
        config.set(S + "whatsapp_chat", "+85291234567")
        return True

    def bind_telegram(self, home, config, lang, ui):
        self.calls.append(("telegram", lang))
        wizard.telegrambind.envfile.write_env_value(home / ".env", "TELEGRAM_BOT_TOKEN", "123456789:" + "x" * 35)
        config.set(S + "telegram_chat", "501")
        wizard.telegrambind._remember_who(home, "Mei Tan (@mei)")
        return True

    def install_service(self, root, profile, hermes, start=True):
        self.installed.append((root, profile, start))
        return self.manager


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(onboard, "_account_name", lambda: "")
    monkeypatch.setenv("LANG", "en_US.UTF-8")                        # the language offered first
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("EMAIL_PASSWORD", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    root = tmp_path / "hermes"
    home = root / "profiles" / "dora"
    home.mkdir(parents=True)
    config = FakeConfig()
    fakes = Fakes(home, config, root)

    def make(ui, again=False, answers=None, docker=False, language_given=False):
        return wizard.Wizard(home, "dora", config, ui, answers if answers is not None else onboard.load_answers(home),
                             again=again, docker=docker, language_given=language_given, model_session=fakes.model_session,
                             bind_mail=fakes.bind_mail, bind_telegram=fakes.bind_telegram, bind_whatsapp=fakes.bind_whatsapp,
                             ensure_telegram=lambda hermes, lang, ui: fakes.calls.append(("telegram part", lang)) or True,
                             services=lambda: fakes.manager,
                             install_service=fakes.install_service)
    return home, config, fakes, make


COMPANY = ["Kopi Lane Roasters", "", "Specialty coffee beans, roasted weekly", "Cafés and bakeries", "Singapore",
           None, None, None, ""]          # website, …, time zone, first step, per week: as offered; no proof


def test_the_first_setup_asks_everything_in_order_in_the_language_chosen(setup):
    home, config, fakes, make = setup
    ui = Script(choices=[1, 0, 0, 0],                      # 简体中文; CNY; Telegram now; she starts by herself
                answers=[*COMPANY, "Mei Tan", "Founder", None, "", "20", "15"])
    assert make(ui).run()
    assert [title for _, _, title in ui.steps] == ["Language · 語言 · 语言", "她用的模型", "你的邮箱", "你的公司", "你是谁",
                                                   "价格怎么说", "每天做多少", "在手机上找你（Telegram 或 WhatsApp）", "开机自动开工"]
    assert {total for _, total, _ in ui.steps} == {9}
    assert fakes.calls == [("model", "zh"), ("mail", "zh"), ("telegram", "zh"), ("telegram part", "zh")]
    answers = json.loads((home / "employee" / "company.json").read_text(encoding="utf-8"))
    assert answers["boss_language"] == "zh" and answers["company"]["name"] == "Kopi Lane Roasters"
    assert answers["timezone"] == "Asia/Singapore" and answers["goal"] == {"meeting": "线上会谈", "per_week": 3}
    assert answers["owner"]["name"] == "Mei Tan" and "pricing" not in answers      # price: as offered (no figures)
    assert config.settings() == {"mail_address": "boss@gmail.com", "mail_provider": "gmail", "telegram_chat": "501",
                                 "daily_first_emails": "20", "currency": "CNY", "daily_cap": "15"}
    assert fakes.installed == [(home.parent.parent, "dora", False)]                # started with her, not now
    assert "每天最多 ¥15。到了上限" in "\n".join(ui.lines) and "她工作时，这台 Mac 不会自己睡眠" in "\n".join(ui.lines)


def test_a_language_the_installer_asked_is_not_asked_again_and_the_run_opens_and_ends_with_a_card(setup):
    home, config, fakes, make = setup
    answers = onboard.prepare(home, sets=["boss_language=zh-hant"])
    ui = Script(choices=[1, 2, 1],                         # HKD; the phone later; she does not start by herself
                answers=[*COMPANY, "Mei Tan", "Founder", None, "", "20", "0"])
    assert make(ui, answers=answers, language_given=True).run()
    titles = [title for _, _, title in ui.steps]
    assert titles[0] == "她用的模型" and len(titles) == 8 and {total for _, total, _ in ui.steps} == {8}
    (first, steps), (last, rows) = ui.cards
    assert first == "設定你的銷售員工" and steps == [(str(n), title) for n, title in enumerate(titles, 1)]
    assert "她靠這個模型思考、調研和寫信。哪一家都行；key 只存在這台電腦上。" in ui.lines     # what the step is for
    assert last == "她的設定" and dict(rows) == {
        "語言": "繁體中文", "模型": "DeepSeek · deepseek-flash", "郵箱": "boss@gmail.com", "公司": "Kopi Lane Roasters",
        "署名": "Mei Tan · Founder", "手機": "沒有連接：要你決定的事在工作台裏", "每天": "最多 20 封首封開發信 · 花費不設上限",
        "開機": "用 dealora start 叫她開工"}


def test_a_later_setup_asks_only_what_is_missing(setup):
    home, config, fakes, make = setup
    make(Script(choices=[2, 2, 2, 1], answers=[*COMPANY, "Mei Tan", "", None, "", "30", "1.5"])).run()
    (home / "employee" / "rendered.json").write_text("{}", encoding="utf-8")             # setup finished once
    config.unset(S + "mail_address")                                    # the mailbox went
    ui = Script()
    assert make(ui).run() and fakes.calls[-1] == ("mail", "en") and len(fakes.calls) == 3
    assert ui.steps == [(1, 0, "Your mailbox")]                         # one step, no numbers
    nothing = Script()
    answers = onboard.prepare(home, sets=["company.website=kopilane.example"])
    assert make(nothing, answers=answers).run() and nothing.steps == [] and nothing.lines == []
    assert onboard.load_answers(home)["company"]["website"] == "kopilane.example"      # saved all the same


def test_again_offers_to_keep_what_works_and_every_answer_for_editing(setup):
    home, config, fakes, make = setup
    make(Script(choices=[0, 1, 0, 0], answers=[*COMPANY, "Mei Tan", "", None, "", "30", "10"])).run()
    (home / "employee" / "rendered.json").write_text("{}", encoding="utf-8")
    fakes.calls.clear()
    keep = [None] * 12                                                  # every company and owner answer kept
    ui = Script(choices=[None, 0, 0, None, 0, 1], answers=[*keep, "Ask for a call; from HK$300 a kilo", "40", "25"])
    assert make(ui, again=True).run()
    assert fakes.calls == [("telegram part", "zh-hant")]                  # kept: only checked it is installed
    assert "她現在用 DeepSeek 的 deepseek-flash" in "\n".join(ui.lines)
    assert "? 她在 Telegram 上找 Mei Tan (@mei): 保留 | 重新連接" in ui.lines
    answers = onboard.load_answers(home)
    assert answers["company"]["name"] == "Kopi Lane Roasters" and answers["pricing"] == "Ask for a call; from HK$300 a kilo"
    assert config.settings()["currency"] == "HKD" and config.settings()["daily_cap"] == "25"
    assert len(fakes.installed) == 1                                     # declined this time


def test_a_preset_speaks_for_the_company_and_docker_has_no_autostart(setup):
    home, config, fakes, make = setup
    answers = onboard.prepare(home, preset="dealora")
    ui = Script(choices=[2, 2, 2], answers=["Leo Wong", "", None, "30", "1.5"])
    assert make(ui, answers=answers, docker=True).run()
    assert [title for _, _, title in ui.steps] == ["語言 · 语言 · Language", "Her model", "Your mailbox", "Who you are",
                                                   "How much she does a day", "Reaching you on your phone (Telegram or WhatsApp)"]
    assert "No phone connected: what needs you waits in the workbench." in "\n".join(ui.lines)
    saved = onboard.load_answers(home)
    assert saved["preset"] == "dealora" and saved["owner"]["name"] == "Leo Wong" and fakes.installed == []


def test_leaving_half_way_keeps_what_was_answered(setup):
    home, config, fakes, make = setup
    ui = Script(choices=[0], answers=["Kopi Lane Roasters"])           # 繁體中文, then the company name: Ctrl-C
    ui.answers.append(KeyboardInterrupt)

    def ask(prompt, default="", edit=False):
        answer = ui.answers.pop(0)
        if answer is KeyboardInterrupt:
            raise KeyboardInterrupt
        return answer
    ui.ask = ask
    with pytest.raises(KeyboardInterrupt):
        make(ui).run()
    saved = onboard.load_answers(home)
    assert saved == {"boss_language": "zh-hant"}                        # the language, and her model and mailbox
    assert config.settings()["mail_address"] == "boss@gmail.com"
    again = Script(choices=[None, 0, 0, None, 2, None], answers=[*COMPANY, "Mei Tan", "", None, "", "30", "10"])
    assert make(again).run() and again.steps[0] == (1, 9, "語言 · 语言 · Language")   # still a first setup


def test_whatsapp_can_be_her_way_to_the_boss_and_both_are_shown_when_both_are_there(setup):
    home, config, fakes, make = setup
    make(Script(choices=[2, 2, 1, 1], answers=[*COMPANY, "Mei Tan", "", None, "", "30", "1.5"])).run()   # WhatsApp
    assert fakes.calls[-1] == ("whatsapp", "en") and config.settings()["whatsapp_chat"] == "+85291234567"
    (home / "employee" / "rendered.json").write_text("{}", encoding="utf-8")
    fakes.bind_telegram(home, config, "en", Script())
    fakes.calls.clear()
    ui = Script(choices=[None, 0, 0, None, 0, 1], answers=[None] * 12 + ["", "30", "1.5"])
    assert make(ui, again=True).run()
    assert "? She reaches Mei Tan (@mei) on Telegram. She reaches +85291234567 on WhatsApp: Keep it | Connect again" in ui.lines
    assert fakes.calls == [("telegram part", "en")]

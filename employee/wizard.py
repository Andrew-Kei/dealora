#!/usr/bin/env python3
"""The setup wizard: what `dealora setup` asks, in order, on a terminal.

    wizard.py <profile home> --profile NAME [--again] [--preset NAME] [--answers FILE]
              [--set KEY=VALUE ...] [--no-model] [--no-mail] [--no-phone]

  1. the language she uses with you            6. what she may say about price
  2. her model (as dealora model asks)         7. how much she does a day
  3. your mailbox (as dealora mail binds it)   8. Telegram or WhatsApp, to reach you on your phone
                                                 (can wait)
  4. your company                              9. starting by herself with the computer
  5. you: your name, title and signature

The first setup asks it all. Later, only what is missing is asked; --again offers every answer
for changing. Each step's answers are saved when it is done, so a wizard left half way picks up
there. A run that asks more than one thing opens with the list of its steps, says under each heading
what the step is for, and ends with what she now has. A language given with --set (install.sh asks
it first) is not asked again. It configures nothing else: employee/setup.sh, which runs it on a terminal, does the rest
(without a terminal, onboard.py takes the answers given instead).

Arrow keys and colour come from the agent runtime's own prompt_toolkit and rich when they can be
reached; otherwise the same questions are asked plainly. Needs HERMES (the runtime's command) in
the environment, as dealora setup sets it.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable, List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bindkit import SETTINGS, Config, Quiet, language, make_terminal, phrase, plugin_part  # noqa: E402
import mailbind  # noqa: E402
import modelbind  # noqa: E402
import onboard  # noqa: E402
import service  # noqa: E402
import telegrambind  # noqa: E402
import whatsappbind  # noqa: E402

pricing = plugin_part("llm.pricing")
providers = plugin_part("llm.providers")
mail = plugin_part("mail")

LANGUAGES = (("zh-hant", "繁體中文"), ("zh", "简体中文"), ("en", "English"))
CURRENCIES = ("CNY", "HKD", "USD")
DEFAULT_FIRST_EMAILS = 30

TEXT: dict = {
    "hello_title": {"zh-hant": "設定你的銷售員工", "zh": "设置你的销售员工", "en": "Setting up your sales employee"},
    "hello": {
        "zh-hant": "大約五分鐘。每答完一步就保存；中途離開了，再執行 dealora setup 接著來。",
        "zh": "大约五分钟。每答完一步就保存；中途离开了，再运行 dealora setup 接着来。",
        "en": "About five minutes. Each step is saved as you go; if you stop half way, run dealora setup again "
              "to carry on.",
    },
    "again_title": {"zh-hant": "再看一遍設定", "zh": "再看一遍设置", "en": "Going through setup again"},
    "again": {
        "zh-hant": "已有的答案會列出來，直接按 Enter 保留。",
        "zh": "已有的答案会列出来，直接回车保留。",
        "en": "Your answers are shown; Enter keeps each one.",
    },
    "title_language": {"zh-hant": "語言 · 语言 · Language", "zh": "語言 · 语言 · Language", "en": "Language · 語言 · 语言"},
    "ask_language": {"zh-hant": "她和你說話用哪種語言？", "zh": "她和你说话用哪种语言？", "en": "Which language should she use with you?"},
    "title_model": {"zh-hant": "她用的模型", "zh": "她用的模型", "en": "Her model"},
    "title_mail": {"zh-hant": "你的郵箱", "zh": "你的邮箱", "en": "Your mailbox"},
    "title_company": {"zh-hant": "你的公司", "zh": "你的公司", "en": "Your company"},
    "title_owner": {"zh-hant": "你是誰", "zh": "你是谁", "en": "Who you are"},
    "title_price": {"zh-hant": "價格怎麼說", "zh": "价格怎么说", "en": "Price"},
    "title_limits": {"zh-hant": "每天做多少", "zh": "每天做多少", "en": "How much she does a day"},
    "title_phone": {"zh-hant": "在手機上找你（Telegram 或 WhatsApp）", "zh": "在手机上找你（Telegram 或 WhatsApp）",
                    "en": "Reaching you on your phone (Telegram or WhatsApp)"},
    "title_autostart": {"zh-hant": "開機自動開工", "zh": "开机自动开工", "en": "Starting by herself"},
    # under each heading: what the step is for (company, you and price have their own, onboard.INTRO)
    "why_language": {
        "zh-hant": "她和你說話、寫工作記錄用這種語言；給客戶的信跟著客戶的語言走。",
        "zh": "她和你说话、写工作记录用这种语言；给客户的信跟着客户的语言走。",
        "en": "She talks to you and keeps her notes in this language; her emails follow each customer's language.",
    },
    "why_model": {
        "zh-hant": "她靠這個模型思考、調研和寫信。哪一家都行；key 只存在這台電腦上。",
        "zh": "她靠这个模型思考、调研和写信。哪一家都行；key 只存在这台电脑上。",
        "en": "She thinks, researches and writes with this model. Any provider will do; the key stays on this computer.",
    },
    "why_mail": {
        "zh-hant": "她從你的郵箱、以你的名義寫信給客戶，也從這裏讀他們的回覆。",
        "zh": "她从你的邮箱、以你的名义给客户写信，也从这里读他们的回复。",
        "en": "She writes to customers from your mailbox, in your name, and reads their replies there.",
    },
    "why_limits": {
        "zh-hant": "管住她每天的工作量和花費。之後隨時可以在工作台裏改。",
        "zh": "管住她每天的工作量和花费。之后随时可以在工作台里改。",
        "en": "How much she does, and spends, in a day. You can change both in the workbench later.",
    },
    "why_phone": {
        "zh-hant": "有事要你決定時，她在手機上找你；你也可以直接在手機上給她派活。可以先跳過。",
        "zh": "有事要你决定时，她在手机上找你；你也可以直接在手机上给她派活。可以先跳过。",
        "en": "When something needs you, she asks on your phone, and you can give her work from there. It can wait.",
    },
    "why_autostart": {
        "zh-hant": "電腦重新開機後，她自己回來接著做。",
        "zh": "电脑重启后，她自己回来接着干。",
        "en": "After the computer restarts, she comes back to work by herself.",
    },
    # the end: what she has now
    "summary_title": {"zh-hant": "她的設定", "zh": "她的设置", "en": "Her setup"},
    "summary_language": {"zh-hant": "語言", "zh": "语言", "en": "Language"},
    "summary_model": {"zh-hant": "模型", "zh": "模型", "en": "Model"},
    "summary_mail": {"zh-hant": "郵箱", "zh": "邮箱", "en": "Mailbox"},
    "summary_company": {"zh-hant": "公司", "zh": "公司", "en": "Company"},
    "summary_owner": {"zh-hant": "署名", "zh": "署名", "en": "Signed by"},
    "summary_phone": {"zh-hant": "手機", "zh": "手机", "en": "Phone"},
    "summary_day": {"zh-hant": "每天", "zh": "每天", "en": "A day"},
    "summary_autostart": {"zh-hant": "開機", "zh": "开机", "en": "At login"},
    "summary_model_none": {"zh-hant": "還沒有（dealora model）", "zh": "还没有（dealora model）",
                           "en": "none yet (dealora model)"},
    "summary_mail_none": {"zh-hant": "還沒有（dealora mail）", "zh": "还没有（dealora mail）", "en": "none yet (dealora mail)"},
    "summary_phone_none": {"zh-hant": "沒有連接：要你決定的事在工作台裏", "zh": "没有连接：要你决定的事在工作台里",
                           "en": "not connected: what needs you waits in the workbench"},
    "summary_day_value": {"zh-hant": "最多 {count} 封首封開發信 · 花費上限 {cap}",
                          "zh": "最多 {count} 封首封开发信 · 花费上限 {cap}",
                          "en": "at most {count} first emails · spending cap {cap}"},
    "summary_day_no_cap": {"zh-hant": "最多 {count} 封首封開發信 · 花費不設上限",
                           "zh": "最多 {count} 封首封开发信 · 花费不设上限",
                           "en": "at most {count} first emails · no spending cap"},
    "summary_autostart_on": {"zh-hant": "登入後自己開工", "zh": "登录后自己开工", "en": "she starts by herself"},
    "summary_autostart_off": {"zh-hant": "用 dealora start 叫她開工", "zh": "用 dealora start 叫她开工",
                              "en": "she starts with dealora start"},
    # model and mailbox already set up
    "model_now": {"zh-hant": "她現在用 {name} 的 {model}", "zh": "她现在用 {name} 的 {model}",
                  "en": "She uses {model} at {name}"},
    "keep": {"zh-hant": "保留", "zh": "保留", "en": "Keep it"},
    "change_model": {"zh-hant": "換一個模型", "zh": "换一个模型", "en": "Choose another model"},
    "mail_now": {"zh-hant": "她現在從 {address} 發信", "zh": "她现在从 {address} 发信", "en": "She writes from {address}"},
    "change_mail": {"zh-hant": "換一個郵箱", "zh": "换一个邮箱", "en": "Bind another mailbox"},
    "no_model_yet": {
        "zh-hant": "還沒有設好模型：設好之前她沒法工作。之後執行 dealora model。",
        "zh": "还没有设好模型：设好之前她没法工作。之后运行 dealora model。",
        "en": "No model yet: she cannot work until she has one. Run dealora model later.",
    },
    "no_mail_yet": {
        "zh-hant": "還沒有綁郵箱：她可以先調研，但一封信也發不出去。之後執行 dealora mail。",
        "zh": "还没有绑邮箱：她可以先调研，但一封信也发不出去。之后运行 dealora mail。",
        "en": "No mailbox yet: she can research, but sends nothing. Run dealora mail later.",
    },
    "kept": {"zh-hant": "沒有改動。", "zh": "没有改动。", "en": "Nothing changed."},
    # the boss's phone: Telegram or WhatsApp
    "ask_phone": {
        "zh-hant": "有事要你決定時，她在哪裏找你？",
        "zh": "有事要你决定时，她在哪里找你？",
        "en": "Where should she reach you when something needs you?",
    },
    "phone_telegram": {"zh-hant": "Telegram（官方的 bot，最穩妥）", "zh": "Telegram（官方的 bot，最稳妥）",
                       "en": "Telegram (an official bot: the safest)"},
    "phone_whatsapp": {"zh-hant": "WhatsApp（用一個備用號碼，不是官方的連接）", "zh": "WhatsApp（用一个备用号码，不是官方的连接）",
                       "en": "WhatsApp (a spare number; not an official link)"},
    "phone_later": {"zh-hant": "以後再說（dealora telegram 或 dealora whatsapp）",
                    "zh": "以后再说（dealora telegram 或 dealora whatsapp）",
                    "en": "Later (dealora telegram or dealora whatsapp)"},
    "phone_now": {"zh-hant": "她在 Telegram 上找 {who}", "zh": "她在 Telegram 上找 {who}", "en": "She reaches {who} on Telegram"},
    "whatsapp_now": {"zh-hant": "她在 WhatsApp 上找 +{number}", "zh": "她在 WhatsApp 上找 +{number}",
                     "en": "She reaches +{number} on WhatsApp"},
    "change_phone": {"zh-hant": "重新連接", "zh": "重新连接", "en": "Connect again"},
    "no_phone_yet": {
        "zh-hant": "沒有連接手機：要你決定的事都在工作台裏。想在手機上收，之後執行 dealora telegram 或 dealora whatsapp。",
        "zh": "没有连接手机：要你决定的事都在工作台里。想在手机上收，之后运行 dealora telegram 或 dealora whatsapp。",
        "en": "No phone connected: what needs you waits in the workbench. Run dealora telegram or dealora whatsapp later "
              "to get it on your phone.",
    },
    # how much a day
    "ask_first_emails": {
        "zh-hant": "每天最多發幾封首封開發信（跟進和回信不算在內）",
        "zh": "每天最多发几封首封开发信（跟进和回信不算在内）",
        "en": "First emails a day, at most (follow-ups and replies are not counted)",
    },
    "bad_count": {"zh-hant": "填一個整數，例如 30。", "zh": "填一个整数，例如 30。", "en": "A whole number, for example 30."},
    "ask_currency": {"zh-hant": "她的花費用哪種貨幣計？", "zh": "她的花费用哪种货币算？", "en": "Which currency for what she spends?"},
    "CNY": {"zh-hant": "人民幣（¥）", "zh": "人民币（¥）", "en": "Chinese yuan (¥)"},
    "HKD": {"zh-hant": "港幣（HK$）", "zh": "港币（HK$）", "en": "Hong Kong dollars (HK$)"},
    "USD": {"zh-hant": "美元（US$）", "zh": "美元（US$）", "en": "US dollars (US$)"},
    "ask_cap": {
        "zh-hant": "她每天在模型上最多花多少（{symbol}；填 0 就不設上限）",
        "zh": "她每天在模型上最多花多少（{symbol}；填 0 就不设上限）",
        "en": "The most she may spend on her model a day, in {symbol} (0: no cap)",
    },
    "bad_amount": {"zh-hant": "填一個數字，例如 10。", "zh": "填一个数字，例如 10。", "en": "A number, for example 10."},
    "cap_set": {
        "zh-hant": "每天最多 {amount}。到了上限，她只處理客戶回信、你的話和每日覆盤，新的工作等到午夜。",
        "zh": "每天最多 {amount}。到了上限，她只处理客户回信、你的话和每日复盘，新的工作等到 0 点。",
        "en": "At most {amount} a day. At the cap she only handles customer replies, your messages and the daily "
              "review; new work waits for midnight.",
    },
    "no_cap": {"zh-hant": "不設花費上限。", "zh": "不设花费上限。", "en": "No cap on spending."},
    # starting by herself
    "ask_autostart": {
        "zh-hant": "電腦開機（登入）後，讓她自己開工嗎？",
        "zh": "电脑开机（登录）后，让她自己开工吗？",
        "en": "Should she start by herself whenever you log in to this computer?",
    },
    "autostart_yes": {"zh-hant": "要（建議）", "zh": "要（推荐）", "en": "Yes (recommended)"},
    "autostart_no": {"zh-hant": "不用，我自己用 dealora start 叫她開工", "zh": "不用，我自己用 dealora start 叫她开工",
                     "en": "No, I start her with dealora start"},
    "autostart_mac": {
        "zh-hant": "她工作時，這台 Mac 不會自己進入睡眠（合上蓋子照樣會睡）。",
        "zh": "她工作时，这台 Mac 不会自己睡眠（合上盖子照样会睡）。",
        "en": "While she works, this Mac does not go to sleep by itself (closing the lid still puts it to sleep).",
    },
    "autostart_windows": {
        "zh-hant": "她工作時，這台電腦不會自己進入睡眠（合上筆電的蓋子照樣會睡）。",
        "zh": "她工作时，这台电脑不会自己睡眠（合上笔记本的盖子照样会睡）。",
        "en": "While she works, this computer does not go to sleep by itself (closing a laptop's lid still puts it to sleep).",
    },
    "autostart_done": {
        "zh-hant": "好的：以後開機登入，她會自己開工。不想這樣時執行 dealora service remove。",
        "zh": "好的：以后开机登录，她会自己开工。不想这样时运行 dealora service remove。",
        "en": "Done: she starts by herself when you log in. To stop that: dealora service remove.",
    },
    "autostart_none": {
        "zh-hant": "這台電腦沒有她能用的開機服務（macOS 的 launchd，或 Linux 使用者的 systemd），請用 dealora start 叫她開工。",
        "zh": "这台电脑没有她能用的开机服务（macOS 的 launchd，或 Linux 用户的 systemd），请用 dealora start 叫她开工。",
        "en": "This computer has no service manager she can use (launchd on macOS, or systemd for your user on "
              "Linux); start her with dealora start.",
    },
    "autostart_failed": {"zh-hant": "沒有裝好：{problem}", "zh": "没有装好：{problem}", "en": "Not set up: {problem}"},
    "done": {
        "zh-hant": "問完了，現在把她設定好。",
        "zh": "问完了，现在把她设置好。",
        "en": "That is everything; setting her up now.",
    },
    "stopped": {
        "zh-hant": "先停在這裏。已經答的都保存了；再執行 dealora setup 接著來。",
        "zh": "先停在这里。已经答的都保存了；再运行 dealora setup 接着来。",
        "en": "Stopped here. What you answered is saved; run dealora setup again to carry on.",
    },
}


def say(key: str, lang: str, **values: Any) -> str:
    return phrase(TEXT, key, lang, **values)


class Wizard:
    """One run: which steps are asked, and the answers so far."""

    def __init__(self, home: Path, profile: str, config: Any, ui: Any, answers: dict, *, again: bool = False,
                 skip: tuple = (), docker: bool = False, hermes: str = "", language_given: bool = False,
                 model_session: Callable[..., Any] = modelbind.Session, bind_mail: Callable[..., bool] = mailbind.bind,
                 bind_telegram: Callable[..., bool] = telegrambind.bind,
                 ensure_telegram: Callable[..., bool] = telegrambind.ensure_runtime,
                 bind_whatsapp: Callable[..., bool] = whatsappbind.bind,
                 services: Optional[Callable[[], Any]] = None, install_service: Callable[..., Any] = service.install):
        self.home, self.profile, self.config, self.ui, self.answers = home, profile, config, ui, answers
        self.again, self.skip, self.docker, self.hermes = again, set(skip), docker, hermes
        self.language_given = language_given      # chosen already (install.sh asks it first)
        self.model_session, self.bind_mail, self.install_service = model_session, bind_mail, install_service
        self.bind_telegram, self.ensure_telegram, self.bind_whatsapp = bind_telegram, ensure_telegram, bind_whatsapp
        root = home.parent.parent
        self.services = services or (lambda: service.manager(root, profile))
        self.root = root
        # A first setup: no render yet (company.json alone may be left by a wizard stopped half way),
        # or a required answer missing (as after an upgrade that added one): everything is asked.
        self.first = not (home / "employee" / "rendered.json").exists() or bool(onboard.missing(answers))
        self.lang = language(answers.get("boss_language") or onboard._suggested("boss_language", answers))

    # -- what is set up already

    def model_ready(self) -> bool:
        return modelbind.check(self.home, self.config, self.lang, Quiet(), offline=True)

    def mail_ready(self) -> bool:
        settings = self.config.settings()
        return mail.account_from(lambda key: settings.get(key), self.home / ".env") is not None

    def telegram_ready(self) -> bool:
        token, chat = telegrambind.current(self.home, self.config)
        return bool(token and chat)

    def preset(self) -> bool:
        return bool(self.answers.get("preset"))

    def steps(self) -> List[str]:
        everything = self.first or self.again
        wanted = []
        if (everything and not self.language_given) or not self.answers.get("boss_language"):
            wanted.append("language")
        if "model" not in self.skip and (everything or not self.model_ready()):
            wanted.append("model")
        if "mail" not in self.skip and (everything or not self.mail_ready()):
            wanted.append("mail")
        if not self.preset() and (everything or any(key in onboard.missing(self.answers) for key in onboard.COMPANY_KEYS)):
            wanted.append("company")
        if everything or not str(onboard.get(self.answers, "owner.name") or "").strip():
            wanted.append("owner")
        if everything and not self.preset():
            wanted.append("price")
        if everything:
            wanted.append("limits")
        if everything and "phone" not in self.skip:
            wanted.append("phone")              # it can wait: asked on a first setup and with --again only
        if everything and not self.docker:
            found = self.services()
            if found is None or not found.file.exists():
                wanted.append("autostart")
        return wanted

    def save(self) -> None:
        onboard.save_answers(self.home, self.answers)

    # -- the steps

    def step_language(self) -> None:
        codes = [code for code, _ in LANGUAGES]
        picked = self.ui.choose(" / ".join(phrase(TEXT, "ask_language", code) for code in codes),
                                [name for _, name in LANGUAGES], codes.index(self.lang) if self.lang in codes else 0)
        self.lang = codes[picked]
        self.answers["boss_language"] = self.lang
        self.save()

    def step_model(self) -> None:
        if self.model_ready():
            current = self.config.block("model")
            found = providers.from_config(current.get("provider", ""), current.get("base_url", ""))
            name = found.name_in(self.lang) if found else current.get("provider", "")
            picked = self.ui.choose(say("model_now", self.lang, name=name, model=current.get("default", "")),
                                    [say("keep", self.lang), say("change_model", self.lang)], 0)
            if picked == 0:
                return
            if not self.model_session(self.home, self.config, self.lang, self.ui).run():
                self.ui.say("  " + say("kept", self.lang))
            return
        if not self.model_session(self.home, self.config, self.lang, self.ui).run():
            self.ui.warn(say("no_model_yet", self.lang))

    def step_mail(self) -> None:
        if self.mail_ready():
            address = self.config.settings().get("mail_address", "")
            picked = self.ui.choose(say("mail_now", self.lang, address=address),
                                    [say("keep", self.lang), say("change_mail", self.lang)], 0)
            if picked == 0:
                return
            if not self.bind_mail(self.home, self.config, self.lang, self.ui, address=None):
                self.ui.say("  " + say("kept", self.lang))
            return
        if not self.bind_mail(self.home, self.config, self.lang, self.ui):
            self.ui.warn(say("no_mail_yet", self.lang))

    def step_phone(self) -> None:
        telegram, number = self.telegram_ready(), whatsappbind.current(self.config)
        if telegram or number:
            where = ([say("phone_now", self.lang, who=telegrambind.saved_who(self.home))] if telegram else []) + (
                [say("whatsapp_now", self.lang, number=number)] if number else [])
            picked = self.ui.choose(("；" if self.lang.startswith("zh") else ". ").join(where),
                                    [say("keep", self.lang), say("change_phone", self.lang)], 0)
            if picked == 1:
                if not self.connect_phone():
                    self.ui.say("  " + say("kept", self.lang))
            elif telegram and not self.docker:
                self.ensure_telegram(self.hermes, self.lang, self.ui)
            return
        if not self.connect_phone():
            self.ui.say("  " + say("no_phone_yet", self.lang))

    def connect_phone(self) -> bool:
        """Telegram or WhatsApp, as the boss picks; False when neither was connected."""
        picked = self.ui.choose(say("ask_phone", self.lang), [say("phone_telegram", self.lang),
                                                               say("phone_whatsapp", self.lang), say("phone_later", self.lang)], 0)
        if picked == 0 and self.bind_telegram(self.home, self.config, self.lang, self.ui):
            if not self.docker:                     # the Docker image has it already
                self.ensure_telegram(self.hermes, self.lang, self.ui)
            return True
        if picked == 1:
            return bool(self.bind_whatsapp(self.home, self.config, self.lang, self.ui, self.hermes))
        return False

    def _interview(self, part: str, keys: tuple) -> None:
        self.ui.hint(onboard.INTRO[part].get(self.lang, onboard.INTRO[part]["en"]))
        onboard.interview(self.answers, keys, self.ui, self.lang, ask_all=self.first or self.again)
        self.save()

    def step_company(self) -> None:
        self._interview("company", onboard.COMPANY_KEYS)

    def step_owner(self) -> None:
        self._interview("owner", onboard.OWNER_KEYS)

    def step_price(self) -> None:
        self._interview("price", onboard.PRICE_KEYS)

    def step_limits(self) -> None:
        settings = self.config.settings()
        while True:
            given = self.ui.ask(say("ask_first_emails", self.lang),
                                str(settings.get("daily_first_emails") or DEFAULT_FIRST_EMAILS))
            if re.fullmatch(r"\d+", given.strip()):
                count = int(given.strip())
                break
            self.ui.bad(say("bad_count", self.lang))
        self.config.set(SETTINGS + "daily_first_emails", count)
        chosen = pricing.currency_for(settings.get("currency"), self.lang)
        currency = CURRENCIES[self.ui.choose(say("ask_currency", self.lang), [say(code, self.lang) for code in CURRENCIES],
                                             CURRENCIES.index(chosen) if chosen in CURRENCIES else 0)]
        same = currency == pricing.currency_code(settings.get("currency")) and str(settings.get("daily_cap") or "") != ""
        offered = pricing.cap_amount(settings.get("daily_cap") if same else "", currency)
        while True:
            given = self.ui.ask(say("ask_cap", self.lang, symbol=pricing.SYMBOLS[currency]), f"{offered:g}")
            try:
                cap = float(given.strip().replace(",", ""))
                if cap >= 0:
                    break
            except ValueError:
                pass
            self.ui.bad(say("bad_amount", self.lang))
        self.config.set(SETTINGS + "currency", currency)
        self.config.set(SETTINGS + "daily_cap", f"{cap:g}")
        self.ui.ok(say("cap_set", self.lang, amount=pricing.money(cap, currency, trim=True)) if cap > 0
                   else say("no_cap", self.lang))

    def step_autostart(self) -> None:
        found = self.services()
        if found is None:
            self.ui.say("  " + say("autostart_none", self.lang))
            return
        if found.kind == "launchd":
            self.ui.say("  " + say("autostart_mac", self.lang))
        elif found.kind == "windows":
            self.ui.say("  " + say("autostart_windows", self.lang))
        picked = self.ui.choose(say("ask_autostart", self.lang),
                                [say("autostart_yes", self.lang), say("autostart_no", self.lang)], 0)
        if picked != 0:
            return
        try:
            # Written now, started with her: setup is not finished yet.
            self.install_service(self.root, self.profile, self.hermes, start=False)
        except service.ServiceError as exc:
            self.ui.bad(say("autostart_failed", self.lang, problem=str(exc)))
            return
        self.ui.ok(say("autostart_done", self.lang))

    # -- the whole thing

    # -- what she has now

    def summary(self) -> list:
        """(label, value) rows: what the wizard set up, for the card at its end."""
        lang, settings = self.lang, self.config.settings()
        rows = [(say("summary_language", lang), dict(LANGUAGES).get(lang, lang))]
        if self.model_ready():
            current = self.config.block("model")
            found = providers.from_config(current.get("provider", ""), current.get("base_url", ""))
            name = found.name_in(lang) if found else current.get("provider", "")
            rows.append((say("summary_model", lang), f"{name} · {current.get('default', '')}"))
        else:
            rows.append((say("summary_model", lang), say("summary_model_none", lang)))
        rows.append((say("summary_mail", lang), settings.get("mail_address") if self.mail_ready()
                     else say("summary_mail_none", lang)))
        company = str(onboard.get(self.answers, "company.name") or "")
        if company:
            rows.append((say("summary_company", lang), company))
        owner = " · ".join(str(part) for part in (onboard.get(self.answers, "owner.name"),
                                                  onboard.get(self.answers, "owner.title")) if part)
        if owner:
            rows.append((say("summary_owner", lang), owner))
        telegram, number = self.telegram_ready(), whatsappbind.current(self.config)
        phone = [f"Telegram · {telegrambind.saved_who(self.home)}"] if telegram else []
        phone += [f"WhatsApp · +{number}"] if number else []
        rows.append((say("summary_phone", lang), " / ".join(phone) or say("summary_phone_none", lang)))
        count = settings.get("daily_first_emails") or DEFAULT_FIRST_EMAILS
        currency = pricing.currency_for(settings.get("currency"), lang)
        try:
            cap = float(settings.get("daily_cap") or 0)
        except ValueError:
            cap = 0.0
        day = (say("summary_day_value", lang, count=count, cap=pricing.money(cap, currency, trim=True)) if cap > 0
               else say("summary_day_no_cap", lang, count=count))
        rows.append((say("summary_day", lang), day))
        if not self.docker:
            found = self.services()
            on = found is not None and found.file.exists()
            rows.append((say("summary_autostart", lang), say("summary_autostart_on" if on else "summary_autostart_off", lang)))
        return rows

    # -- the whole thing

    def run(self) -> bool:
        steps = self.steps()
        whole = self.first or self.again
        if steps and whole:
            self.ui.card(say("hello_title" if self.first else "again_title", self.lang),
                         [(f"{number}", say(f"title_{name}", self.lang)) for number, name in enumerate(steps, 1)])
            self.ui.hint(say("hello" if self.first else "again", self.lang))
        total = len(steps) if whole else 0
        for number, name in enumerate(steps, 1):
            self.ui.step(number, total, say(f"title_{name}", self.lang))
            if f"why_{name}" in TEXT:
                self.ui.hint(say(f"why_{name}", self.lang))
            getattr(self, f"step_{name}")()
        self.answers = onboard.finish(self.home, self.answers)      # --set and the like, even with nothing asked
        if steps:
            self.ui.card(say("summary_title", self.lang), self.summary())
            self.ui.hint(say("done", self.lang))
        return True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("home", type=Path, help="the employee's profile home")
    parser.add_argument("--profile", required=True, help="the employee's profile name")
    parser.add_argument("--again", action="store_true", help="offer every answer for changing")
    parser.add_argument("--preset", help="a preset's answers (none: stop using one)")
    parser.add_argument("--answers", type=Path, help="a JSON file of answers")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="one answer")
    parser.add_argument("--no-model", action="store_true", help="leave her model for later (dealora model)")
    parser.add_argument("--no-mail", action="store_true", help="leave the mailbox for later (dealora mail)")
    parser.add_argument("--no-phone", action="store_true",
                        help="leave the phone for later (dealora telegram or dealora whatsapp)")
    args = parser.parse_args(argv)
    hermes = os.environ.get("HERMES") or ""
    if not hermes:
        print("wizard: HERMES (the agent runtime's command) is not set; run it as dealora setup", file=sys.stderr)
        return 2
    home = args.home.expanduser().resolve()
    try:
        answers = onboard.prepare(home, args.preset, args.answers, args.set)
    except onboard.OnboardError as exc:
        print(f"wizard: {exc}", file=sys.stderr)
        return 1
    skip = tuple(name for name, off in (("model", args.no_model), ("mail", args.no_mail), ("phone", args.no_phone))
                 if off)
    given = any(item.split("=", 1)[0] == "boss_language" for item in args.set)
    wizard = Wizard(home, args.profile, Config(hermes, args.profile), make_terminal(hermes), answers, again=args.again,
                    skip=skip, docker=bool(os.environ.get("DEALORA_DOCKER")), hermes=hermes, language_given=given)
    try:
        return 0 if wizard.run() else 1
    except KeyboardInterrupt:
        print()
        print(say("stopped", wizard.lang))
        return 130
    except onboard.OnboardError as exc:
        print(f"wizard: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

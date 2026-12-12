#!/usr/bin/env python3
"""Bind the owner's mailbox: she sends from it, in the owner's name, and reads the replies in it.

    mailbind.py <profile home> --profile NAME [--address ADDRESS] [--lang zh-hant|zh|en]
    mailbind.py <profile home> --profile NAME --check          sign in once, change nothing (doctor)

It asks for the address, works out which service runs that mailbox (for a company's own domain,
from the domain's mail servers), says how to get the password that service gives mail programs
(an app password or an authorisation code), checks it live (signs in to the outgoing and the
incoming server, sends a test email to the mailbox itself and finds it there) and saves it: the
address and servers in the plugin's settings, the password in the profile's .env as
EMAIL_PASSWORD and nowhere else. The agent runtime keeps that name out of her terminal.

Needs HERMES (the runtime's command) in the environment, as `dealora mail` sets it. A password
in EMAIL_PASSWORD is used instead of asking (Docker, scripts). Standard library only.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bindkit import SETTINGS, Config, Terminal, join, language, make_terminal, phrase, plugin_part  # noqa: E402

# The plugin's mail package on its own: importing the whole plugin would need the runtime.
mail = plugin_part("mail")
client, message, providers = (plugin_part(f"mail.{name}") for name in ("client", "message", "providers"))
Account, MailError = client.Account, client.MailError

__all__ = ["Config", "Terminal", "bind", "check", "language"]
SERVER_KEYS = ("mail_imap_host", "mail_imap_port", "mail_smtp_host", "mail_smtp_port", "mail_smtp_security")
WAIT_SECONDS = 60            # how long the test email may take to arrive
ATTEMPTS = 3                 # wrong passwords in a row before giving up (services lock a mailbox after more)

TEXT: dict[str, dict[str, str]] = {
    "intro": {
        "zh-hant": "綁定郵箱：她用你的郵箱發信，以你的名義寫；客戶的回信也在這個郵箱裏讀。不需要自己的網域，Gmail、QQ、163 這些免費郵箱都可以。",
        "zh": "绑定邮箱：她用你的邮箱发信，以你的名义写；客户的回信也在这个邮箱里读。不需要自己的域名，Gmail、QQ、163 这些免费邮箱都可以。",
        "en": "Bind your mailbox: she sends from it, in your name, and reads the replies in it. No domain of your own "
              "is needed; free mailboxes such as Gmail work.",
    },
    "ask_address": {"zh-hant": "你的郵箱地址", "zh": "你的邮箱地址", "en": "Your email address"},
    "not_address": {
        "zh-hant": "{address} 不是郵箱地址，請再輸入一次。",
        "zh": "{address} 不是邮箱地址，请再输入一次。",
        "en": "{address} is not an email address; please type it again.",
    },
    "looking": {"zh-hant": "看看這個郵箱是哪家的……", "zh": "看看这个邮箱是哪家的……", "en": "Looking up who runs this mailbox…"},
    "found": {"zh-hant": "這是 {name} 的郵箱。", "zh": "这是 {name} 的邮箱。", "en": "This is a {name} mailbox."},
    "unknown": {
        "zh-hant": "認不出 {domain} 的郵件由哪家提供。下面兩個伺服器地址是試出來的，不對就改成你的郵件服務商給的地址。",
        "zh": "认不出 {domain} 的邮件由哪家提供。下面两个服务器地址是试出来的，不对就改成你的邮件服务商给的地址。",
        "en": "Could not tell who runs the mail for {domain}. The two server names below are guesses; change them to "
              "the ones your mail host gives if they are wrong.",
    },
    "ask_imap": {"zh-hant": "收信伺服器（IMAP）", "zh": "收信服务器（IMAP）", "en": "Incoming server (IMAP)"},
    "ask_smtp": {"zh-hant": "發信伺服器（SMTP）", "zh": "发信服务器（SMTP）", "en": "Outgoing server (SMTP)"},
    "not_supported": {
        "zh-hant": "這個郵箱這一版綁不上：", "zh": "这个邮箱这一版绑不上：", "en": "This mailbox cannot be bound in this version:",
    },
    "steps": {
        "zh-hant": "要用{what}，不是平時登入的密碼。做法：",
        "zh": "要用{what}，不是平时登录的密码。做法：",
        "en": "It needs an {what}, not the password you sign in with. How to get one:",
    },
    "steps_password": {"zh-hant": "做法：", "zh": "做法：", "en": "What to enter:"},
    "ask_password": {"zh-hant": "{what}（輸入時不顯示）", "zh": "{what}（输入时不显示）", "en": "{what} (not shown as you type)"},
    "empty_password": {"zh-hant": "沒有輸入，沒有保存任何東西。", "zh": "没有输入，没有保存任何东西。", "en": "Nothing entered; nothing saved."},
    "checking": {"zh-hant": "檢查中：", "zh": "检查中：", "en": "Checking:"},
    "smtp_ok": {"zh-hant": "發信伺服器 {host}:{port} 登入成功", "zh": "发信服务器 {host}:{port} 登录成功",
                "en": "signed in to the outgoing server {host}:{port}"},
    "smtp_failed": {"zh-hant": "發信伺服器 {host}:{port} 登入失敗。", "zh": "发信服务器 {host}:{port} 登录失败。",
                    "en": "could not sign in to the outgoing server {host}:{port}."},
    "imap_ok": {"zh-hant": "收信伺服器 {host}:{port} 登入成功", "zh": "收信服务器 {host}:{port} 登录成功",
                "en": "signed in to the incoming server {host}:{port}"},
    "imap_failed": {"zh-hant": "收信伺服器 {host}:{port} 登入失敗。", "zh": "收信服务器 {host}:{port} 登录失败。",
                    "en": "could not sign in to the incoming server {host}:{port}."},
    "sent_folder": {"zh-hant": "寄件備份放在「{folder}」", "zh": "已发送的信在「{folder}」",
                    "en": "sent mail is kept in \"{folder}\""},
    "no_sent_folder": {
        "zh-hant": "找不到寄件備份資料夾：她發的信不會在你的「已發送」裏出現，其他照常。",
        "zh": "找不到“已发送”文件夹：她发的信不会出现在你的“已发送”里，其他照常。",
        "en": "no Sent folder found: her emails will not show in your Sent folder; everything else works.",
    },
    "test_subject": {"zh-hant": "Dealora 測試信", "zh": "Dealora 测试信", "en": "Dealora test email"},
    "test_body": {
        "zh-hant": "這封信是綁定郵箱時發給自己的測試信，用來確認 Dealora 能用這個郵箱收發信。可以刪掉。",
        "zh": "这封信是绑定邮箱时发给自己的测试信，用来确认 Dealora 能用这个邮箱收发信。可以删掉。",
        "en": "This email was sent to yourself while binding the mailbox, to check that Dealora can send and read "
              "mail with it. You can delete it.",
    },
    "test_sent": {"zh-hant": "給自己發了一封測試信", "zh": "给自己发了一封测试信", "en": "sent a test email to yourself"},
    "test_failed": {"zh-hant": "測試信發不出去。", "zh": "测试信发不出去。", "en": "the test email could not be sent."},
    "test_read": {"zh-hant": "在收件匣讀到了這封測試信", "zh": "在收件箱读到了这封测试信", "en": "found the test email in the inbox"},
    "test_in_sent": {
        "zh-hant": "測試信在「{folder}」裏，收件匣裏沒有：這個郵箱把寄給自己的信只放在寄件備份。客戶的回信照常讀得到。",
        "zh": "测试信在“{folder}”里，收件箱里没有：这个邮箱把发给自己的信只放进已发送。客户的回信照常读得到。",
        "en": "the test email is in \"{folder}\" but not in the inbox: this mailbox keeps mail to yourself in Sent "
              "only. Replies from customers are read as usual.",
    },
    "test_missing": {
        "zh-hant": "一分鐘內沒在收件匣找到測試信。登入都沒問題，所以照樣保存；請看看它是不是進了垃圾郵件。",
        "zh": "一分钟内没在收件箱找到测试信。登录都没问题，所以照样保存；请看看它是不是进了垃圾邮件。",
        "en": "the test email did not show up in the inbox within a minute. Both sign-ins worked, so this is saved "
              "anyway; check whether it went to spam.",
    },
    "again": {"zh-hant": "再試一次。", "zh": "再试一次。", "en": "Try again."},
    "gave_up": {
        "zh-hant": "連續 {n} 次都不行，先停下（再試下去，郵箱可能被暫時鎖住）。弄好之後執行 dealora mail 重新綁定。",
        "zh": "连续 {n} 次都不行，先停下（再试下去，邮箱可能被暂时锁住）。弄好之后运行 dealora mail 重新绑定。",
        "en": "{n} tries in a row did not work, so this stops here (more could get the mailbox locked for a while). "
              "Run dealora mail again once it is sorted out.",
    },
    "not_saved": {"zh-hant": "沒有保存。", "zh": "没有保存。", "en": "Nothing was saved."},
    "saving": {"zh-hant": "保存中……", "zh": "保存中……", "en": "Saving…"},
    "bound": {
        "zh-hant": "郵箱綁好了：{address}。她從這個郵箱發信，每一兩分鐘讀一次回信；不會把你的信標成已讀。",
        "zh": "邮箱绑好了：{address}。她从这个邮箱发信，每一两分钟读一次回信；不会把你的信标成已读。",
        "en": "Mailbox bound: {address}. She sends from it and reads it every minute or two; she never marks your "
              "mail as read.",
    },
    "auth": {
        "zh-hant": "伺服器不接受這個{what}。", "zh": "服务器不接受这个{what}。", "en": "The server refused this {what}.",
    },
    "auth_generic": {
        "zh-hant": "確認填的是這個郵箱給郵件程式用的密碼，並且郵箱設定裏已經開啟 IMAP 和 SMTP。",
        "zh": "确认填的是这个邮箱给邮件程序用的密码，并且邮箱设置里已经开启了 IMAP 和 SMTP。",
        "en": "Check that it is the password this mailbox gives mail programs, and that IMAP and SMTP are turned "
              "on in the mailbox's settings.",
    },
    "connect": {
        "zh-hant": "連不上（{detail}）。檢查這台電腦的網絡；開了代理或防火牆的話，要放行 {port} 端口。",
        "zh": "连不上（{detail}）。检查这台电脑的网络；开了代理或防火墙的话，要放行 {port} 端口。",
        "en": "Could not connect ({detail}). Check this computer's network; a proxy or firewall must let port "
              "{port} through.",
    },
    "tls": {
        "zh-hant": "加密連接建立不起來（{detail}）。", "zh": "加密连接建立不起来（{detail}）。",
        "en": "The encrypted connection failed ({detail}).",
    },
    "timeout": {"zh-hant": "30 秒內沒有回應。", "zh": "30 秒内没有回应。", "en": "No answer within 30 seconds."},
    "rejected": {"zh-hant": "伺服器拒收（{detail}）。", "zh": "服务器拒收（{detail}）。", "en": "The server refused it ({detail})."},
    "server": {"zh-hant": "伺服器出錯（{detail}）。", "zh": "服务器出错（{detail}）。", "en": "The server reported an error ({detail})."},
    "check_none": {
        "zh-hant": "還沒有綁定郵箱：執行 dealora mail", "zh": "还没有绑定邮箱：运行 dealora mail",
        "en": "no mailbox bound: run dealora mail",
    },
    "check_ok": {"zh-hant": "郵箱 {address}：收發都能登入", "zh": "邮箱 {address}：收发都能登录",
                 "en": "mailbox {address}: both servers accept the sign-in"},
    "check_failed": {"zh-hant": "郵箱 {address}：{problem}", "zh": "邮箱 {address}：{problem}", "en": "mailbox {address}: {problem}"},
}

SECRET_NAMES = {
    "app_password": {"zh-hant": "應用程式專用密碼", "zh": "应用专用密码", "en": "app password"},
    "auth_code": {"zh-hant": "授權碼", "zh": "授权码", "en": "authorisation code"},
    "password": {"zh-hant": "郵箱密碼", "zh": "邮箱密码", "en": "mailbox password"},
}


def say(key: str, lang: str, **values: Any) -> str:
    return phrase(TEXT, key, lang, **values)


def secret_name(provider: Any, lang: str) -> str:
    kind = provider.secret if provider else "password"
    return SECRET_NAMES.get(kind, SECRET_NAMES["password"])[lang]


# ---------------------------------------------------------------- checking

def explain(exc: MailError, port: int, provider: Any, lang: str) -> str:
    if exc.kind == "auth":
        hint = provider.hint_in(lang) if provider else ""
        return join(lang, say("auth", lang, what=secret_name(provider, lang)), hint or say("auth_generic", lang))
    if exc.kind in TEXT:
        return say(exc.kind, lang, detail=exc.detail[:160], port=port)
    return say("server", lang, detail=f"{exc.kind}: {exc.detail[:160]}")


def verify(account: Account, provider: Any, lang: str, ui: Any, wait: float = WAIT_SECONDS,
           sleep: Callable[[float], None] = time.sleep) -> MailError | None:
    """Sign in to both servers, send a test email to the mailbox itself and look for it.
    Returns what went wrong, or None. A test email that does not show up is only a warning."""
    try:
        client.smtp_check(account)
    except MailError as exc:
        ui.bad(join(lang, say("smtp_failed", lang, host=account.smtp_host, port=account.smtp_port),
                    explain(exc, account.smtp_port, provider, lang)))
        return exc
    ui.ok(say("smtp_ok", lang, host=account.smtp_host, port=account.smtp_port))
    try:
        conn = client.imap_connect(account)
    except MailError as exc:
        ui.bad(join(lang, say("imap_failed", lang, host=account.imap_host, port=account.imap_port),
                    explain(exc, account.imap_port, provider, lang)))
        return exc
    try:
        ui.ok(say("imap_ok", lang, host=account.imap_host, port=account.imap_port))
        sent = client.sent_folder(conn)
        if sent:
            ui.ok(say("sent_folder", lang, folder=client.decode_folder(sent)))
        else:
            ui.warn(say("no_sent_folder", lang))
        test = message.compose(from_addr=account.address, from_name="", to=account.address,
                               subject=say("test_subject", lang), body=say("test_body", lang))
        try:
            client.send(account, test, [account.address])
        except MailError as exc:
            ui.bad(join(lang, say("test_failed", lang), explain(exc, account.smtp_port, provider, lang)))
            return exc
        ui.ok(say("test_sent", lang))
        deadline, found = time.monotonic() + wait, None
        while found is None:
            for folder in ("INBOX", sent):
                if folder and client.find_message_id(conn, folder, str(test["Message-ID"])):
                    found = folder
                    break
            if found is None:
                if time.monotonic() >= deadline:
                    break
                sleep(3)
        if found == "INBOX":
            ui.ok(say("test_read", lang))
        elif found:
            ui.warn(say("test_in_sent", lang, folder=client.decode_folder(found)))
        else:
            ui.warn(say("test_missing", lang))
        return None
    except MailError as exc:
        ui.bad(join(lang, say("imap_failed", lang, host=account.imap_host, port=account.imap_port),
                    explain(exc, account.imap_port, provider, lang)))
        return exc
    finally:
        client.imap_close(conn)


def smtp_port_for(host: str, reachable: Callable[[str, int, float], bool] = providers._reachable) -> int:
    return 465 if reachable(host, 465, 3.0) else 587 if reachable(host, 587, 3.0) else 465


# ---------------------------------------------------------------- binding

def save(home: Path, config: Any, account: Account, provider: Any, current: dict[str, Any]) -> None:
    """The password into the profile's .env (first: it is the step that can only fail locally),
    then the address and servers into the plugin's settings."""
    mail.write_env_value(home / ".env", mail.PASSWORD_ENV, account.password)
    config.set(SETTINGS + "mail_address", account.address)
    if provider:
        config.set(SETTINGS + "mail_provider", provider.key)
        for key in SERVER_KEYS:                   # the provider's own servers come from the code
            if key in current:
                config.unset(SETTINGS + key)
    else:
        if "mail_provider" in current:
            config.unset(SETTINGS + "mail_provider")
        config.set(SETTINGS + "mail_imap_host", account.imap_host)
        config.set(SETTINGS + "mail_imap_port", account.imap_port)
        config.set(SETTINGS + "mail_smtp_host", account.smtp_host)
        config.set(SETTINGS + "mail_smtp_port", account.smtp_port)
        config.set(SETTINGS + "mail_smtp_security", account.smtp_security)
    for key in ("mail_login", "mail_sent_folder"):  # found again for the new mailbox
        if key in current:
            config.unset(SETTINGS + key)
    # The runtime has its own email channel. It must not start on this mailbox: it would mark
    # the owner's mail read and answer it itself.
    config.set("platforms.email.enabled", "false")


def bind(home: Path, config: Any, lang: str, ui: Any, address: str | None = None, password: str | None = None,
         identify: Callable[[str], Any] = providers.identify, wait: float = WAIT_SECONDS,
         sleep: Callable[[float], None] = time.sleep) -> bool:
    current = config.settings()
    ui.say(say("intro", lang))
    ui.say()
    while True:
        address = (address or ui.ask(say("ask_address", lang), str(current.get("mail_address") or ""))).strip()
        try:
            providers.split_address(address)
            break
        except ValueError:
            ui.bad(say("not_address", lang, address=address or "''"))
            address = None
    ui.say("  " + say("looking", lang))
    guess = identify(address)
    provider = guess.provider
    if provider and not provider.supported:
        ui.bad(join(lang, say("not_supported", lang), provider.why_not_in(lang)))
        ui.say("  " + say("not_saved", lang))
        return False
    if provider:
        ui.say("  " + say("found", lang, name=provider.name))
        imap_host, imap_port = provider.imap_host, provider.imap_port
        smtp_host, smtp_port, security = provider.smtp_host, provider.smtp_port, provider.smtp_security
        steps = provider.steps_in(lang)
    else:
        ui.say("  " + say("unknown", lang, domain=guess.domain))
        imap_host = ui.ask(say("ask_imap", lang), guess.imap_host or f"imap.{guess.domain}")
        smtp_host = ui.ask(say("ask_smtp", lang), guess.smtp_host or f"smtp.{guess.domain}")
        imap_port, smtp_port = 993, smtp_port_for(smtp_host)
        security = providers.smtp_security_for(smtp_port)
        steps = providers.CUSTOM_STEPS.get(lang) or providers.CUSTOM_STEPS["en"]
    what = secret_name(provider, lang)
    ui.say()
    ui.say("  " + (say("steps", lang, what=what) if provider and provider.secret != "password"
                   else say("steps_password", lang)))
    for number, step in enumerate(steps, 1):
        ui.say(f"    {number}. {step}")
    ui.say()
    given = password or mail.environment_password()
    for attempt in range(1, ATTEMPTS + 1):
        question = say("ask_password", lang, what=what)
        secret = given or ui.secret(question[:1].upper() + question[1:])      # "Authorisation code (…)"
        given = None
        if provider and provider.key in ("gmail", "google_workspace"):
            secret = re.sub(r"\s+", "", secret)      # Google shows it as four groups of four
        if not secret:
            ui.say("  " + say("empty_password", lang))
            return False
        account = Account(address=address, password=secret, imap_host=imap_host, imap_port=imap_port,
                          smtp_host=smtp_host, smtp_port=smtp_port, smtp_security=security,
                          imap_id=bool(provider and provider.imap_id))
        ui.say("  " + say("checking", lang))
        problem = verify(account, provider, lang, ui, wait=wait, sleep=sleep)
        if problem is None:
            ui.say("  " + say("saving", lang))
            save(home, config, account, provider, current)
            ui.ok(say("bound", lang, address=address))
            return True
        if problem.kind != "auth":
            break                                    # a network problem: another password will not help
        if attempt < ATTEMPTS:
            ui.say("  " + say("again", lang))
        else:
            ui.say("  " + say("gave_up", lang, n=ATTEMPTS))
    ui.say("  " + say("not_saved", lang))
    return False


def check(home: Path, config: Any, lang: str, ui: Any) -> bool:
    """For dealora doctor: sign in to both servers with what is saved."""
    current = config.settings()
    account = mail.account_from(lambda key: current.get(key), home / ".env")
    if account is None:
        ui.bad(say("check_none", lang))
        return False
    provider = providers.PROVIDERS.get(str(current.get("mail_provider") or ""))
    try:
        client.smtp_check(account)
        client.imap_close(client.imap_connect(account))
    except MailError as exc:
        port = account.smtp_port if exc.where == "smtp" else account.imap_port
        ui.bad(say("check_failed", lang, address=account.address, problem=explain(exc, port, provider, lang)))
        return False
    ui.ok(say("check_ok", lang, address=account.address))
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("home", type=Path, help="the employee's profile home")
    parser.add_argument("--profile", required=True, help="the employee's profile name")
    parser.add_argument("--address", help="the mailbox address (otherwise asked)")
    parser.add_argument("--lang", help="zh-hant, zh or en (default: from the terminal's language)")
    parser.add_argument("--check", action="store_true", help="sign in once with what is saved; change nothing")
    args = parser.parse_args(argv)
    hermes = os.environ.get("HERMES") or ""
    if not hermes:
        print("mailbind: HERMES (the agent runtime's command) is not set; run it as dealora mail", file=sys.stderr)
        return 2
    home, lang = args.home.expanduser(), language(args.lang)
    config = Config(hermes, args.profile)
    if args.check:
        return 0 if check(home, config, lang, Terminal()) else 1
    ui = make_terminal(hermes)
    try:
        return 0 if bind(home, config, lang, ui, address=args.address) else 1
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())

"""The owner's own mailbox: which service an address is on, and the messages she sends and reads."""

from email.message import EmailMessage

import pytest

from dealora.mail import allowed, message, providers, read_env_file, signature_text, write_env_value


def raw(sender, to, subject, body, **headers):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, subject
    msg["Message-ID"] = headers.pop("message_id", f"<{abs(hash((sender, subject, body)))}@mail.example>")
    for name, value in headers.items():
        msg[name.replace("_", "-")] = value
    msg.set_content(body)
    return msg.as_bytes()


def test_free_mailboxes_are_known_by_their_domain():
    assert providers.identify("someone@gmail.com").provider.key == "gmail"
    assert providers.identify("someone@foxmail.com").provider.key == "qq"
    netease = providers.identify("someone@163.com").provider
    assert netease.imap_id and netease.secret == "auth_code"
    for address in ("a@outlook.com", "a@hotmail.co.uk", "a@live.cn", "a@outlook.com.hk"):
        assert providers.identify(address).provider.supported is False


def test_a_company_domain_is_known_by_its_mail_servers():
    workspace = providers.identify("boss@bakery.example", lookup_mx=lambda d: ("aspmx.l.google.com",))
    assert workspace.provider.key == "google_workspace" and workspace.imap_host == "imap.gmail.com"
    exmail = providers.identify("boss@bakery.example", lookup_mx=lambda d: ("mxbiz1.qq.com", "mxbiz2.qq.com"))
    assert exmail.provider.key == "exmail"
    m365 = providers.identify("boss@bakery.example", lookup_mx=lambda d: ("bakery-example.mail.protection.outlook.com",))
    assert not m365.provider.supported and "微軟" in m365.provider.why_not_in("zh-hant")


def test_an_unknown_host_gets_its_servers_guessed():
    found = providers.identify("boss@tiny.example", lookup_mx=lambda d: ("mx.hosting.example",),
                               guess=lambda d: (f"mail.{d}", f"mail.{d}"))
    assert not found.known and (found.imap_host, found.smtp_host) == ("mail.tiny.example", "mail.tiny.example")
    reachable = {("imap.tiny.example", 993), ("smtp.tiny.example", 587)}
    assert providers.guess_servers("tiny.example", reachable=lambda h, p, t: (h, p) in reachable) == \
        ("imap.tiny.example", "smtp.tiny.example")
    with pytest.raises(ValueError):
        providers.split_address("not an address")


def test_steps_come_in_the_wizards_language():
    gmail = providers.PROVIDERS["gmail"]
    assert "apppasswords" in gmail.steps_in("zh")[1] and "Create" in gmail.steps_in("en")[2]
    assert gmail.steps_in("fr") == gmail.steps_in("zh-hant")


def test_the_allowlist_and_the_env_file(tmp_path):
    assert allowed("anyone@x.example", [])
    assert allowed("me@test.example", ["@test.example"]) and allowed("me@test.example", "me@test.example, b@c.example")
    assert not allowed("buyer@real.example", ["@test.example"])
    env = tmp_path / ".env"
    env.write_text('DEEPSEEK_API_KEY=sk-x # the key\nEMAIL_PASSWORD="abcd efgh ijkl mnop"\n# note\n')
    assert read_env_file(env)["EMAIL_PASSWORD"] == "abcd efgh ijkl mnop" and read_env_file(env)["DEEPSEEK_API_KEY"] == "sk-x"
    for password in ("plainAppPassword16", 'we"ird \\ pass #1', "it's ok", "ab-cd-ef"):
        write_env_value(env, "EMAIL_PASSWORD", password)
        assert read_env_file(env)["EMAIL_PASSWORD"] == password and read_env_file(env)["DEEPSEEK_API_KEY"] == "sk-x"
    assert env.read_text().count("EMAIL_PASSWORD") == 1 and env.stat().st_mode & 0o777 == 0o600
    assert signature_text(["A", "B"]) == "A\nB" and signature_text("A\\nB") == "A\nB"


def test_an_outgoing_message_is_plain_and_in_the_owners_name():
    msg = message.compose(from_addr="owner@shop.example", from_name="陳大文", to="buyer@acme.example",
                          subject="合作", body="您好", signature="陳大文\n好味麵包")
    text = msg.as_string()
    assert "=?utf-8?" in msg["From"].lower() or "陳大文" in str(msg["From"])
    assert msg["Message-ID"].endswith("@shop.example>") and msg.get_content_type() == "text/plain"
    assert msg.get_content().rstrip().endswith("好味麵包")
    assert "X-Mailer" not in text and "Dora" not in text and "AI" not in text
    again = message.compose(from_addr="o@shop.example", from_name="", to="b@a.example", subject="Re: 合作",
                            body="您好\n\n陳大文\n好味麵包", signature="陳大文\n好味麵包",
                            in_reply_to="<b@a.example>", references=["<first@shop.example>"])
    assert again.get_content().count("好味麵包") == 1                   # not signed twice
    assert again["In-Reply-To"] == "<b@a.example>" and again["References"] == "<first@shop.example> <b@a.example>"


def test_parsing_a_reply_html_cc_and_attachments():
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Cc"] = "Mary Lee <Mary@Acme.example>", "owner@shop.example", "boss@acme.example"
    msg["Subject"], msg["Message-ID"] = "Re: 合作", "<r1@acme.example>"
    msg["In-Reply-To"], msg["References"] = "<o1@shop.example>", "<o0@shop.example> <o1@shop.example>"
    msg.set_content("Plain part")
    msg.add_alternative("<html><body><p>Hello <b>there</b></p><div>Price?</div><style>p{}</style></body></html>",
                        subtype="html")
    msg.add_attachment(b"%PDF-1", maintype="application", subtype="pdf", filename="menu.pdf")
    parsed = message.parse(msg.as_bytes())
    assert (parsed.from_addr, parsed.from_name, parsed.cc) == ("mary@acme.example", "Mary Lee", ["boss@acme.example"])
    assert parsed.thread_ids() == ["<o1@shop.example>", "<o0@shop.example>"]
    assert parsed.text == "Plain part" and parsed.attachments[0]["filename"] == "menu.pdf"
    assert not parsed.auto_reply and not parsed.bounce
    assert message.html_to_text("<p>Hello <b>there</b></p><div>Price?</div>") == "Hello there\n\nPrice?"


def test_automatic_replies_and_quoted_text():
    away = message.parse(raw("mary@acme.example", "owner@shop.example", "自動回覆：休假中", "1 月 5 日回來",
                             Auto_Submitted="auto-replied"))
    assert away.auto_reply
    reply = "好的，請報價。\n\nOn Thu, 3 Dec 2026 at 10:00, Owner <owner@shop.example> wrote:\n> 您好\n> 我們做麵包"
    assert message.new_text(reply) == "好的，請報價。"
    assert message.new_text("可以\n\n在 2026年12月3日 週四 10:00，Owner <owner@shop.example> 寫道：\n> 舊的") == "可以"
    assert message.new_text("> 只有引用") == "> 只有引用"                 # nothing new: keep it all


def test_a_bounce_names_the_address_that_failed():
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = "Mail Delivery System <MAILER-DAEMON@mx.example>", "owner@shop.example", \
        "Undelivered Mail Returned to Sender"
    msg["Content-Type"] = 'multipart/report; report-type=delivery-status; boundary="b"'
    body = ('--b\nContent-Type: text/plain\n\nThe mail could not be delivered.\n\n'
            '--b\nContent-Type: message/delivery-status\n\nReporting-MTA: dns; mx.example\n\n'
            'Final-Recipient: rfc822; nobody@acme.example\nAction: failed\nStatus: 5.1.1\n\n'
            '--b\nContent-Type: text/rfc822-headers\n\nMessage-ID: <o1@shop.example>\nSubject: 合作\n\n--b--\n')
    bounce = message.parse(msg.as_bytes().split(b"\n\n", 1)[0] + b"\n\n" + body.encode())
    assert bounce.bounce and bounce.failed_recipients == ["nobody@acme.example"]
    assert bounce.original_message_id == "<o1@shop.example>" and "<o1@shop.example>" in bounce.thread_ids()


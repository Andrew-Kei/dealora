"""Text the system itself writes for the boss, in the three languages of the workbench.

Almost everything the boss reads is either written by the employee or worded by the workbench
from codes. What is left is here: the few records the system creates on its own and stores as
text, and the name of the language the employee is told to use with the boss.
"""

from __future__ import annotations

from typing import Any

LANGUAGES = ("zh-hant", "zh", "en")
DEFAULT_LANGUAGE = "zh-hant"

# How the per-turn status note names the language she speaks to the boss in.
BOSS_LANGUAGE = {
    "zh-hant": "繁體中文書面語（香港用詞，不用口語粵語），稱呼「老闆」",
    "zh": "简体中文，称呼「老板」",
    "en": "English (plain business English; address the boss as \"you\")",
}

TEXT: dict[str, dict[str, Any]] = {
    "no_next_step.title": {
        "zh-hant": "{company} 沒有下一步",
        "zh": "{company} 没有下一步",
        "en": "{company} has no next step",
    },
    "no_next_step.detail": {
        "zh-hant": "這家公司正在跟進，但目前沒有任何下一步安排，Dora 經兩次提醒仍未補上。請決定繼續跟進還是結案。",
        "zh": "这家公司正在跟进，但目前没有任何下一步安排，Dora 经两次提醒仍未补上。请决定继续跟进还是结案。",
        "en": "This company is being worked but has no next step, and Dora has not added one after two reminders. "
              "Please decide whether to keep working it or close it.",
    },
    "no_next_step.options": {
        "zh-hant": ["繼續跟進", "結案"],
        "zh": ["继续跟进", "结案"],
        "en": ["Keep working it", "Close it"],
    },
    # The daily review the system keeps on her agenda (stored under its own fixed title).
    "follow_up.first.title": {
        "zh-hant": "跟進 {company}（到期沒回就跟進）",
        "zh": "跟进 {company}（到期没回就跟进）",
        "en": "Follow up with {company} if no reply",
    },
    "follow_up.after_reply.title": {
        "zh-hant": "跟進 {company}（對方回過信，到期沒再回就跟進一次）",
        "zh": "跟进 {company}（对方回过信，到期没再回就跟进一次）",
        "en": "Follow up with {company} if they go quiet",
    },
    "follow_up.last.title": {
        "zh-hant": "跟進 {company}（已經跟進過兩次：到期仍沒回就結案）",
        "zh": "跟进 {company}（已经跟进过两次：到期仍没回就结案）",
        "en": "Last check on {company}: close if still no reply",
    },
    "follow_up.first.note": {
        "zh-hant": "到時還沒回覆，她就跟進。",
        "zh": "到时还没回复，她就跟进。",
        "en": "If they have not replied by then, she follows up.",
    },
    "follow_up.after_reply.note": {
        "zh-hant": "對方回覆過；到時沒再回，她就跟進一次。",
        "zh": "对方回复过；到时没再回，她就跟进一次。",
        "en": "They have replied before; if they go quiet, she follows up once.",
    },
    "follow_up.last.note": {
        "zh-hant": "已經跟進過兩次；到時仍沒回覆，她就結案。",
        "zh": "已经跟进过两次；到时仍没回复，她就结案。",
        "en": "She has followed up twice; if there is still no reply, she closes the file.",
    },
    "follow_up.first.next": {
        "zh-hant": "等回覆；到期沒回就跟進",
        "zh": "等回复；到期没回就跟进",
        "en": "Waiting for a reply; follow up if none",
    },
    "follow_up.after_reply.next": {
        "zh-hant": "等回覆；對方回過信，到期沒再回就跟進一次",
        "zh": "等回复；对方回过信，到期没再回就跟进一次",
        "en": "Waiting for a reply; follow up once if they go quiet",
    },
    "follow_up.last.next": {
        "zh-hant": "等回覆；已經跟進過兩次：到期仍沒回就結案",
        "zh": "等回复；已经跟进过两次：到期仍没回就结案",
        "en": "Waiting for a reply; close the file if none",
    },
    "daily_review.title": {
        "zh-hant": "每日復盤",
        "zh": "每日复盘",
        "en": "Daily review",
    },
    "daily_review.note": {
        "zh-hant": "系統每天定時提醒",
        "zh": "系统每天定时提醒",
        "en": "A reminder the system sets every day",
    },
    # The owner's mailbox stopped working: told to the boss once, as a notice in the conversation.
    "mail_problem.auth.title": {
        "zh-hant": "郵箱不接受密碼，信發不出去",
        "zh": "邮箱不接受密码，信发不出去",
        "en": "The mailbox refused its password",
    },
    "mail_problem.auth.body": {
        "zh-hant": "{address} 不接受目前存着的密碼（伺服器回覆：{detail}）。為免郵箱因多次登入失敗被鎖，"
                   "Dora 已停下發信和收信。請在終端機執行 dealora mail 重新綁定郵箱，綁好後她會自己接着做。",
        "zh": "{address} 不接受目前存着的密码（服务器回复：{detail}）。为免邮箱因多次登录失败被锁，"
              "Dora 已停下发信和收信。请在终端运行 dealora mail 重新绑定邮箱，绑好后她会自己接着做。",
        "en": "{address} no longer accepts the stored password (the server said: {detail}). So that repeated "
              "failed sign-ins do not lock the mailbox, Dora has stopped sending and reading mail. Run "
              "dealora mail in a terminal to bind the mailbox again; she carries on by herself afterwards.",
    },
    "mail_problem.connect.title": {
        "zh-hant": "連不上郵箱",
        "zh": "连不上邮箱",
        "en": "The mailbox cannot be reached",
    },
    "mail_problem.connect.body": {
        "zh-hant": "連不上 {host}（{detail}）。系統每隔幾分鐘會再試一次，這段時間的回信不會丟，連上後就會讀到。"
                   "一直連不上的話，請檢查這台電腦的網絡，或執行 dealora doctor 看看。",
        "zh": "连不上 {host}（{detail}）。系统每隔几分钟会再试一次，这段时间的回信不会丢，连上后就会读到。"
              "一直连不上的话，请检查这台电脑的网络，或运行 dealora doctor 看看。",
        "en": "{host} cannot be reached ({detail}). The system tries again every few minutes; replies that arrive "
              "meanwhile are not lost and are read once it connects. If this lasts, check this computer's network "
              "or run dealora doctor.",
    },
    "spend.unpriced.title": {
        "zh-hant": "有個模型查不到價格", "zh": "有个模型查不到价格", "en": "A model has no known price",
    },
    "spend.unpriced.body": {
        "zh-hant": "她在用 {models}，查不到它的價格，所以每日花費上限管不住它的花費。"
                   "請執行 dealora model 填上它的價格，或者改成按 token 數量設上限。",
        "zh": "她在用 {models}，查不到它的价格，所以每日花费上限管不住它的花费。"
              "请运行 dealora model 填上它的价格，或者改成按 token 数量设上限。",
        "en": "She is using {models}, which has no known price, so the daily spending cap cannot hold it. "
              "Run dealora model to give it a price, or cap her by tokens instead.",
    },
}


def language(value: Any) -> str:
    return value if value in LANGUAGES else DEFAULT_LANGUAGE


def text(key: str, lang: Any, **values: Any) -> Any:
    entry = TEXT[key][language(lang)]
    return entry.format(**values) if isinstance(entry, str) else list(entry)

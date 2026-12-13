#!/usr/bin/env python3
"""The lines `dealora`, its setup and its installer print, in the boss's language.

    lines.py <profile home> KEY [NAME=VALUE ...] [--lang zh-hant|zh|en]
    lines.py <profile home> language

prints one line (or, for "installed", the closing block) with its {NAME}s filled in; "language"
prints only her language. Her language is the one the boss chose: in the workbench (kept in her
records), else in the setup wizard (her company profile); before either, the terminal's. The setup
wizard and the binders (dealora model, mail, telegram, whatsapp) carry their own texts, and are
told this language. `dealora doctor` and the maintenance commands (logs, service files, uninstall)
speak English.

Standard library only (Python 3.9+), like the rest of the setup tools.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bindkit import LANGUAGES, language, phrase  # noqa: E402

TEXT: dict[str, dict[str, str]] = {
    # employee/setup.sh
    "creating": {
        "zh-hant": "為她建立 Hermes 設定檔 {profile}。",
        "zh": "为她创建 Hermes 配置 {profile}。",
        "en": "Creating her Hermes profile, {profile}.",
    },
    "setting_up": {
        "zh-hant": "正在寫她的職位說明、技能和設定，不用一分鐘。",
        "zh": "正在写她的职位说明、技能和设置，不到一分钟。",
        "en": "Writing her job description, skills and settings: under a minute.",
    },
    "upgrade_running": {
        "zh-hant": "她正在工作：先讓她停下（dealora stop），再執行一次 setup。"
                   "換成真實郵件時，她在模擬市場的記錄會移到封存資料夾。",
        "zh": "她正在工作：先让她停下（dealora stop），再运行一次 setup。"
              "换成真实邮件时，她在模拟市场的记录会移到归档文件夹。",
        "en": "She is running: stop her first (dealora stop), then run setup again. "
              "On the way to real mail, her records from the practice market move to the archive.",
    },
    "upgrade_moving": {
        "zh-hant": "把她在模擬市場的記錄移到 {archive}：她用真實郵件重新開始。",
        "zh": "把她在模拟市场的记录移到 {archive}：她用真实邮件重新开始。",
        "en": "Moving her records from the practice market to {archive}: she starts afresh with real mail.",
    },
    "upgrade_conversation": {
        "zh-hant": "她原來的對話還開著：在工作台把它封存，就會開始新的對話。",
        "zh": "她原来的对话还开着：在工作台把它归档，就会开始新的对话。",
        "en": "Her old conversation is still open: archive it in the workbench to start a fresh one.",
    },
    "no_model": {
        "zh-hant": "還沒有選模型：選好之前她不能工作。執行 dealora model 來選。",
        "zh": "还没有选模型：选好之前她不能工作。运行 dealora model 来选。",
        "en": "No model yet: she cannot work until you choose one with dealora model.",
    },
    "no_mail": {
        "zh-hant": "還沒有綁定郵箱：她可以做研究，但不能發信。執行 dealora mail 來綁定。",
        "zh": "还没有绑定邮箱：她可以做研究，但不能发信。运行 dealora mail 来绑定。",
        "en": "No mailbox yet: she can research, but not send. Bind one with dealora mail.",
    },
    "ready": {
        "zh-hant": "好了：她為 {company} 工作。",
        "zh": "好了：她为 {company} 工作。",
        "en": "Done: she works for {company}.",
    },
    # employee/onboard.py render
    "render_backed_up": {
        "zh-hant": "  原來的 {path} 已經存到 {folder}。",
        "zh": "  原来的 {path} 已经存到 {folder}。",
        "en": "  The {path} that was there before is saved in {folder}.",
    },
    "render_kept": {
        "zh-hant": "  {path} 在上次設定之後改過，所以保留下來；新的版本在 {folder}"
                   "（要換上新的：dealora setup --force）。",
        "zh": "  {path} 在上次设置之后改过，所以保留下来；新的版本在 {folder}"
              "（要换上新的：dealora setup --force）。",
        "en": "  {path} was changed since setup, so it is kept; the new version is in {folder} "
              "(dealora setup --force replaces it).",
    },
    # bin/dealora: setup, model, mail, telegram, whatsapp
    "upgrade_stopping": {
        "zh-hant": "先讓她停下：她在模擬市場的記錄會移到封存資料夾，她用真實郵件重新開始。",
        "zh": "先让她停下：她在模拟市场的记录会移到归档文件夹，她用真实邮件重新开始。",
        "en": "Stopping her: her records from the practice market move to the archive, "
              "and she starts afresh with real mail.",
    },
    "next_docker": {
        "zh-hant": "下一步：docker compose up -d dealora（她已經在工作的話：docker compose restart dealora）。",
        "zh": "下一步：docker compose up -d dealora（她已经在工作的话：docker compose restart dealora）。",
        "en": "Next: docker compose up -d dealora (if she is already running: docker compose restart dealora).",
    },
    "restart": {
        "zh-hant": "她正在工作：執行 dealora restart，改動才會生效。",
        "zh": "她正在工作：运行 dealora restart，改动才会生效。",
        "en": "She is running: dealora restart, for the change to take effect.",
    },
    "next_start": {
        "zh-hant": "下一步：執行 dealora start，讓她開工。",
        "zh": "下一步：运行 dealora start，让她开工。",
        "en": "Next: dealora start, and she gets to work.",
    },
    "no_employee": {
        "zh-hant": "還沒有設定她：先執行 dealora setup。",
        "zh": "还没有设置她：先运行 dealora setup。",
        "en": "No employee yet: run dealora setup first.",
    },
    # bin/dealora start
    "start_no_model": {
        "zh-hant": "還沒有選模型：她不能思考，在你執行 dealora model 之前甚麼都不會做。",
        "zh": "还没有选模型：她不能思考，在你运行 dealora model 之前什么都不会做。",
        "en": "No model chosen: she cannot think, so she does nothing until you run dealora model.",
    },
    "start_no_mail": {
        "zh-hant": "還沒有綁定郵箱：她會做研究、找聯絡人，但在你執行 dealora mail 之前一封信也不會發。",
        "zh": "还没有绑定邮箱：她会做研究、找联系人，但在你运行 dealora mail 之前一封信也不会发。",
        "en": "No mailbox bound: she researches and finds contacts, but sends nothing until you run dealora mail.",
    },
    "already_running": {
        "zh-hant": "她已經在工作了。",
        "zh": "她已经在工作了。",
        "en": "She is already running.",
    },
    "port_taken": {
        "zh-hant": "連接埠 {port} 被另一個程式佔用了（另一個 Hermes？）："
                   "執行 WEBAPP_PORT=9130 dealora setup，再執行 dealora start。",
        "zh": "端口 {port} 被另一个程序占用了（另一个 Hermes？）："
              "运行 WEBAPP_PORT=9130 dealora setup，再运行 dealora start。",
        "en": "Port {port} is taken by another program (another Hermes?): "
              "run WEBAPP_PORT=9130 dealora setup, then dealora start.",
    },
    "starting_service": {
        "zh-hant": "正在讓她開工（她會在你登入時自己開工：{how}）。",
        "zh": "正在让她开工（她会在你登录时自己开工：{how}）。",
        "en": "Starting her (she starts by herself when you log in: {how}).",
    },
    "service_failed": {
        "zh-hant": "她沒有啟動起來，請看 dealora logs。",
        "zh": "她没有启动起来，请看 dealora logs。",
        "en": "The service did not start her; see dealora logs.",
    },
    "no_bundle": {
        "zh-hant": "{folder} 裏沒有工作台：她照常工作，但沒有東西可以打開（見 dealora doctor）。",
        "zh": "{folder} 里没有工作台：她照常工作，但没有东西可以打开（见 dealora doctor）。",
        "en": "No workbench in {folder}: she works, but there is nothing to open (see dealora doctor).",
    },
    "starting": {
        "zh-hant": "正在讓她開工（記錄寫在 {log}）。",
        "zh": "正在让她开工（日志写在 {log}）。",
        "en": "Starting her (log: {log}).",
    },
    "gateway_stopped": {
        "zh-hant": "她在啟動時停了下來，請看 dealora logs。",
        "zh": "她在启动时停了下来，请看 dealora logs。",
        "en": "She stopped while starting; see dealora logs.",
    },
    "no_answer": {
        "zh-hant": "工作台 90 秒內沒有回應，請看 dealora logs。",
        "zh": "工作台 90 秒内没有响应，请看 dealora logs。",
        "en": "The workbench did not answer within 90 seconds; see dealora logs.",
    },
    "at_work": {
        "zh-hant": "她開工了。",
        "zh": "她开工了。",
        "en": "She is at work.",
    },
    # bin/dealora open
    "not_running": {
        "zh-hant": "她沒有在工作：執行 dealora start。",
        "zh": "她没有在工作：运行 dealora start。",
        "en": "She is not running: dealora start.",
    },
    "open_not_answering": {
        "zh-hant": "她的工作台在連接埠 {port} 還沒有回應：請看 dealora logs。",
        "zh": "她的工作台在端口 {port} 还没有响应：请看 dealora logs。",
        "en": "Her workbench does not answer on port {port} yet: see dealora logs.",
    },
    "no_link": {
        "zh-hant": "拿不到登入連結（她在工作嗎？看 dealora status）。",
        "zh": "拿不到登录链接（她在工作吗？看 dealora status）。",
        "en": "No sign-in link (is she running? see dealora status).",
    },
    "workbench_link": {
        "zh-hant": "  工作台：{link}",
        "zh": "  工作台：{link}",
        "en": "  Workbench: {link}",
    },
    "link_once": {
        "zh-hant": "  這條連結一分鐘內有效，只能用一次。以後要打開工作台：dealora open",
        "zh": "  这条链接一分钟内有效，只能用一次。以后要打开工作台：dealora open",
        "en": "  The link works once, within a minute. To open the workbench later: dealora open",
    },
    # bin/dealora stop
    "stopping_service": {
        "zh-hant": "正在讓她停下（下次登入時她會自己開工，或執行 dealora start）。",
        "zh": "正在让她停下（下次登录时她会自己开工，或运行 dealora start）。",
        "en": "Stopping her (she starts again by herself at your next login, or with dealora start).",
    },
    "stopping": {
        "zh-hant": "正在讓她停下（pid {pid}）。",
        "zh": "正在让她停下（pid {pid}）。",
        "en": "Stopping her (pid {pid}).",
    },
    "not_running_stop": {
        "zh-hant": "她沒有在工作。",
        "zh": "她没有在工作。",
        "en": "She is not running.",
    },
    # bin/dealora service
    "service_on": {
        "zh-hant": "  以後她會在你登入時自己開工（{how}）。",
        "zh": "  以后她会在你登录时自己开工（{how}）。",
        "en": "  She starts by herself when you log in now ({how}).",
    },
    "service_off": {
        "zh-hant": "  以後她不會自己開工了。",
        "zh": "  以后她不会自己开工了。",
        "en": "  She no longer starts by herself.",
    },
    "service_none": {
        "zh-hant": "  本來就沒有設定她自己開工。",
        "zh": "  本来就没有设置她自己开工。",
        "en": "  She was not set to start by herself.",
    },
    "service_removed": {
        "zh-hant": "以後要她開工：執行 dealora start。",
        "zh": "以后要她开工：运行 dealora start。",
        "en": "From now on she runs only when started: dealora start.",
    },
    "service_status_on": {
        "zh-hant": "  她會在你登入時自己開工（{how}）。",
        "zh": "  她会在你登录时自己开工（{how}）。",
        "en": "  She starts by herself when you log in ({how}).",
    },
    "service_status_off": {
        "zh-hant": "  她只在執行 dealora start 時開工（dealora service install：登入時自己開工）。",
        "zh": "  她只在运行 dealora start 时开工（dealora service install：登录时自己开工）。",
        "en": "  She starts only with dealora start (dealora service install: by herself when you log in).",
    },
    # bin/dealora status (employee/scripts/status.py prints the rest)
    "status_running": {
        "zh-hant": "● 工作中　設定檔 {profile}，在 {root}",
        "zh": "● 工作中　配置 {profile}，在 {root}",
        "en": "● At work   profile {profile} in {root}",
    },
    "status_stopped": {
        "zh-hant": "○ 已停下　設定檔 {profile}，在 {root}",
        "zh": "○ 已停下　配置 {profile}，在 {root}",
        "en": "○ Stopped   profile {profile} in {root}",
    },
    "sells_for": {
        "zh-hant": "  為 {company} 做銷售",
        "zh": "  为 {company} 做销售",
        "en": "  Sells for {company}",
    },
    "status_workbench": {
        "zh-hant": "  工作台：http://127.0.0.1:{port}/（要登入連結：dealora open）",
        "zh": "  工作台：http://127.0.0.1:{port}/（要登录链接：dealora open）",
        "en": "  Workbench: http://127.0.0.1:{port}/ (dealora open for a sign-in link)",
    },
    "status_port_other": {
        "zh-hant": "  連接埠 {port} 有回應，但不是她（另一個 Hermes？）",
        "zh": "  端口 {port} 有响应，但不是她（另一个 Hermes？）",
        "en": "  Port {port} answers, but for another program (another Hermes?)",
    },
    # employee/scripts/status.py
    "st_no_work": {
        "zh-hant": "  還沒有工作記錄：她第一次開工後就會有。",
        "zh": "  还没有工作记录：她第一次开工后就会有。",
        "en": "  No work recorded yet: her records start the first time she runs.",
    },
    "st_clock": {
        "zh-hant": "  她那邊現在是 {time}（{zone}）",
        "zh": "  她那边现在是 {time}（{zone}）",
        "en": "  {time} on her clock ({zone})",
    },
    "st_today": {
        "zh-hant": "  今天：找到 {found} 家公司，研究了 {researched} 家，首封信 {first} 封，跟進 {follow} 封，"
                   "回信 {replies} 封，約到會議 {meetings} 個",
        "zh": "  今天：找到 {found} 家公司，调研了 {researched} 家，首封信 {first} 封，跟进 {follow} 封，"
              "回信 {replies} 封，约到会议 {meetings} 个",
        "en": "  Today: {found} companies found, {researched} researched, {first} first emails, "
              "{follow} follow-ups, {replies} replies, {meetings} meetings booked",
    },
    "st_spent": {
        "zh-hant": "  今天花了：{money}（估算）",
        "zh": "  今天花了：{money}（估算）",
        "en": "  Spent today: {money} (estimated)",
    },
    "st_tokens": {
        "zh-hant": "，{used:.1f} / {cap:g} 百萬 token",
        "zh": "，{used:.1f} / {cap:g} 百万 token",
        "en": ", {used:.1f} of {cap:g} million tokens",
    },
    "st_capped": {
        "zh-hant": "；已到上限：只處理回信、你的話和每日總結",
        "zh": "；已到上限：只处理回信、你的话和每日总结",
        "en": "; cap reached: replies, the boss and the daily review only",
    },
    "st_pipeline": {
        "zh-hant": "  客戶：{stages}",
        "zh": "  客户：{stages}",
        "en": "  Pipeline: {stages}",
    },
    "st_pipeline_empty": {
        "zh-hant": "還沒有",
        "zh": "还没有",
        "en": "empty",
    },
    "st_waiting": {
        "zh-hant": "  等你：{replies} 封未讀回信，{decisions} 件事要你決定",
        "zh": "  等你：{replies} 封未读回信，{decisions} 件事要你决定",
        "en": "  Waiting: {replies} unread replies, {decisions} decisions for you",
    },
    "st_scheduler_never": {
        "zh-hant": "  排程：還沒有跑過",
        "zh": "  排程：还没有运行过",
        "en": "  Scheduler: never ran",
    },
    "st_scheduler_ok": {
        "zh-hant": "  排程：{seconds} 秒前跑過",
        "zh": "  排程：{seconds} 秒前运行过",
        "en": "  Scheduler: last tick {seconds}s ago",
    },
    "st_scheduler_silent": {
        "zh-hant": "  排程：{minutes} 分鐘沒有動靜（她在工作嗎？）",
        "zh": "  排程：{minutes} 分钟没有动静（她在工作吗？）",
        "en": "  Scheduler: silent for {minutes} min (is she running?)",
    },
    "st_mailbox_read": {
        "zh-hant": "  郵箱：{time} 讀過",
        "zh": "  邮箱：{time} 读过",
        "en": "  Mailbox: last read {time}",
    },
    "st_mailbox_unread": {
        "zh-hant": "  郵箱：還沒讀過",
        "zh": "  邮箱：还没读过",
        "en": "  Mailbox: not read yet",
    },
    "st_paused": {
        "zh-hant": "  {since} 起暫停中：她會回你的話，但不發信、不開始新工作（dealora resume，或在手機上發 /resume）",
        "zh": "  {since} 起暂停中：她会回你的话，但不发信、不开始新工作（dealora resume，或在手机上发 /resume）",
        "en": "  Paused since {since}: she answers you but sends nothing and starts no new work "
              "(dealora resume, or /resume on your phone)",
    },
    "st_problem": {
        "zh-hant": "  問題：{problem}",
        "zh": "  问题：{problem}",
        "en": "  Problem: {problem}",
    },
    "problem_scheduler": {
        "zh-hant": "排程沒有給她任何事件：{problem}",
        "zh": "排程没有给她任何事件：{problem}",
        "en": "the scheduler feeds her nothing: {problem}",
    },
    "problem_mail_password": {
        "zh-hant": "郵箱拒絕了密碼（{since} 起）：她發不了也讀不了信；請執行 dealora mail",
        "zh": "邮箱拒绝了密码（{since} 起）：她发不了也读不了信；请运行 dealora mail",
        "en": "the mailbox refused its password (since {since}): she sends and reads nothing; run dealora mail",
    },
    "problem_mail_down": {
        "zh-hant": "連不上郵箱（{since} 起）：{detail}",
        "zh": "连不上邮箱（{since} 起）：{detail}",
        "en": "the mailbox cannot be reached (since {since}): {detail}",
    },
    "pause_nothing": {
        "zh-hant": "  沒有甚麼可暫停的：她還沒開工過。",
        "zh": "  没有什么可暂停的：她还没开工过。",
        "en": "  Nothing to pause: she has not run yet.",
    },
    "paused": {
        "zh-hant": "  已暫停：她做完手上的事，之後只回你的話（dealora resume 讓她繼續）。",
        "zh": "  已暂停：她做完手上的事，之后只回你的话（dealora resume 让她继续）。",
        "en": "  Paused: she finishes what she is doing, then only answers you (dealora resume to carry on).",
    },
    "already_paused": {
        "zh-hant": "  她已經暫停了（dealora resume 讓她繼續）。",
        "zh": "  她已经暂停了（dealora resume 让她继续）。",
        "en": "  She is already paused (dealora resume to carry on).",
    },
    "resumed": {
        "zh-hant": "  她繼續工作了。",
        "zh": "  她继续工作了。",
        "en": "  She carries on.",
    },
    "not_paused": {
        "zh-hant": "  她本來就沒有暫停。",
        "zh": "  她本来就没有暂停。",
        "en": "  She was not paused.",
    },
    # install.sh
    "install_no_model": {
        "zh-hant": "還沒有選模型：先執行 dealora model，再執行 dealora start。",
        "zh": "还没有选模型：先运行 dealora model，再运行 dealora start。",
        "en": "No model chosen yet: dealora model, then dealora start.",
    },
    "install_old_version": {
        "zh-hant": "她還在跑舊的版本：執行 dealora restart，換成新的版本。",
        "zh": "她还在运行旧的版本：运行 dealora restart，换成新的版本。",
        "en": "She is running the old version: dealora restart, for the new one to take over.",
    },
    "installed": {
        "zh-hant": "\n  Dealora 裝好了。\n"
                   "    dealora open      打開工作台（每次一條新的登入連結）\n"
                   "    dealora status    她今天做了甚麼、花了多少、甚麼在等你\n"
                   "    dealora stop      讓她停下；dealora start 讓她再開工\n"
                   "    dealora doctor    檢查安裝\n"
                   "  找不到 dealora 命令的話，開一個新的終端機視窗，或把 ~/.local/bin 加進 PATH。",
        "zh": "\n  Dealora 装好了。\n"
              "    dealora open      打开工作台（每次一条新的登录链接）\n"
              "    dealora status    她今天做了什么、花了多少、什么在等你\n"
              "    dealora stop      让她停下；dealora start 让她再开工\n"
              "    dealora doctor    检查安装\n"
              "  找不到 dealora 命令的话，开一个新的终端窗口，或把 ~/.local/bin 加进 PATH。",
        "en": "\n  Dealora is installed.\n"
              "    dealora open      the workbench (a new sign-in link each time)\n"
              "    dealora status    what she did today, what she spent, what waits for you\n"
              "    dealora stop      stop her;  dealora start to start her again\n"
              "    dealora doctor    check the installation\n"
              "  If the dealora command is not found, open a new terminal or add ~/.local/bin to PATH.",
    },
}

# The stages of a customer, as the workbench names them.
STAGES: dict[str, dict[str, str]] = {
    "new": {"zh-hant": "待調研", "zh": "待调研", "en": "to research"},
    "researched": {"zh-hant": "已調研", "zh": "已调研", "en": "researched"},
    "needs_contact": {"zh-hant": "待補聯絡方式", "zh": "待补联系方式", "en": "contact needed"},
    "emailed": {"zh-hant": "已發信", "zh": "已发信", "en": "emailed"},
    "replied": {"zh-hant": "已回覆", "zh": "已回复", "en": "replied"},
    "demo_booked": {"zh-hant": "已約會議", "zh": "已约会议", "en": "meeting booked"},
    "parked": {"zh-hant": "暫時擱置", "zh": "暂时搁置", "en": "on hold"},
    "closed": {"zh-hant": "已結案", "zh": "已结案", "en": "closed"},
}


def chosen_language(home: Path) -> Optional[str]:
    """The language the boss chose for her: in the workbench (kept in her records as the setting
    "language", see the plugin's Store.setting_get), else in the setup wizard; None before either."""
    db = home / "plugin-data" / "dealora" / "dealora.db"
    if db.is_file():
        try:
            with closing(sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=2)) as con:
                row = con.execute("SELECT value FROM meta WHERE key = 'setting.language'").fetchone()
            if row and row[0] in LANGUAGES:
                return str(row[0])
        except sqlite3.Error:
            pass
    try:
        value = json.loads((home / "employee" / "company.json").read_text(encoding="utf-8")).get("boss_language")
    except (OSError, ValueError, AttributeError):
        return None
    return str(value) if value in LANGUAGES else None


def boss_language(home: Path) -> str:
    """zh-hant, zh or en: the boss's choice, else the terminal's."""
    return language(chosen_language(home))


# A space between two Chinese characters (around a Chinese company name, say): spaces belong only
# between Chinese and Latin text.
_CJK_SPACE = re.compile(r"(?<=[\u3000-\u9fff\uff00-\uffef]) (?=[\u3000-\u9fff\uff00-\uffef])")


def line(key: str, lang: str, **values: Any) -> str:
    text = phrase(TEXT, key, lang, **values)
    return _CJK_SPACE.sub("", text) if lang.startswith("zh") else text


def stage(name: str, lang: str) -> str:
    names = STAGES.get(name)
    return (names.get(lang) or names["en"]) if names else name


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("home", type=Path, help="her profile home")
    parser.add_argument("key", choices=sorted([*TEXT, "language"]))
    parser.add_argument("values", nargs="*", metavar="NAME=VALUE")
    parser.add_argument("--lang", choices=LANGUAGES, help="this language, not hers")
    args = parser.parse_args(argv)
    lang = args.lang or boss_language(args.home.expanduser())
    if args.key == "language":
        print(lang)
        return 0
    values = dict(item.split("=", 1) for item in args.values if "=" in item)
    print(line(args.key, lang, **values))
    return 0


if __name__ == "__main__":
    sys.exit(main())

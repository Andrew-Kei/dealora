"""The plugin's side of the owner's mailbox: sending her emails, reading the replies on a timer,
and telling the boss (once) when the mailbox stops working.

A refused password stops all mail until the owner binds the mailbox again: providers lock a
mailbox after repeated failed sign-ins. An unreachable server is retried with growing pauses.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any

from . import core, inbox, messages, notifier
from .mail import MailError, client, message
from .mail.client import Account
from .mail.sync import MailSync

logger = logging.getLogger(__name__)

PROBLEM = "mail_problem"
RETRY_SECONDS = (120, 300, 600, 1800)      # an unreachable server: wait this long before trying again

_sync_lock = threading.Lock()
_sync_state: dict[str, Any] = {"next": 0.0, "failures": 0, "thread": None}


def account() -> Account | None:
    from . import mail
    return mail.account_from(core.setting, core.hermes_home() / ".env")


def _fingerprint(acct: Account | None) -> str:
    if acct is None:
        return ""
    return hashlib.sha256(f"{acct.address}\0{acct.password}\0{acct.imap_host}\0{acct.smtp_host}".encode()).hexdigest()[:16]


# ---------------------------------------------------------------- problems

def problem() -> dict[str, Any] | None:
    raw = core.store().meta_get(PROBLEM)
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def blocked(acct: Account | None) -> str | None:
    """Why mail must not be tried right now: the password this account still has was refused."""
    found = problem()
    if found and found.get("kind") == "auth" and found.get("account") == _fingerprint(acct):
        return found.get("detail") or "auth"
    return None


def record_problem(exc: MailError, acct: Account | None) -> None:
    s = core.store()
    fingerprint = _fingerprint(acct)
    old = problem() or {}
    same = old.get("kind") == exc.kind and old.get("account") == fingerprint
    entry = {"kind": exc.kind, "where": exc.where, "detail": exc.detail[:300], "account": fingerprint,
             "since": old.get("since") if same else core.now_label(), "told": bool(same and old.get("told"))}
    if not entry["told"] and exc.kind in ("auth", "connect", "timeout", "tls"):
        lang = core.setting("language")
        group = "auth" if exc.kind == "auth" else "connect"
        host = (acct.smtp_host if exc.where == "smtp" else acct.imap_host) if acct else ""
        report = s.report_add("notice", messages.text(f"mail_problem.{group}.title", lang),
                              messages.text(f"mail_problem.{group}.body", lang, address=acct.address if acct else "",
                                            host=host, detail=exc.detail[:160]))
        notifier.send(s, report)
        entry["told"] = True
    s.meta_set(PROBLEM, json.dumps(entry, ensure_ascii=False))
    logger.warning("dealora: mailbox problem (%s at %s): %s", exc.kind, exc.where, exc.detail[:200])


def clear_problem() -> None:
    s = core.store()
    if s.meta_get(PROBLEM):
        s.meta_set(PROBLEM, "")
        logger.info("dealora: the mailbox works again")


# ---------------------------------------------------------------- sending

def send(company: dict[str, Any], *, kind: str, to: str, subject: str, body: str,
         answering: dict[str, Any] | None, draft_id: int | None = None) -> dict[str, Any]:
    """Send one email of hers and record it. *answering* is the stored email this one continues
    (the reply she answers, or her own earlier email a follow-up chases): its Message-ID and
    References thread the new message under it. Raises PermissionError in words she can act on."""
    s = core.store()
    acct = account()
    if acct is None:
        raise PermissionError("邮箱还没绑好，信发不出去。这不是你能处理的：用 report_to_boss 告诉老板运行 dealora mail 绑定邮箱，"
                              "然后先做别的事（调研、找联系方式）。")
    if blocked(acct):
        raise PermissionError("邮箱不接受现在存着的密码，系统已经停下发信并告诉了老板。先做别的事，等老板重新绑好邮箱。")
    references: list[str] = []
    parent_id = None
    if answering:
        parent_id = answering.get("message_id")
        try:
            references = json.loads(answering.get("refs") or "[]") or []
        except ValueError:
            references = []
    signature = core.signature()
    try:
        msg = message.compose(from_addr=acct.address, from_name=core.owner_name(), to=to, subject=subject, body=body,
                              signature=signature, in_reply_to=parent_id, references=references)
    except ValueError as exc:
        # No SMTP attempt was made. A corrected draft can be tried immediately.
        raise PermissionError(f"邮件格式有误，未发出，请检查主题和地址（{exc}）。") from None
    chain = [ref for ref in references if ref != parent_id] + ([parent_id] if parent_id else [])
    email = s.send_email(company["id"], to, subject, message.with_signature(body, signature).rstrip("\n"),
                         from_addr=acct.address, kind=kind,
                         in_reply_to=answering["id"] if answering and answering["direction"] == "in" else None,
                         status="sending", message_id=str(msg["Message-ID"]), refs=chain or None, draft_id=draft_id,
                         from_name=core.owner_name() or None,
                         to_name=(answering or {}).get("from_name") if kind == "reply" else company.get("contact_name"))
    try:
        client.send(acct, msg, [to])
    except MailError as exc:
        if exc.delivery_uncertain:
            # Keep the duplicate guard and draft claim until a matching Sent copy confirms it.
            # Never manufacture a Sent copy for an unconfirmed submission.
            if s.email_set_status(email["id"], "sending", error=f"{exc.kind}: {exc.detail}"[:500]):
                return email
            return s.get_email(email["id"])  # the reader already saw a Sent copy or bounce
        s.email_set_status(email["id"], "failed", error=f"{exc.kind}: {exc.detail}"[:500])
        if exc.kind in ("auth", "connect", "timeout", "tls"):
            record_problem(exc, acct)
        raise PermissionError(_send_failure(exc, to)) from None
    if not s.email_set_status(email["id"], "sent"):
        return s.get_email(email["id"])
    if (problem() or {}).get("where") == "smtp":
        clear_problem()
    folder = str(core.setting("mail_sent_folder") or "") or None
    threading.Thread(target=_keep_copy, args=(acct, msg, folder), daemon=True, name="dealora-sent-copy").start()
    return {**email, "status": "sent"}


def _keep_copy(acct: Account, msg: Any, folder: str | None) -> None:
    try:
        client.keep_in_sent(acct, msg, folder)
    except Exception:
        logger.warning("dealora: could not put a copy of %s in the sent folder", msg["Message-ID"], exc_info=True)


def _send_failure(exc: MailError, to: str) -> str:
    if exc.kind == "rejected":
        return (f"邮件服务器拒收了这封信（{exc.detail[:200]}）。这封没有发出去，也不算发过。"
                f"多半是收件地址 {to} 有问题，或者内容被当成了垃圾邮件：核对地址，或者改写后再发。")
    if exc.kind == "auth":
        return "邮箱不接受现在存着的密码，信没发出去。系统已经告诉老板去重新绑定邮箱；先做别的事。"
    return (f"连不上发信服务器（{exc.kind}: {exc.detail[:160]}），信没发出去，也不算发过。"
            "过一会儿再发；一直不行的话系统会告诉老板。")


# ---------------------------------------------------------------- reading

def _sync() -> MailSync:
    return MailSync(core.store(), account, core.setting, inbox, core.now_label)


def poll_due(now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    return now >= _sync_state["next"]


def kick() -> bool:
    """Called by the scheduler every tick: start one read of the mailbox in the background when it
    is due and none is running. Returns whether one started."""
    if not poll_due() or not _sync_lock.acquire(blocking=False):
        return False
    try:
        running = _sync_state["thread"]
        if running is not None and running.is_alive():
            return False
        acct = account()
        found = problem()
        if found and found.get("account") != _fingerprint(acct):
            clear_problem()          # the mailbox was bound again since: what went wrong before is moot
        if acct is None or blocked(acct):
            _sync_state["next"] = time.monotonic() + 60
            return False
        _sync_state["next"] = time.monotonic() + float(core.setting("mail_poll_seconds") or 90)
        thread = threading.Thread(target=_run, daemon=True, name="dealora-mail")
        _sync_state["thread"] = thread
        thread.start()
        return True
    finally:
        _sync_lock.release()


def _run() -> None:
    acct = account()
    try:
        counts = _sync().run_once()
        _sync_state["failures"] = 0
        if (problem() or {}).get("where") == "imap":
            clear_problem()
        if any(counts.values()):
            logger.info("dealora: mail read: %s", counts)
    except MailError as exc:
        _sync_state["failures"] += 1
        pause = RETRY_SECONDS[min(_sync_state["failures"] - 1, len(RETRY_SECONDS) - 1)]
        _sync_state["next"] = time.monotonic() + pause
        if exc.kind == "auth" or _sync_state["failures"] >= 3:
            record_problem(exc, acct)
        else:
            logger.info("dealora: mail read failed (%s), next try in %ss: %s", exc.kind, pause, exc.detail[:200])
    except Exception:
        logger.exception("dealora: mail read failed")

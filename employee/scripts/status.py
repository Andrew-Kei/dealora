#!/usr/bin/env python3
"""How the employee is doing, for `dealora status`: today's work, spend, pipeline, heartbeat.

    status.py <profile home> [--profile NAME] [--json] [--problems]
    status.py <profile home> --pause | --resume        the boss's pause, as /pause and /resume on Telegram

Reads the business database, and with --profile her settings (the currency and the daily cap)
through the runtime's command in HERMES; works whether or not the gateway is running.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "plugin"))
sys.path.insert(0, str(REPO / "employee"))

from bindkit import Config  # noqa: E402
from dealora import pause, scheduler, spend  # noqa: E402
from dealora.clock import TZ  # noqa: E402
from dealora.core import DEFAULTS  # noqa: E402
from dealora.store import Store  # noqa: E402

STAGES = ("new", "researched", "needs_contact", "emailed", "replied", "demo_booked", "parked", "closed")


def settings_of(profile: str | None) -> dict[str, Any]:
    """Her plugin settings, read with the runtime's own command; {} (the defaults) without it."""
    hermes = os.environ.get("HERMES") or ""
    if not (hermes and profile):
        return {}
    try:
        return Config(hermes, profile).settings()
    except Exception:
        return {}


def gather(home: Path, settings: dict[str, Any] | None = None) -> dict | None:
    db = home / "plugin-data" / "dealora" / "dealora.db"
    if not db.is_file():
        return None
    store = Store(db)
    zone = store.use_recorded_zone()
    now = datetime.now(TZ)
    day = now.date().isoformat()
    start = datetime.combine(now.date(), time(0, 0), tzinfo=TZ).isoformat(timespec="seconds")
    settings = settings or {}

    def setting(key: str) -> Any:          # as the plugin reads them: the workbench's language first
        stored = store.setting_get(key) if key == "language" else None
        value = stored or settings.get(key)
        return DEFAULTS.get(key) if value is None else value

    row = store.spend_day(day) or {}
    today = spend.state(day, row, setting)
    age = scheduler.heartbeat_age(store)
    return {
        "time": now.isoformat(timespec="minutes"), "zone": zone,
        "today": store.day_counts(start),
        "pipeline": {stage: count for stage, count in store.stage_counts().items() if count},
        "spend": {key: today[key] for key in ("text", "currency", "spent", "cap", "tokens", "cap_tokens")},
        "capped": bool(row.get("capped_at")) or today["capped"],
        "unread_replies": len(store.inbox(unread_only=True)),
        "open_decisions": len(store.decision_list()),
        "heartbeat_seconds_ago": None if age is None else round(age),
        "mail_checked_at": store.meta_get("mail_checked_at") or None,
        "paused_at": pause.since(store),
        "problems": problems(store),
    }


def problems(store: Store) -> list[str]:
    """What stops her: the scheduler's start-up check of the runtime it relies on (it feeds nothing
    while one fails), a crashed turn it could not clear, and a mailbox that stopped working."""
    found = [f"the scheduler feeds her nothing: {p}" for p in (store.meta_get("scheduler_problems") or "").split("; ") if p]
    blocked = store.meta_get("lost_turns_note")
    return found + ([blocked] if blocked else []) + mail_problems(store)


def mail_problems(store: Store) -> list[str]:
    try:
        problem = json.loads(store.meta_get("mail_problem") or "null")
    except ValueError:
        problem = None
    if not problem:
        return []
    since = str(problem.get("since") or "")[:16].replace("T", " ")
    if problem.get("kind") == "auth":
        return [f"the mailbox refused its password (since {since}): she sends and reads nothing; run dealora mail"]
    return [f"the mailbox cannot be reached (since {since}): {problem.get('detail', '')[:120]}"]


def toggle(home: Path, on: bool) -> int:
    """The boss's pause from the terminal. The scheduler reads it from the database every tick."""
    db = home / "plugin-data" / "dealora" / "dealora.db"
    if not db.is_file():
        print("  nothing to pause: she has not run yet")
        return 1
    store = Store(db)
    store.use_recorded_zone()
    if on:
        done = pause.pause(store, datetime.now(TZ).isoformat(timespec="seconds"))
        print("  paused: she finishes what she is doing, then answers you only (dealora resume to carry on)"
              if done else "  she is already paused (dealora resume to carry on)")
    else:
        done = pause.resume(store)
        print("  she carries on" if done else "  she was not paused")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("home", type=Path)
    parser.add_argument("--profile", help="her profile, to read the currency and the cap from her settings")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--problems", action="store_true", help="print only what is broken, one per line")
    parser.add_argument("--pause", action="store_true", help="pause her: she answers the boss, sends nothing")
    parser.add_argument("--resume", action="store_true", help="let her carry on after a pause")
    args = parser.parse_args(argv)
    home = args.home.expanduser()
    if args.pause or args.resume:
        return toggle(home, args.pause)
    data = gather(home, {} if args.problems else settings_of(args.profile))
    if args.problems:
        print("\n".join((data or {}).get("problems") or []))
        return 0
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
        return 0
    if data is None:
        print("  no work recorded yet: the database appears the first time she runs")
        return 0
    t, money = data["today"], data["spend"]
    spent = f"  spent today: {money['text']} (estimated)"
    if money["cap_tokens"]:
        spent += f", {money['tokens'] / 1e6:.1f} of {money['cap_tokens'] / 1e6:g} million tokens"
    beat = data["heartbeat_seconds_ago"]
    print(f"  {data['time'][11:16]} on her clock ({data['zone']})")
    print(f"  today: {t['companies_found']} companies found, {t['researched']} researched, "
          f"{t['emails_first']} first emails, {t['emails_follow_up']} follow-ups, {t['replies']} replies, "
          f"{t['demos']} meetings booked")
    print(spent + ("; cap reached: replies, the boss and the daily review only" if data["capped"] else ""))
    pipeline = ", ".join(f"{stage} {data['pipeline'][stage]}" for stage in STAGES if stage in data["pipeline"])
    print(f"  pipeline: {pipeline or 'empty'}")
    print(f"  waiting: {data['unread_replies']} unread replies, {data['open_decisions']} decisions for you")
    print("  scheduler: " + ("never ran" if beat is None else f"last tick {beat}s ago" if beat < 600
                             else f"silent for {beat // 60} min (is the gateway running?)"))
    checked = data["mail_checked_at"]
    print("  mailbox: " + (f"last read {checked[11:16]}" if checked else "not read yet"))
    if data["paused_at"]:
        print(f"  paused since {pause.label(data['paused_at'])}: she answers you but sends nothing and starts no new "
              "work (dealora resume, or /resume on Telegram)")
    for problem in data["problems"]:
        print(f"  problem: {problem}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

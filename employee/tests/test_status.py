"""dealora status and dealora doctor read the business database: what they call a problem."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "employee" / "scripts"))

import status  # noqa: E402
from dealora.store import Store  # noqa: E402  (status.py put <repo>/plugin on the path)


def _profile(tmp_path: Path) -> Store:
    db = tmp_path / "plugin-data" / "dealora" / "dealora.db"
    db.parent.mkdir(parents=True)
    return Store(db)


def test_a_failed_runtime_check_and_a_blocked_session_are_problems(tmp_path, capsys):
    store = _profile(tmp_path)
    status.main([str(tmp_path), "--problems"])
    assert capsys.readouterr().out.strip() == ""

    store.meta_set("scheduler_problems", "the session database's messages table has no reasoning; "
                                         "the runtime's time zone module did not load: boom")
    store.meta_set("lost_turns_note", "a turn cut by a gateway crash blocks her main session, and acknowledging it failed")
    status.main([str(tmp_path), "--problems", "--lang", "en"])
    assert capsys.readouterr().out.splitlines() == [
        "the scheduler feeds her nothing: the session database's messages table has no reasoning",
        "the scheduler feeds her nothing: the runtime's time zone module did not load: boom",
        "a turn cut by a gateway crash blocks her main session, and acknowledging it failed",
    ]

    status.main([str(tmp_path), "--lang", "en"])
    assert "  Problem: the scheduler feeds her nothing: the session database's messages table has no reasoning" \
        in capsys.readouterr().out.splitlines()


def test_spend_is_shown_in_the_bosss_currency_against_her_cap(tmp_path, capsys, monkeypatch):
    store = _profile(tmp_path)
    day = datetime.now(status.TZ).date().isoformat()
    store.spend_update(day, 1.0, tokens=1000)
    store.spend_update(day, 1.25, tokens=4_201_000)
    monkeypatch.setattr(status, "settings_of", lambda profile: {"language": "en", "daily_cap": "2"})
    status.main([str(tmp_path), "--profile", "dora", "--lang", "en"])
    assert "  Spent today: US$0.25 / US$2 (estimated)" in capsys.readouterr().out.splitlines()
    store.setting_set("language", "zh")                 # changed from the workbench: that wins
    monkeypatch.setattr(status, "settings_of", lambda profile: {"daily_cap": "0", "daily_cap_tokens": "4000000"})
    status.main([str(tmp_path), "--profile", "dora", "--lang", "en"])
    assert ("  Spent today: ¥1.80 (estimated), 4.2 of 4 million tokens; cap reached: replies, the boss and the daily "
            "review only") in capsys.readouterr().out.splitlines()


def test_a_cleared_block_is_no_longer_a_problem(tmp_path, capsys):
    store = _profile(tmp_path)
    store.meta_set("lost_turns_note", "")                 # what the scheduler writes once it got through
    status.main([str(tmp_path), "--problems"])
    assert capsys.readouterr().out.strip() == ""


def test_she_reports_in_the_language_the_boss_chose(tmp_path, capsys, monkeypatch):
    store = _profile(tmp_path)
    store.setting_set("language", "zh-hant")              # chosen in the workbench
    monkeypatch.setattr(status, "settings_of", lambda profile: {})
    status.main([str(tmp_path), "--profile", "dora"])
    out = capsys.readouterr().out.splitlines()
    assert any(line.startswith("  今天：找到 0 家公司") for line in out)
    assert any(line.startswith("  今天花了：") for line in out)
    assert "  等你：0 封未讀回信，0 件事要你決定" in out
    assert "  客戶：還沒有" in out

    assert status.main([str(tmp_path), "--pause"]) == 0
    assert capsys.readouterr().out.startswith("  已暫停：")
    status.main([str(tmp_path), "--resume", "--lang", "en"])
    assert capsys.readouterr().out == "  She carries on.\n"

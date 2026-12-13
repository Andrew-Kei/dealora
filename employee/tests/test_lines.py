"""The lines dealora, its setup and its installer print: three languages, the boss's choice, and
every key the shell scripts use exists with the values its text needs."""

from __future__ import annotations

import json
import re
import string
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "plugin"))

import lines  # noqa: E402
from dealora.store import Store  # noqa: E402


def names(text: str) -> set[str]:
    return {field for _, field, _, _ in string.Formatter().parse(text) if field}


@pytest.mark.parametrize("key", sorted(lines.TEXT))
def test_every_line_is_in_all_three_languages_with_the_same_blanks(key):
    entry = lines.TEXT[key]
    assert set(entry) == set(lines.LANGUAGES)
    assert all(entry[lang].strip() for lang in lines.LANGUAGES)
    assert names(entry["zh-hant"]) == names(entry["zh"]) == names(entry["en"])


def test_the_language_is_the_bosss_choice_then_the_wizards_then_the_terminals(tmp_path, monkeypatch):
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    assert lines.chosen_language(tmp_path) is None
    assert lines.boss_language(tmp_path) == "en"
    monkeypatch.setenv("LC_ALL", "zh_HK.UTF-8")
    assert lines.boss_language(tmp_path) == "zh-hant"

    (tmp_path / "employee").mkdir()
    (tmp_path / "employee" / "company.json").write_text(json.dumps({"boss_language": "zh"}), encoding="utf-8")
    assert lines.boss_language(tmp_path) == "zh"

    store = Store(tmp_path / "plugin-data" / "dealora" / "dealora.db")
    assert lines.boss_language(tmp_path) == "zh"             # her records, but nothing chosen there
    store.setting_set("language", "en")                       # changed in the workbench: that wins
    assert lines.boss_language(tmp_path) == "en"


def test_a_line_from_the_command_line(tmp_path, capsys):
    assert lines.main([str(tmp_path), "ready", "company=Kopi Lane", "--lang", "zh-hant"]) == 0
    assert capsys.readouterr().out == "好了：她為 Kopi Lane 工作。\n"
    lines.main([str(tmp_path), "ready", "company=港島咖啡", "--lang", "zh-hant"])
    assert capsys.readouterr().out == "好了：她為港島咖啡工作。\n"      # no spaces between Chinese
    lines.main([str(tmp_path), "link_once", "--lang", "en"])
    assert "dealora open" in capsys.readouterr().out


def test_her_language_alone_from_the_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    assert lines.main([str(tmp_path), "language"]) == 0
    assert capsys.readouterr().out == "en\n"          # nothing chosen yet: the terminal's, not a default
    (tmp_path / "employee").mkdir()
    (tmp_path / "employee" / "company.json").write_text('{"boss_language": "zh-hant"}', encoding="utf-8")
    lines.main([str(tmp_path), "language"])
    assert capsys.readouterr().out == "zh-hant\n"


def test_the_binders_are_told_her_language_as_the_lines_find_it():
    # Her answers file alone would say "zh" before anything was chosen, and miss a language chosen
    # in the workbench.
    for script in ("bin/dealora", "employee/setup.sh"):
        text = (REPO / script).read_text(encoding="utf-8")
        assert "boss_language 2>/dev/null" not in text, script
        assert 'lines.py" "$' in text and '" language 2>/dev/null' in text, script


def test_customer_stages_have_the_workbenchs_names():
    sys.path.insert(0, str(HERE / "scripts"))
    import status

    assert set(status.STAGES) == set(lines.STAGES)
    assert lines.stage("demo_booked", "zh-hant") == "已約會議"
    assert lines.stage("someday", "zh") == "someday"


# `tell HOW KEY NAME=VALUE...` in bin/dealora and employee/setup.sh, `line KEY` in install.sh.
TELL = re.compile(r"\btell (?:say|warn|die|echo|ok|info|bad) ([a-z_]+)((?: [a-z]+=\S+)*)")
LINE = re.compile(r"\bline ([a-z_]+)\b")


@pytest.mark.parametrize("script", ["bin/dealora", "employee/setup.sh", "install.sh"])
def test_the_scripts_use_lines_that_exist_with_the_values_they_need(script):
    text = (REPO / script).read_text(encoding="utf-8")
    calls = [(m.group(1), set(re.findall(r" ([a-z]+)=", m.group(2)))) for m in TELL.finditer(text)]
    if script == "install.sh":
        calls = [(key, set()) for key in LINE.findall(text) if key != "KEY"]
    assert calls, f"{script} prints no line through the table"
    for key, given in calls:
        assert key in lines.TEXT, f"{script}: no line {key}"
        assert given == names(lines.TEXT[key]["en"]), f"{script}: {key} needs {names(lines.TEXT[key]['en'])}"

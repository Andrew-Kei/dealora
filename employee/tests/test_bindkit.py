"""The wizards' terminal with arrow keys and colour: long lines kept whole, menus that ask the terminal nothing."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
sys.path.insert(0, str(HERE))

import bindkit  # noqa: E402

pytest.importorskip("rich")                         # the runtime's own; CI installs it for one Python


def narrow_terminal(width: int = 40) -> bindkit.RichTerminal:
    from rich.console import Console
    ui = bindkit.RichTerminal()
    ui.console = Console(file=io.StringIO(), width=width, color_system=None, highlight=False)
    return ui


@pytest.mark.parametrize("say", ["ok", "bad", "warn"])
def test_a_long_chinese_line_wraps_whole_in_a_narrow_terminal(say):
    ui = narrow_terminal()
    text = "邮箱绑好了：box@example.com。她从这个邮箱发信，每一两分钟读一次回信；不会把你的信标成已读。"
    getattr(ui, say)(text)
    printed = ui.console.file.getvalue()
    assert "…" not in printed
    assert len(printed.strip().splitlines()) > 1
    assert text in "".join(printed.split())


def test_the_menus_do_not_ask_the_terminal_where_the_cursor_is(monkeypatch):
    monkeypatch.setenv("PROMPT_TOOLKIT_NO_CPR", "0")
    monkeypatch.delenv("PROMPT_TOOLKIT_NO_CPR")     # unset now; put back as it was after the test
    bindkit.RichTerminal()
    assert os.environ["PROMPT_TOOLKIT_NO_CPR"] == "1"

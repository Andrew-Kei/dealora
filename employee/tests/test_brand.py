"""How Dealora looks on a terminal (employee/brand.sh): install.sh carries the same copy, and away from
a terminal it prints plain lines, asks nothing and still stops at a failure."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name == "nt", reason="runs brand.sh in bash (test_windows.py checks brand.py)")

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parent
BRAND = HERE / "brand.sh"


def block(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return text[text.index("# >>> brand"):text.index("# <<< brand")]


def bash(script: str) -> subprocess.CompletedProcess:
    """The script after brand.sh, in bash with no terminal (its output is a pipe)."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp")}
    return subprocess.run(["bash", "-c", f"set -euo pipefail\n. {BRAND}\ndl_init\n{script}"], capture_output=True,
                          text=True, env=env, stdin=subprocess.DEVNULL, timeout=60)


def test_install_sh_carries_the_same_brand():
    assert block(REPO / "install.sh") == block(BRAND)


def test_the_logo_spells_dealora_in_seven_letters_of_six_rows():
    text = BRAND.read_text(encoding="utf-8")
    rows = re.search(r"DL_ROWS=\(\n(.*?)\n\)", text, re.S).group(1).split("\n")
    assert len(rows) == 6 and all(len(row.strip().strip("'")) == 57 for row in rows)
    body = re.search(r"DL_BODY=\(\n(.*?)\n\)", text, re.S).group(1)
    assert [len(cell) for cell in re.findall(r"'([.bhl]+)'", body)] == [16] * 14


def test_each_introduction_fits_under_the_logo():
    import unicodedata
    for lang in ("zh-hant", "zh", "en"):
        line = bash(f"dl_tagline {lang}; printf '%s' \"${{DL_TAG[@]}}\"").stdout
        assert sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in line) <= 57, lang


def test_away_from_a_terminal_the_logo_is_one_plain_line():
    done = bash("dl_logo zh animate; dl_logo en")
    assert done.returncode == 0
    assert done.stdout == ("Dealora · 你的 AI 销售员工：找客户、写开发信、跟进回复，全天不停。\n"
                           "Dealora · Your AI sales employee: finds buyers, writes, follows up.\n")
    assert "\033" not in done.stdout


def test_away_from_a_terminal_a_menu_takes_its_default_unasked():
    done = bash('dl_menu "Language" 2 a b c; echo "picked $DL_PICK"')
    assert done.stdout.strip() == "picked 2"


def test_a_task_shows_its_label_and_output_and_returns_its_status():
    done = bash('dl_task "Getting it" "" /dev/null sh -c "echo from the task; exit 3" || echo "status $?"')
    assert done.stdout == "→ Getting it\nfrom the task\nstatus 3\n"


def test_work_behind_a_spinner_still_stops_at_its_first_failure():
    done = bash('dl_spin "Writing her settings" ""\necho first\nfalse\necho "never reached"\ndl_done 0')
    assert done.returncode == 1
    assert done.stdout == "→ Writing her settings\nfirst\n"


@pytest.mark.parametrize("script", ["employee/brand.sh", "install.sh", "bin/dealora", "employee/setup.sh"])
def test_no_variable_runs_into_non_ascii_text(script):
    # macOS's bash 3.2 in a UTF-8 locale reads the first byte of "▀" in "$DL_E▀" as part of the name.
    text = (REPO / script).read_text(encoding="utf-8")
    assert not re.findall(r"\$[A-Za-z_]\w*[^\x00-\x7f]", text)


def test_the_scripts_load_it_from_the_repository():
    for script in ("bin/dealora", "employee/setup.sh"):
        assert '. "$REPO/employee/brand.sh"' in (REPO / script).read_text(encoding="utf-8"), script

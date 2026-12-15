"""install.sh on a Mac without Apple's command line tools: it asks macOS for them and waits, rather than
failing on the stand-in git that comes before them."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(os.name == "nt", reason="runs install.sh's own function in bash")


def need_git_function() -> str:
    text = (REPO / "install.sh").read_text(encoding="utf-8")
    return re.search(r"^need_git\(\) \{\n.*?^\}\n", text, re.M | re.S).group(0)


def run(tmp_path: Path, git_works: bool, tools_there: bool, installs: bool) -> subprocess.CompletedProcess:
    """need_git with stand-ins: uname says Darwin, git works or not, xcode-select finds the tools or
    installs them when asked."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    marker = tmp_path / "tools-installed"
    if tools_there:
        marker.write_text("", encoding="utf-8")
    stubs = {
        "uname": "echo Darwin",
        "git": f'[ "{int(git_works)}" = 1 ] || [ -e "{marker}" -a "{int(tools_there)}" = 0 ] || '
               '{ echo "xcrun: error: invalid active developer path" >&2; exit 1; }; echo "git version 2.50"',
        "xcode-select": f'echo "xcode-select $*" >> "{tmp_path}/calls"\n'
                        f'case "$1" in -p) [ -e "{marker}" ] || exit 2; echo /Library/Developer/CommandLineTools ;;\n'
                        f'  --install) [ "{int(installs)}" = 1 ] && touch "{marker}" ;; esac',
        "sleep": "exit 0",
    }
    for name, body in stubs.items():
        (bin_dir / name).write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    script = ("t() { printf '%s' \"$1\"; [ $# -lt 2 ] || printf ' %s' \"${@:2}\"; }\n"
              "die() { echo \"DIE $*\"; exit 1; }\n"
              "dl_note() { echo \"NOTE $*\"; }\n"
              "dl_spin() { echo \"SPIN $1\"; }\n"
              "dl_done() { echo \"DONE $1\"; }\n"
              + need_git_function() + "need_git\necho CARRY-ON\n")
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)}
    return subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True, env=env, timeout=60)


def calls(tmp_path: Path) -> str:
    path = tmp_path / "calls"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def test_with_git_working_nothing_is_asked(tmp_path):
    done = run(tmp_path, git_works=True, tools_there=True, installs=False)
    assert done.stdout.strip() == "CARRY-ON"
    assert "--install" not in calls(tmp_path)


def test_without_the_tools_macos_is_asked_for_them_and_it_waits(tmp_path):
    done = run(tmp_path, git_works=False, tools_there=False, installs=True)
    assert "NOTE clt_hint" in done.stdout and "SPIN clt" in done.stdout and "DONE 0" in done.stdout
    assert done.stdout.strip().endswith("CARRY-ON")
    assert "xcode-select --install" in calls(tmp_path)


def test_tools_in_place_but_git_refusing_says_why(tmp_path):
    done = run(tmp_path, git_works=False, tools_there=True, installs=False)
    assert "DIE clt_broken xcrun: error: invalid active developer path" in done.stdout
    assert "CARRY-ON" not in done.stdout

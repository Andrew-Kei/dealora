"""install.sh on a Mac without Apple's command line tools: it asks macOS for them and waits, rather than
failing on the stand-in git that comes before them. And downloads GitHub turns away (429) or drops, in
install.sh and in workbench/scripts/get.sh: tried again a few times, waiting longer each time."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tarfile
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


# ---------------------------------------------------------------- downloads GitHub turns away

def stand_ins(tmp_path: Path, refusals: int) -> Path:
    """A curl that GitHub refuses REFUSALS times (429) before it writes tmp_path/payload where -o says, and
    a sleep that only notes how long it was asked to wait."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stubs = {
        "curl": f'n=$(($(cat "{tmp_path}/tries" 2>/dev/null || echo 0) + 1)); echo "$n" > "{tmp_path}/tries"\n'
                f'if [ "$n" -le {refusals} ]; then echo "curl: (22) The requested URL returned error: 429" >&2; exit 22; fi\n'
                f'while [ $# -gt 0 ]; do if [ "$1" = -o ]; then cp "{tmp_path}/payload" "$2"; exit 0; fi; shift; done\n'
                "exit 2",
        "sleep": f'echo "$1" >> "{tmp_path}/slept"',
    }
    for name, body in stubs.items():
        (bin_dir / name).write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    return bin_dir


def noted(tmp_path: Path, name: str) -> list:
    path = tmp_path / name
    return path.read_text(encoding="utf-8").split() if path.exists() else []


def fetch(tmp_path: Path, refusals: int) -> subprocess.CompletedProcess:
    bin_dir = stand_ins(tmp_path, refusals)
    (tmp_path / "payload").write_text("the runtime's installer", encoding="utf-8")
    text = (REPO / "install.sh").read_text(encoding="utf-8")
    script = ("t() { printf '%s' \"$1\"; [ $# -lt 2 ] || printf ' %s' \"${@:2}\"; }\n"
              "dl_note() { echo \"NOTE $*\"; }\n"
              + re.search(r"^fetch\(\) \{\n.*?^\}\n", text, re.M | re.S).group(0)
              + f'fetch https://raw.githubusercontent.com/x/install.sh "{tmp_path}/got" && echo GOT || echo "GAVE UP $?"\n')
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)}
    return subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True, env=env, timeout=60)


def test_a_refused_download_is_tried_again_after_saying_so(tmp_path):
    done = fetch(tmp_path, refusals=2)
    assert done.stdout.split("\n")[:3] == ["NOTE retrying 5", "NOTE retrying 10", "GOT"]
    assert noted(tmp_path, "slept") == ["5", "10"] and noted(tmp_path, "tries") == ["3"]
    assert (tmp_path / "got").read_text(encoding="utf-8") == "the runtime's installer"
    assert done.stderr.count("error: 429") == 2                 # curl's own words stay on the screen


def test_after_five_refusals_it_gives_up(tmp_path):
    done = fetch(tmp_path, refusals=99)
    assert done.stdout.strip().endswith("GAVE UP 1")
    assert noted(tmp_path, "slept") == ["5", "10", "20", "40"] and noted(tmp_path, "tries") == ["5"]


def get_sh(tmp_path: Path, refusals: int) -> subprocess.CompletedProcess:
    """workbench/scripts/get.sh, copied into a checkout of its own, fetching a bundle from a URL."""
    bin_dir = stand_ins(tmp_path, refusals)
    page = tmp_path / "index.html"
    page.write_text("<title>Dealora</title>", encoding="utf-8")
    with tarfile.open(tmp_path / "payload", "w:gz") as tar:
        tar.add(page, arcname="./index.html")
    scripts = tmp_path / "checkout" / "workbench" / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy(REPO / "workbench" / "scripts" / "get.sh", scripts / "get.sh")
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), "DEALORA_VERSION": "main",
           "DEALORA_WORKBENCH_TARBALL": "https://github.com/x/releases/download/v9/wb.tar.gz"}
    return subprocess.run(["/bin/bash", str(scripts / "get.sh")], capture_output=True, text=True, env=env,
                          timeout=60)


def test_the_workbench_bundle_is_tried_again_too(tmp_path):
    done = get_sh(tmp_path, refusals=2)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "trying again in 5 seconds" in done.stdout and "trying again in 10 seconds" in done.stdout
    dist = tmp_path / "checkout" / "workbench" / "dist"
    assert sorted(p.name for p in dist.iterdir()) == ["index.html"]        # the download itself is gone
    assert noted(tmp_path, "slept") == ["5", "10"]


def test_a_bundle_that_never_comes_falls_back_to_building_it(tmp_path):
    done = get_sh(tmp_path, refusals=99)
    assert "building it from source instead" in done.stdout
    assert noted(tmp_path, "slept") == ["5", "10", "20", "40"] and noted(tmp_path, "tries") == ["5"]
    assert not (tmp_path / "checkout" / "workbench" / "dist").exists()

#!/usr/bin/env python3
"""Run the Hermes gateway and start it again whenever it exits: run_gateway.sh, for Windows.

    python run_gateway.py --root HERMES_HOME             the loop, in the foreground

`dealora start` runs it in the background without a window (on the runtime's pythonw.exe), and
`dealora service install` has Windows run it when you log in. While it runs, the computer does not go
to sleep by itself. `dealora stop` stops it for good: it leaves a stop file (HERMES_HOME/
dealora-gateway.stop), stops the gateway with the runtime's own command, and this loop ends.

Every start and exit is written to HERMES_HOME/logs/dealora-gateway-runs.log with the time; the
gateway's own output goes to HERMES_HOME/logs/dealora-gateway.out. Standard library only.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import winsys  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
PAUSE = 5                           # seconds between an exit and the next start
STOP_GRACE = 60                     # seconds the gateway gets to finish once she is stopped


class Layout:
    """Where one installation keeps the runner's files, and its runtime's command."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.pidfile = self.root / "dealora-gateway.pid"
        self.stopfile = self.root / "dealora-gateway.stop"
        self.logs = self.root / "logs"
        self.runs_log = self.logs / "dealora-gateway-runs.log"
        self.out = self.logs / "dealora-gateway.out"

    def hermes(self) -> Optional[str]:
        """The runtime's command for this installation: its own launcher (hermes.exe on Windows), else
        the one its installer published, else `hermes` on PATH."""
        names = ("hermes.exe", "hermes.cmd", "hermes") if winsys.WINDOWS else ("hermes",)
        for folder in (self.root / "hermes-agent" / ".hermes" / "bin", self.root / "bin"):
            for name in names:
                if (folder / name).is_file():
                    return str(folder / name)
        import shutil
        return shutil.which("hermes")

    def runner_pid(self) -> int:
        """The live runner's process id, or 0."""
        try:
            pid = int(self.pidfile.read_text(encoding="utf-8").strip() or 0)
        except (OSError, ValueError):
            return 0
        return pid if winsys.alive(pid, "python") else 0

    def gateway_pid(self) -> int:
        """The live gateway's process id, from the runtime's own record in this home, or 0."""
        import json
        try:
            pid = int(json.loads((self.root / "gateway.pid").read_text(encoding="utf-8")).get("pid") or 0)
        except (OSError, ValueError, AttributeError, TypeError):
            return 0
        return pid if winsys.alive(pid, "python", "hermes") else 0


def webapp_dist() -> Optional[str]:
    """The workbench bundle next to this script's repository."""
    dist = REPO / "workbench" / "dist"
    return str(dist) if (dist / "index.html").is_file() else None


def gateway_env(layout: Layout, base: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """The environment the gateway runs in: this one, with the installation's home and command, the
    workbench bundle, UTF-8 for every Python, and (on Windows) the computer's proxy."""
    env = dict(os.environ if base is None else base)
    env["HERMES_HOME"] = str(layout.root)
    hermes = layout.hermes()
    if hermes:
        env["HERMES"] = hermes
        env["PATH"] = os.pathsep.join([str(Path(hermes).parent), env.get("PATH", "")])
    if not env.get("HERMES_WEBAPP_DIST") and webapp_dist():
        env["HERMES_WEBAPP_DIST"] = webapp_dist() or ""
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    for name in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
        env.pop(name, None)
    if winsys.WINDOWS:
        env = winsys.with_proxy(env)
    return env


def stamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def note(layout: Layout, text: str) -> None:
    layout.logs.mkdir(parents=True, exist_ok=True)
    with open(layout.runs_log, "a", encoding="utf-8") as log:
        log.write(f"{stamp()} {text}\n")


def run(layout: Layout) -> int:
    """The loop. Returns at once when another runner already serves this home."""
    other = layout.runner_pid()
    if other and other != os.getpid():
        note(layout, f"another runner ({other}) is already running")
        return 0
    hermes = layout.hermes()
    if not hermes:
        note(layout, f"no runtime command in {layout.root}")
        return 1
    layout.root.mkdir(parents=True, exist_ok=True)
    layout.pidfile.write_text(str(os.getpid()), encoding="utf-8")
    layout.stopfile.unlink(missing_ok=True)
    winsys.keep_awake()
    cwd = tempfile.gettempdir()          # never a project folder: her tools would run there
    try:
        while not layout.stopfile.exists():
            note(layout, "gateway starting")
            with open(layout.out, "a", encoding="utf-8", errors="replace") as out:
                child = subprocess.Popen([hermes, "gateway", "run", "-v"], cwd=cwd, env=gateway_env(layout),
                                         stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                         creationflags=winsys.hidden())
                code = wait(layout, child)
            if layout.stopfile.exists():
                break
            note(layout, f"gateway exited with {code}; starting again in {PAUSE}s")
            for _ in range(PAUSE):
                if layout.stopfile.exists():
                    break
                time.sleep(1)
        note(layout, "stopped by hand")
    finally:
        try:
            if layout.pidfile.read_text(encoding="utf-8").strip() == str(os.getpid()):
                layout.pidfile.unlink()
        except OSError:
            pass
    return 0


def wait(layout: Layout, child: subprocess.Popen) -> int:
    """Until the gateway exits. Once she is stopped it gets STOP_GRACE seconds to finish (`dealora
    stop` asks it to), then it is ended."""
    while True:
        try:
            return child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        if layout.stopfile.exists():
            try:
                return child.wait(timeout=STOP_GRACE)
            except subprocess.TimeoutExpired:
                winsys.kill_tree(child.pid)
                return child.wait()


def start(layout: Layout, python: Optional[str] = None) -> int:
    """Start the loop in the background, without a window. Returns its process id."""
    exe = Path(python or sys.executable)
    quiet = exe.with_name("pythonw.exe")             # Windows: a Python with no console at all
    if winsys.WINDOWS and quiet.is_file():
        exe = quiet
    layout.logs.mkdir(parents=True, exist_ok=True)
    layout.stopfile.unlink(missing_ok=True)
    env = dict(os.environ)
    for name in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(name, None)
    return winsys.spawn_detached([str(exe), str(Path(__file__).resolve()), "--root", str(layout.root)],
                                 cwd=tempfile.gettempdir(), env=env)


def stop(layout: Layout, timeout: float = 90) -> bool:
    """Stop the loop and the gateway. False when neither was running."""
    runner, gateway = layout.runner_pid(), layout.gateway_pid()
    if not runner and not gateway:
        layout.pidfile.unlink(missing_ok=True)
        return False
    layout.stopfile.write_text("stop\n", encoding="utf-8")
    hermes = layout.hermes()
    if gateway and hermes:
        try:
            subprocess.run([hermes, "gateway", "stop", "-y"], cwd=tempfile.gettempdir(), env=gateway_env(layout),
                           capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           creationflags=winsys.hidden())
        except (OSError, subprocess.SubprocessError):
            pass
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and (layout.runner_pid() or layout.gateway_pid()):
        time.sleep(1)
    for leftover in (layout.gateway_pid(), layout.runner_pid()):
        if leftover:
            winsys.kill_tree(leftover)
    layout.pidfile.unlink(missing_ok=True)
    return True


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes"),
                        help="the Hermes installation (HERMES_HOME)")
    args = parser.parse_args(argv)
    return run(Layout(args.root.expanduser()))


if __name__ == "__main__":
    sys.exit(main())

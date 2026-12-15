#!/usr/bin/env python3
"""Let her start by herself with the computer: a launchd agent (macOS) or a systemd user service
(Linux) that runs employee/scripts/run_gateway.sh, the runner `dealora start` uses; on Windows, an
entry in the user's startup programs that runs employee/scripts/run_gateway.py the same way.

    service.py install --root ROOT --profile NAME [--no-start]
    service.py remove|start|stop|installed|active|describe --root ROOT --profile NAME

installed and active answer by exit status (0: yes). The service keeps this shell's PATH, proxy
settings and language as they are now (after changing them, install it again), with HERMES (the
runtime's command, which must be set) and HERMES_HOME; its output goes to the log dealora start
writes, ROOT/logs/dealora-gateway.out.

On macOS she starts when you log in; `stop` unloads her until the next login or `start`. On Linux
she starts with your user session, and at boot when lingering is allowed (`loginctl
enable-linger`, which install tries). On Windows she starts when you log in (a value under the
user's Run key, which needs no administrator rights and which Task Manager lists under Startup
apps); `stop` stops her until the next login or `start`. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import lines

REPO = Path(__file__).resolve().parent.parent
RUNNER = REPO / "employee" / "scripts" / "run_gateway.sh"
WINDOWS_RUNNER = REPO / "employee" / "scripts" / "run_gateway.py"
KEPT = ("PATH", "LANG", "LC_ALL", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
        "http_proxy", "https_proxy", "all_proxy", "no_proxy")

Run = Callable[..., subprocess.CompletedProcess]


class ServiceError(Exception):
    pass


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(list(args), capture_output=True, text=True, timeout=60)


def name_for(root: Path, profile: str) -> str:
    """One per installation and profile: two installations may both have a "dora"."""
    digest = hashlib.sha256(str(Path(root).expanduser().resolve()).encode()).hexdigest()[:6]
    return f"{re.sub(r'[^A-Za-z0-9_-]+', '-', profile)}-{digest}"


def environment(root: Path, hermes: str, env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    env = os.environ if env is None else env
    found = {key: env[key] for key in KEPT if env.get(key)}
    found.update({"HERMES_HOME": str(root), "HERMES": hermes})
    return found


class Launchd:
    """A LaunchAgent: ~/Library/LaunchAgents/ai.dealora.<name>.plist, in the user's GUI domain."""

    kind = "launchd"

    def __init__(self, name: str, home: Path = Path.home(), run: Run = _run, uid: Optional[int] = None):
        self.label = f"ai.dealora.{name}"
        self.file = home / "Library" / "LaunchAgents" / f"{self.label}.plist"
        self.domain = f"gui/{os.getuid() if uid is None else uid}"
        self.run = run

    @staticmethod
    def available(run: Run = _run) -> bool:
        return sys.platform == "darwin" and shutil.which("launchctl") is not None

    def write(self, env: Dict[str, str], log: Path) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.file.open("wb") as out:
            plistlib.dump({
                "Label": self.label,
                "ProgramArguments": ["/bin/bash", str(RUNNER)],
                "EnvironmentVariables": env,
                "WorkingDirectory": "/tmp",
                "RunAtLoad": True,
                "KeepAlive": True,               # the runner restarts the gateway; this restarts the runner
                "StandardOutPath": str(log),
                "StandardErrorPath": str(log),
            }, out)

    def loaded(self) -> bool:
        return self.run("launchctl", "print", f"{self.domain}/{self.label}").returncode == 0

    def active(self) -> bool:
        done = self.run("launchctl", "print", f"{self.domain}/{self.label}")
        return done.returncode == 0 and re.search(r"^\s*state = running", done.stdout, re.M) is not None

    def enable(self, start: bool) -> None:
        if start:
            self.start()

    def start(self) -> None:
        if self.loaded():
            done = self.run("launchctl", "kickstart", f"{self.domain}/{self.label}")
        else:
            done = self.run("launchctl", "bootstrap", self.domain, str(self.file))
        if done.returncode != 0:
            raise ServiceError(f"launchctl could not start {self.label}: {(done.stderr or done.stdout).strip()[:300]}")

    def stop(self) -> None:
        if self.loaded():
            self.run("launchctl", "bootout", f"{self.domain}/{self.label}")

    def disable(self) -> None:
        self.stop()


class Systemd:
    """A user service: ~/.config/systemd/user/dealora-<name>.service."""

    kind = "systemd"

    def __init__(self, name: str, home: Path = Path.home(), run: Run = _run):
        self.unit = f"dealora-{name}.service"
        self.file = home / ".config" / "systemd" / "user" / self.unit
        self.run = run

    @staticmethod
    def available(run: Run = _run) -> bool:
        if not sys.platform.startswith("linux") or shutil.which("systemctl") is None:
            return False
        return run("systemctl", "--user", "show-environment").returncode == 0

    def write(self, env: Dict[str, str], log: Path) -> None:
        def quoted(key: str, value: str) -> str:
            value = value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
            return f'Environment="{key}={value}"'
        lines = [
            "[Unit]",
            f"Description=Dealora sales employee ({env.get('HERMES_HOME', '')})",
            "After=network-online.target",
            "",
            "[Service]",
            "Type=simple",
            "WorkingDirectory=/tmp",
            *(quoted(key, value) for key, value in env.items()),
            f"ExecStart=/bin/bash {RUNNER}",
            "Restart=always",
            "RestartSec=5",
            f"StandardOutput=append:{log}",
            f"StandardError=append:{log}",
            "",
            "[Install]",
            "WantedBy=default.target",
            "",
        ]
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text("\n".join(lines), encoding="utf-8")

    def _systemctl(self, *args: str) -> subprocess.CompletedProcess:
        return self.run("systemctl", "--user", *args)

    def active(self) -> bool:
        return self._systemctl("is-active", "--quiet", self.unit).returncode == 0

    def enable(self, start: bool) -> None:
        self._systemctl("daemon-reload")
        done = self._systemctl("enable", *(["--now"] if start else []), self.unit)
        if done.returncode != 0:
            raise ServiceError(f"systemctl could not enable {self.unit}: {(done.stderr or done.stdout).strip()[:300]}")
        user = os.environ.get("USER") or ""
        if user and shutil.which("loginctl"):
            self.run("loginctl", "enable-linger", user)   # at boot, not only at login; may be refused

    def start(self) -> None:
        done = self._systemctl("start", self.unit)
        if done.returncode != 0:
            raise ServiceError(f"systemctl could not start {self.unit}: {(done.stderr or done.stdout).strip()[:300]}")

    def stop(self) -> None:
        self._systemctl("stop", self.unit)

    def disable(self) -> None:
        self._systemctl("disable", "--now", self.unit)


class RunEntry:
    """A value under HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run, standing where the other
    managers have a file: it exists, it can be removed, and it says where it is."""

    KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def __init__(self, name: str, registry: Any = None):
        self.name = name
        self.registry = registry          # winreg, or a stand-in in tests

    def _winreg(self) -> Any:
        if self.registry is None:
            import winreg
            self.registry = winreg
        return self.registry

    def read(self) -> Optional[str]:
        reg = self._winreg()
        try:
            with reg.OpenKey(reg.HKEY_CURRENT_USER, self.KEY) as key:
                return str(reg.QueryValueEx(key, self.name)[0])
        except OSError:
            return None

    def write(self, command: str) -> None:
        reg = self._winreg()
        with reg.CreateKey(reg.HKEY_CURRENT_USER, self.KEY) as key:
            reg.SetValueEx(key, self.name, 0, reg.REG_SZ, command)

    def exists(self) -> bool:
        return self.read() is not None

    def unlink(self) -> None:
        reg = self._winreg()
        try:
            with reg.OpenKey(reg.HKEY_CURRENT_USER, self.KEY, 0, reg.KEY_SET_VALUE) as key:
                reg.DeleteValue(key, self.name)
        except OSError:
            pass

    def __str__(self) -> str:
        return f"HKCU\\{self.KEY}\\{self.name}"


class WindowsLogin:
    """Windows: the runner (employee/scripts/run_gateway.py, on the runtime's pythonw.exe, without a
    window) in the user's startup programs. Started and stopped by hand like `dealora start` and
    `dealora stop` do."""

    kind = "windows"

    def __init__(self, name: str, root: Path, registry: Any = None, runner: Any = None, python: Optional[str] = None):
        self.file = RunEntry(f"Dealora {name}", registry)
        self.root = Path(root)
        self.python = python or sys.executable
        self._runner = runner

    @staticmethod
    def available(run: Run = _run) -> bool:
        return os.name == "nt"

    def runner(self) -> Any:
        if self._runner is None:
            sys.path.insert(0, str(REPO / "employee" / "scripts"))
            import run_gateway
            self._runner = run_gateway
        return self._runner

    def command(self) -> str:
        """What Windows runs at login: the runtime's Python without a console window, and the runner."""
        python = Path(self.python)
        quiet = python.with_name("pythonw.exe")
        exe = quiet if quiet.is_file() else python
        return subprocess.list2cmdline([str(exe), str(WINDOWS_RUNNER), "--root", str(self.root)])

    def write(self, env: Dict[str, str], log: Path) -> None:
        # The runner works out its own environment (the runtime's home and command, the computer's
        # proxy): what Windows starts at login has the user's, not this shell's.
        self.file.write(self.command())

    def active(self) -> bool:
        return bool(self.runner().Layout(self.root).runner_pid())

    def enable(self, start: bool) -> None:
        if start:
            self.start()

    def start(self) -> None:
        layout = self.runner().Layout(self.root)
        if not layout.runner_pid():
            self.runner().start(layout, self.python)

    def stop(self) -> None:
        self.runner().stop(self.runner().Layout(self.root))

    def disable(self) -> None:
        self.stop()


def manager(root: Path, profile: str, run: Run = _run, home: Path = Path.home()) -> Optional[Any]:
    """This computer's service manager for her, or None when it has none she can use."""
    name = name_for(root, profile)
    if WindowsLogin.available(run):
        return WindowsLogin(name, root)
    if Launchd.available(run):
        return Launchd(name, home, run)
    if Systemd.available(run):
        return Systemd(name, home, run)
    return None


def install(root: Path, profile: str, hermes: str, start: bool = True, run: Run = _run,
            home: Path = Path.home(), env: Optional[Dict[str, str]] = None) -> Any:
    if not hermes:
        raise ServiceError("HERMES (the agent runtime's command) is not set")
    found = manager(root, profile, run, home)
    if found is None:
        raise ServiceError("this computer has no service manager for her (launchd on macOS, or systemd for your user "
                           "on Linux); start her with dealora start")
    if found.kind == "windows" and found.file.exists():
        found.write({}, Path(root) / "logs" / "dealora-gateway.out")      # the same runner: nothing to restart
        found.enable(start)
        return found
    log = Path(root) / "logs" / "dealora-gateway.out"
    log.parent.mkdir(parents=True, exist_ok=True)
    if found.file.exists():
        found.stop()                       # a changed definition is read again when she starts
    found.write(environment(Path(root), hermes, env), log)
    found.enable(start)
    return found


def remove(root: Path, profile: str, run: Run = _run, home: Path = Path.home()) -> bool:
    found = manager(root, profile, run, home)
    if found is None or not found.file.exists():
        return False
    found.disable()
    found.file.unlink()
    if isinstance(found, Systemd):
        run("systemctl", "--user", "daemon-reload")
    return True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("action", choices=("install", "remove", "start", "stop", "installed", "active", "describe"))
    parser.add_argument("--root", type=Path, required=True, help="the Hermes installation (HERMES_HOME)")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--no-start", action="store_true", help="with install: start her later")
    args = parser.parse_args(argv)
    root = args.root.expanduser()
    lang = lines.boss_language(root / "profiles" / args.profile)
    try:
        if args.action == "install":
            found = install(root, args.profile, os.environ.get("HERMES") or "", start=not args.no_start)
            print(lines.line("service_on", lang, how=f"{found.kind}: {found.file}"))
            return 0
        if args.action == "remove":
            print(lines.line("service_off" if remove(root, args.profile) else "service_none", lang))
            return 0
        found = manager(root, args.profile)
        installed = found is not None and found.file.exists()
        if args.action == "installed":
            return 0 if installed else 1
        if args.action == "describe":
            print(f"{found.kind} {found.file}" if installed else "none")
            return 0 if installed else 1
        if not installed:
            return 1
        if args.action == "active":
            return 0 if found.active() else 1
        if args.action == "start":
            found.start()
        else:
            found.stop()
        return 0
    except ServiceError as exc:
        print(f"service: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

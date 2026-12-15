"""Starting by herself: what service.py writes for launchd and systemd, and the commands it gives them."""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
sys.path.insert(0, str(HERE))

import service  # noqa: E402


class Calls:
    """The service manager's commands: kept, and answered as told (by their first words)."""

    def __init__(self, **answers):
        self.made, self.answers = [], answers

    def __call__(self, *args):
        self.made.append(args)
        code, out = self.answers.get(" ".join(args[:2]), (0, ""))
        return subprocess.CompletedProcess(args, code, out, "")

    def said(self, *words):
        return [made for made in self.made if made[:len(words)] == words]


def test_each_installation_and_profile_has_a_name_of_its_own(tmp_path):
    one, two = tmp_path / "a" / "hermes", tmp_path / "b" / "hermes"
    assert service.name_for(one, "dora") == service.name_for(one, "dora")
    assert service.name_for(one, "dora") != service.name_for(two, "dora")
    assert service.name_for(one, "Dora's work").startswith("Dora-s-work-")


def test_she_keeps_the_shells_path_proxies_and_language_and_nothing_else(tmp_path):
    env = service.environment(tmp_path, "/opt/hermes/bin/hermes", {
        "PATH": "/usr/bin:/bin", "HTTPS_PROXY": "http://127.0.0.1:7890", "LANG": "zh_TW.UTF-8",
        "DEEPSEEK_API_KEY": "sk-not-for-the-service", "HOME": "/Users/x", "EMPTY": ""})
    assert env == {"PATH": "/usr/bin:/bin", "HTTPS_PROXY": "http://127.0.0.1:7890", "LANG": "zh_TW.UTF-8",
                   "HERMES_HOME": str(tmp_path), "HERMES": "/opt/hermes/bin/hermes"}


def test_the_launch_agent_runs_her_runner_at_login_and_keeps_it_up(tmp_path):
    calls = Calls(**{"launchctl print": (113, "")})
    agent = service.Launchd("dora-abc123", home=tmp_path, run=calls, uid=501)
    log = tmp_path / "logs" / "dealora-gateway.out"
    agent.write({"PATH": "/usr/bin", "HERMES_HOME": "/h"}, log)
    assert agent.file == tmp_path / "Library" / "LaunchAgents" / "ai.dealora.dora-abc123.plist"
    plist = plistlib.loads(agent.file.read_bytes())
    assert plist["Label"] == "ai.dealora.dora-abc123"
    assert plist["ProgramArguments"] == ["/bin/bash", str(service.RUNNER)] and service.RUNNER.is_file()
    assert plist["EnvironmentVariables"] == {"PATH": "/usr/bin", "HERMES_HOME": "/h"}
    assert plist["RunAtLoad"] is True and plist["KeepAlive"] is True
    assert plist["StandardOutPath"] == plist["StandardErrorPath"] == str(log)
    assert not agent.active()
    agent.start()                                                     # not loaded: bootstrap
    assert calls.said("launchctl", "bootstrap") == [("launchctl", "bootstrap", "gui/501", str(agent.file))]
    agent.stop()
    assert calls.said("launchctl", "bootout") == []                   # nothing loaded, nothing to stop
    calls.answers["launchctl print"] = (0, "gui/501/ai.dealora.dora-abc123 = {\n\tstate = running\n}")
    assert agent.active()
    agent.start()                                                     # loaded: kickstart
    agent.stop()
    assert calls.said("launchctl", "kickstart") == [("launchctl", "kickstart", "gui/501/ai.dealora.dora-abc123")]
    assert calls.said("launchctl", "bootout") == [("launchctl", "bootout", "gui/501/ai.dealora.dora-abc123")]
    calls.answers["launchctl bootstrap"] = (5, "")
    calls.answers["launchctl print"] = (113, "")
    with pytest.raises(service.ServiceError):
        agent.start()


def test_the_systemd_unit_quotes_what_it_is_given_and_restarts_her(tmp_path, monkeypatch):
    monkeypatch.setenv("USER", "mei")
    monkeypatch.setattr(service.shutil, "which", lambda name: f"/usr/bin/{name}")
    calls = Calls()
    unit = service.Systemd("dora-abc123", home=tmp_path, run=calls)
    log = tmp_path / "logs" / "dealora-gateway.out"
    unit.write({"HERMES_HOME": '/home/mei/my "work"/50%', "PATH": "/usr/bin"}, log)
    assert unit.file == tmp_path / ".config" / "systemd" / "user" / "dealora-dora-abc123.service"
    text = unit.file.read_text(encoding="utf-8")
    assert 'Environment="HERMES_HOME=/home/mei/my \\"work\\"/50%%"' in text
    assert f"ExecStart=/bin/bash {service.RUNNER}" in text and "Restart=always" in text
    assert f"StandardOutput=append:{log}" in text and "WantedBy=default.target" in text
    unit.enable(start=True)
    assert calls.made == [("systemctl", "--user", "daemon-reload"),
                          ("systemctl", "--user", "enable", "--now", "dealora-dora-abc123.service"),
                          ("loginctl", "enable-linger", "mei")]
    unit.disable()
    assert calls.made[-1] == ("systemctl", "--user", "disable", "--now", "dealora-dora-abc123.service")
    calls.answers["systemctl --user"] = (1, "")
    with pytest.raises(service.ServiceError):
        unit.enable(start=False)


@pytest.mark.skipif(os.name == "nt", reason="Windows has its own (test_windows.py)")
def test_install_writes_it_once_more_and_remove_takes_it_away(tmp_path, monkeypatch):
    monkeypatch.setattr(service.Launchd, "available", staticmethod(lambda run=None: True))
    root, home = tmp_path / "hermes", tmp_path / "user"
    calls = Calls(**{"launchctl print": (113, "")})
    found = service.install(root, "dora", "/opt/hermes", start=False, run=calls, home=home, env={"PATH": "/usr/bin"})
    assert found.file.is_file() and calls.said("launchctl", "bootstrap") == []        # written; started with her
    assert (root / "logs").is_dir()
    service.install(root, "dora", "/opt/hermes", start=True, run=calls, home=home, env={"PATH": "/bin"})
    assert plistlib.loads(found.file.read_bytes())["EnvironmentVariables"]["PATH"] == "/bin"
    assert len(calls.said("launchctl", "bootstrap")) == 1
    assert service.remove(root, "dora", run=calls, home=home) and not found.file.exists()
    assert not service.remove(root, "dora", run=calls, home=home)
    with pytest.raises(service.ServiceError, match="HERMES"):
        service.install(root, "dora", "", run=calls, home=home)
    monkeypatch.setattr(service.Launchd, "available", staticmethod(lambda run=None: False))
    monkeypatch.setattr(service.Systemd, "available", staticmethod(lambda run=None: False))
    with pytest.raises(service.ServiceError, match="dealora start"):
        service.install(root, "dora", "/opt/hermes", run=calls, home=home)

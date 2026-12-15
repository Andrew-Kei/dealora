"""employee/setup_profile.py, employee/setup.sh for Windows: the same settings in the same order, the
same options, and the same rules for a setting that was tuned."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
sys.path.insert(0, str(HERE))

import setup_profile  # noqa: E402

HELPERS = "cfg|tune|cfg_default|uncfg|cfg_or_unset|host_cfg"


def shell_settings() -> list:
    found = []
    for line in (HERE / "setup.sh").read_text(encoding="utf-8").splitlines():
        if "() {" in line or line.lstrip().startswith("#"):
            continue
        found += re.findall(rf"(?:^|\s)({HELPERS}) ([A-Za-z_][A-Za-z0-9_.-]*)", line)
    return found


def python_settings() -> list:
    found = []
    for line in (HERE / "setup_profile.py").read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith(("def ", "#")):
            continue
        found += re.findall(rf"(?<![\w.])(?:s\.)?({HELPERS})\(\"([^\"]+)\"", line)
    return found


def test_the_same_settings_in_the_same_order_as_setup_sh():
    shell = shell_settings()
    assert len(shell) > 40                            # the parse found them
    assert python_settings() == shell


class Runtime:
    """The runtime's command: what it was asked, and a value for each setting it holds."""

    def __init__(self, held=None, cron=""):
        self.held, self.cron, self.calls = dict(held or {}), cron, []

    def __call__(self, *args, check=False):
        self.calls.append(args)
        words = [a for a in args if a not in ("-p", "dora")]
        if words[:2] == ["config", "get"]:
            if words[2] in self.held:
                return subprocess.CompletedProcess(args, 0, f"{self.held[words[2]]}\n", "")
            return subprocess.CompletedProcess(args, 1, "", "not set")
        if words[:2] == ["config", "set"]:
            self.held[words[2]] = words[3]
        if words[:2] == ["cron", "list"]:
            return subprocess.CompletedProcess(args, 0, self.cron, "")
        return subprocess.CompletedProcess(args, 0, "", "")


def made(tmp_path, runtime) -> setup_profile.Setup:
    s = setup_profile.Setup("hermes", tmp_path, "dora")
    s.run_hermes = runtime          # type: ignore[assignment]
    return s


def sets(runtime) -> list:
    return [args[args.index("set") + 1:] for args in runtime.calls if "set" in args]


def test_a_tuned_setting_is_written_the_first_time_and_kept_afterwards(tmp_path):
    runtime = Runtime({"delegation.max_iterations": "40"})
    s = made(tmp_path, runtime)
    s.first = True
    s.tune("delegation.max_iterations", "80")
    assert sets(runtime) == [("delegation.max_iterations", "80")]
    runtime.held["delegation.max_iterations"] = "40"
    runtime.calls.clear()
    s.first = False
    s.tune("delegation.max_iterations", "80")         # tuned since: kept
    s.tune("delegation.child_timeout_seconds", "900")     # never set: written
    assert sets(runtime) == [("delegation.child_timeout_seconds", "900")]


def test_a_setting_the_runtime_refuses_stops_the_setup(tmp_path):
    def refuses(*args, check=False):
        if check:
            raise setup_profile.SetupError("hermes config set failed")
        return subprocess.CompletedProcess(args, 1, "", "")
    s = made(tmp_path, refuses)
    with pytest.raises(setup_profile.SetupError):
        s.cfg("timezone", "Nowhere/Else")


def test_scheduled_jobs_are_found_by_their_exact_name(tmp_path):
    cron = ("Scheduled jobs:\n"
            "  1a2b3c  every 30m\n"
            "    Name: [bot:dora] 心跳\n"
            "  4d5e6f  daily\n"
            "    Name: [bot:dora] 每日复盘\n"
            "  778899\n"
            "    Name: [bot:dora] 心跳 (copy)\n")
    s = made(tmp_path, Runtime(cron=cron))
    assert s.job_ids("[bot:dora] 心跳") == ["1a2b3c"]
    assert s.job_ids("[bot:dora] 每日复盘") == ["4d5e6f"]
    assert s.job_ids("dealora-simulator (test)") == []


def test_paths_in_settings_are_written_as_json(tmp_path):
    """A Windows path's backslashes would be read as escapes in a bare YAML string."""
    home = r"C:\Users\Ada\.dealora\hermes\profiles\dora\employee\skills"
    assert json.loads(json.dumps([home])) == [home]
    source = (HERE / "setup_profile.py").read_text(encoding="utf-8")
    assert 'cfg("skills.external_dirs", json.dumps([str(home / "employee" / "skills")]))' in source


def test_the_options_are_setup_sh_s(monkeypatch):
    monkeypatch.delenv("DEALORA_LANGUAGE", raising=False)
    opts = setup_profile.parse(["--set", "boss_language=en", "--set=company.name=Acme", "--again", "--no-key",
                                "--no-mail", "--force"])
    assert opts["ask_args"] == ["--set", "boss_language=en", "--set=company.name=Acme", "--again"]
    assert opts["wizard_args"] == ["--no-model", "--no-mail"]
    assert opts["render_args"] == ["--force"]
    assert opts["need_model"] is False and opts["ask"] is True
    assert setup_profile.os.environ["DEALORA_LANGUAGE"] == "en"
    assert setup_profile.parse(["--yes"])["ask"] is False
    with pytest.raises(SystemExit) as stopped:
        setup_profile.parse(["--sideways"])
    assert stopped.value.code == 2
    with pytest.raises(SystemExit):
        setup_profile.parse(["--preset"])

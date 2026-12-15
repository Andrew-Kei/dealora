"""Connecting the boss's WhatsApp: the warning, the boss's own number, the bridge's parts, a port of
its own, the QR pairing, and what is saved. The runtime's npm and bridge are fakes here."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

import whatsappbind  # noqa: E402
from test_wizard import FakeConfig, Script  # noqa: E402

S = whatsappbind.SETTINGS
LOCK = {"packages": {"": {"dependencies": {"baileys": "7.0.0"}},
                     "node_modules/baileys": {"version": "7.0.0", "integrity": "sha512-x"}}}


class FakeRuntime:
    """npm install puts the locked packages in place; the bridge's pairing run saves the account
    of the phone that scanned (*hers*). Either can be made to fail."""

    def __init__(self, root: Path, hers: str = "85298765432", npm_fails: bool = False, pair_fails: bool = False):
        self.bridge = root / "bridge"
        self.bridge.mkdir(parents=True)
        (self.bridge / "bridge.js").write_text("// the bridge\n", encoding="utf-8")
        (self.bridge / "package-lock.json").write_text(json.dumps(LOCK), encoding="utf-8")
        self.hers, self.npm_fails, self.pair_fails, self.calls = hers, npm_fails, pair_fails, []

    def runtime(self):
        return whatsappbind.Runtime("/tools/node", "/tools/npm", self.bridge, "/tools:/usr/bin:/bin")

    def run(self, command, **kw):
        self.calls.append((command, kw))
        if command[1] == "install":
            if self.npm_fails:
                return subprocess.CompletedProcess(command, 1, "", "npm ERR! network ETIMEDOUT\n")
            (self.bridge / "node_modules" / "baileys").mkdir(parents=True)
            (self.bridge / "node_modules" / "baileys" / "package.json").write_text("{}", encoding="utf-8")
            (self.bridge / "node_modules" / ".package-lock.json").write_text(json.dumps(LOCK), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "", "")
        assert command[1] == str(whatsappbind.PAIR_SCRIPT)
        if self.pair_fails:
            return subprocess.CompletedProcess(command, 1)
        session = Path(command[command.index("--session") + 1])
        me = {"me": {"id": f"{self.hers}:7@s.whatsapp.net", "name": "Dora"}}
        (session / "creds.json").write_text(json.dumps(me), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    def paired(self):
        return [command for command, _ in self.calls if command[1] == str(whatsappbind.PAIR_SCRIPT)]


def bind(home, config, fake, choices, answers, lang="en", running=False):
    ui = Script(choices=choices, answers=answers)
    done = whatsappbind.bind(home, config, lang, ui, "hermes", runtime=fake.runtime, run=fake.run,
                             free=lambda home: 3001, wait=60, running=lambda config: running)
    return done, ui


def env(home):
    return whatsappbind.envfile.read_env_file(home / ".env")


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "hermes" / "profiles" / "dora"
    path.mkdir(parents=True)
    return path


def test_a_spare_number_is_linked_and_everything_is_saved(home, tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-not-for-the-bridge")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7890")
    fake, config = FakeRuntime(tmp_path), FakeConfig()
    done, ui = bind(home, config, fake, [0], ["91234567", "+852 9123 4567"])
    assert done
    assert env(home) == {"WHATSAPP_MODE": "bot", "WHATSAPP_DM_POLICY": "allowlist", "WHATSAPP_GROUP_POLICY": "disabled",
                         "WHATSAPP_ALLOWED_USERS": "85291234567", "WHATSAPP_ENABLED": "true"}
    assert config.values[whatsappbind.PORT_KEY] == "3001"
    assert config.values[S + "whatsapp_chat"] == "85291234567" and config.values[S + "whatsapp_since"]
    shown = "\n".join(ui.lines)
    assert "WhatsApp may ban the number" in shown and "never your own" in shown
    assert "Write it as + then the country code" in shown
    assert "WhatsApp is connected: she writes from +85298765432 to you at +85291234567." in shown
    (install, install_kw), (pairing, pairing_kw) = fake.calls
    assert install == ["/tools/npm", "install", "--no-fund", "--no-audit", "--progress=false"]
    assert install_kw["cwd"] == str(fake.bridge)
    session, staged = home / "platforms" / "whatsapp" / "session", home / "platforms" / "whatsapp" / "session-new"
    assert pairing == ["/tools/node", str(whatsappbind.PAIR_SCRIPT), "--bridge", str(fake.bridge), "--session", str(staged),
                       "--lang", "en"]
    assert whatsappbind.PAIR_SCRIPT.is_file() and pairing_kw["cwd"] == str(fake.bridge)
    assert pairing_kw["umask"] == 0o077 and (os.name == "nt" or stat.S_IMODE(session.stat().st_mode) == 0o700)
    assert whatsappbind.linked_number(session) == "85298765432" and not staged.exists()
    assert "DEEPSEEK_API_KEY" not in pairing_kw["env"] and pairing_kw["env"]["HTTPS_PROXY"] == "http://127.0.0.1:7890"
    assert pairing_kw["env"]["PATH"].startswith("/tools")


def test_a_passkey_browser_is_handed_to_the_pairing(home, tmp_path):
    fake, config = FakeRuntime(tmp_path), FakeConfig()
    ui = Script(choices=[0], answers=["+852 9123 4567"])
    assert whatsappbind.bind(home, config, "zh", ui, "hermes", runtime=fake.runtime, run=fake.run, free=lambda home: 3001,
                             wait=60, running=lambda config: False, passkey_browser="/Applications/Chrome")
    assert fake.paired()[0][-4:] == ["--lang", "zh", "--passkey-browser", "/Applications/Chrome"]


def test_not_now_changes_nothing(home, tmp_path):
    fake, config = FakeRuntime(tmp_path), FakeConfig()
    done, ui = bind(home, config, fake, [1], [])
    assert not done and fake.calls == [] and not (home / ".env").exists() and config.values == {}
    assert "nothing was changed" in ui.lines[-1]


def test_the_bosss_own_number_is_not_hers(home, tmp_path):
    fake, config = FakeRuntime(tmp_path, hers="85291234567"), FakeConfig()
    done, ui = bind(home, config, fake, [0], ["+85291234567"])
    assert not done and not (home / "platforms" / "whatsapp" / "session").exists() and not (home / "platforms" / "whatsapp" / "session-new").exists()
    assert not (home / ".env").exists() and config.values == {}
    shown = "\n".join(ui.lines)
    assert "The phone that scanned is +85291234567, the number you gave as the one you use every day." in shown
    assert "log out this \"Hermes Agent\"" in shown

    fake.hers = "85298765432"
    assert bind(home, config, fake, [0], ["+85291234567"])[0]
    done, ui = bind(home, config, fake, [0, 0], ["+852 9876 5432"])      # keeps her link, gives hers as the boss's
    assert not done and "+85298765432 is the number she is linked to; it cannot be yours too." in "\n".join(ui.lines)
    assert config.values[S + "whatsapp_chat"] == "85291234567"


def test_a_link_is_kept_and_a_new_boss_number_is_greeted_once(home, tmp_path):
    fake, config = FakeRuntime(tmp_path), FakeConfig()
    assert bind(home, config, fake, [0], ["+85291234567"])[0]
    since = config.values[S + "whatsapp_since"]
    done, ui = bind(home, config, fake, [0, 0], [None])            # go on; keep the link; the same number
    assert done and len(fake.paired()) == 1 and config.values[S + "whatsapp_since"] == since
    assert "? She is connected to WhatsApp: she writes from +85298765432 to you at +85291234567.: Keep it | " \
           "Link again (another number for her)" in ui.lines
    assert bind(home, config, fake, [0, 0], ["+852 6123 4567"])[0]
    assert config.values[S + "whatsapp_chat"] == "85261234567" and config.values[S + "whatsapp_since"] >= since
    assert env(home)["WHATSAPP_ALLOWED_USERS"] == "85261234567"
    assert bind(home, config, fake, [0, 1], [None])[0] and len(fake.paired()) == 2      # linked again


def test_a_failed_try_at_linking_again_keeps_the_link_she_has(home, tmp_path):
    fake, config = FakeRuntime(tmp_path), FakeConfig()
    assert bind(home, config, fake, [0], ["+85291234567"])[0]
    before = dict(config.values), env(home)
    fake.pair_fails = True
    done, ui = bind(home, config, fake, [0, 1], [None])                  # link again: no scan
    assert not done and whatsappbind.linked_number(home / "platforms" / "whatsapp" / "session") == "85298765432"
    assert not (home / "platforms" / "whatsapp" / "session-new").exists() and (dict(config.values), env(home)) == before
    fake.pair_fails, fake.hers = False, "85291234567"
    assert not bind(home, config, fake, [0, 1], [None])[0]               # the boss's own phone scanned
    assert whatsappbind.linked_number(home / "platforms" / "whatsapp" / "session") == "85298765432"


def test_while_she_runs_her_link_is_neither_changed_nor_removed(home, tmp_path):
    fake, config = FakeRuntime(tmp_path), FakeConfig()
    assert bind(home, config, fake, [0], ["+85291234567"])[0]
    done, ui = bind(home, config, fake, [0, 1], [], running=True)
    assert not done and len(fake.paired()) == 1
    assert ui.lines[-1] == "She is using WhatsApp right now. Run dealora stop, then dealora whatsapp, then dealora start."
    assert bind(home, config, fake, [0, 0], ["+852 6123 4567"], running=True)[0]       # a new boss number: fine
    ui = Script()
    assert not whatsappbind.remove(home, config, "zh", ui, running=lambda config: True)
    assert ui.lines[-1] == "她正在用 WhatsApp。先运行 dealora stop，再运行 dealora whatsapp --remove，然后 dealora start。"
    assert env(home)["WHATSAPP_ENABLED"] == "true" and (home / "platforms" / "whatsapp" / "session" / "creds.json").exists()
    assert whatsappbind.bridge_running(config, taken=lambda port: port == 3001)
    assert not whatsappbind.bridge_running(FakeConfig(), taken=lambda port: True)        # no port: never linked


def test_what_did_not_work_says_what_to_do_and_changes_nothing(home, tmp_path):
    fake, config = FakeRuntime(tmp_path / "a", npm_fails=True), FakeConfig()
    done, ui = bind(home, config, fake, [0], ["+85291234567"])
    assert not done and "network ETIMEDOUT" in "\n".join(ui.lines) and "NPM_CONFIG_REGISTRY" in "\n".join(ui.lines)
    fake = FakeRuntime(tmp_path / "b", pair_fails=True)
    done, ui = bind(home, config, fake, [0], ["+85291234567"])
    assert not done and "It did not link (exit 1)" in "\n".join(ui.lines)
    assert not (home / ".env").exists() and config.values == {}

    def missing():
        raise RuntimeError("no node or npm among the runtime's tools")
    ui = Script(choices=[0], answers=["+85291234567"])
    assert not whatsappbind.bind(home, config, "zh", ui, "hermes", runtime=missing)
    assert "找不到 agent runtime 的 WhatsApp 连接（no node or npm among the runtime's tools）。" in ui.lines


def test_the_check_and_disconnecting(home, tmp_path):
    fake, config = FakeRuntime(tmp_path), FakeConfig()
    ui = Script()
    assert not whatsappbind.check(home, config, "en", ui, runtime=fake.runtime) and "not connected" in ui.lines[-1]
    assert bind(home, config, fake, [0], ["+85291234567"])[0]
    ui = Script()
    assert whatsappbind.check(home, config, "en", ui, runtime=fake.runtime)
    assert ui.lines[-1] == "WhatsApp: she writes from +85298765432 to you at +85291234567"
    whatsappbind.envfile.write_env_value(home / ".env", "WHATSAPP_MODE", "self-chat")
    (home / "platforms" / "whatsapp" / "session" / "creds.json").unlink()
    ui = Script()
    assert not whatsappbind.check(home, config, "en", ui, runtime=fake.runtime)
    assert ui.lines[-1] == ("WhatsApp: its settings are incomplete; her number is not linked "
                            "(run dealora whatsapp again)")
    ui = Script()
    assert whatsappbind.remove(home, config, "en", ui, running=lambda config: False)
    assert env(home)["WHATSAPP_ENABLED"] == "false" and env(home)["WHATSAPP_ALLOWED_USERS"] == ""
    assert S + "whatsapp_chat" not in config.values and not (home / "platforms" / "whatsapp" / "session").exists()
    assert "log out \"Hermes Agent\"" in ui.lines[-1]


def test_the_link_is_where_the_runtime_looks_for_it(home, tmp_path):
    fake, config = FakeRuntime(tmp_path), FakeConfig()
    legacy = home / "whatsapp" / "session"                 # paired by the runtime's own `hermes whatsapp`
    legacy.mkdir(parents=True)
    assert whatsappbind.session_folder(home, config) == home / "platforms" / "whatsapp" / "session"   # empty: not used
    (legacy / "creds.json").write_text(json.dumps({"me": {"id": "85255550000:3@s.whatsapp.net"}}), encoding="utf-8")
    assert whatsappbind.session_folder(home, config) == legacy
    done, ui = bind(home, config, fake, [0, 0], ["+85291234567"])            # keep that link
    assert done and "A WhatsApp number is linked here already: +85255550000." in "\n".join(ui.lines)
    assert bind(home, config, fake, [0, 1], [None])[0]                       # link again: in the same place
    assert whatsappbind.linked_number(legacy) == "85298765432" and not (home / "platforms" / "whatsapp").exists()
    config.set(whatsappbind.PORT_KEY.rsplit(".", 1)[0] + ".session_path", "~/elsewhere")
    assert whatsappbind.session_folder(home, config) == Path.home() / "elsewhere"


def test_her_bridge_gets_a_port_nothing_else_uses(home):
    sibling = home.parent / "lab" / "platforms" / "whatsapp"
    sibling.mkdir(parents=True)
    (sibling / "bridge_port").write_text("3001\n", encoding="utf-8")
    assert whatsappbind.free_port(home, taken=lambda port: port == 3002) == 3003


def test_numbers_are_written_with_their_country_code():
    assert whatsappbind.parse_number("+852 9123 4567") == "85291234567"
    assert whatsappbind.parse_number("00852 9123-4567") == "85291234567"
    assert whatsappbind.parse_number("(+1) 415 555 0100") == ""                 # + first
    assert [whatsappbind.parse_number(t) for t in ("91234567", "+12", "+852 9123 4567 ext 2", "")] == [""] * 4


@pytest.mark.skipif(os.name == "nt", reason="a folder's mode bits do not make it read-only on Windows")
def test_the_runtime_is_found_through_its_own_commands(home, tmp_path, monkeypatch):
    root, tools = tmp_path / "runtime", tmp_path / "tools"
    install = root / "scripts" / "whatsapp-bridge"
    (install / "node_modules" / "baileys").mkdir(parents=True)
    (install / "bridge.js").write_text("// the bridge\n", encoding="utf-8")
    tools.mkdir()
    monkeypatch.setattr(whatsappbind, "runtime_path", lambda hermes: [str(tmp_path / "elsewhere"), str(root)])
    calls = []

    def hermes(command, **kw):                 # node and npm arrive with pm install
        calls.append(command[1:])
        if command[1:3] == ["pm", "install"]:
            for name in ("node", "npm"):
                (tools / name).write_text("#!/bin/sh\n", encoding="utf-8")
                (tools / name).chmod(0o755)
        return subprocess.CompletedProcess(command, 0, json.dumps({"PATH": str(tools)}), "")

    with pytest.raises(RuntimeError, match="no node or npm"):
        whatsappbind.find_runtime("hermes", home, run=hermes)            # the doctor installs nothing
    said = []
    found = whatsappbind.find_runtime("hermes", home, run=hermes, prepare=lambda: said.append("installing"))
    assert said == ["installing"] and ["pm", "install", "node", "npm"] in calls
    assert found.node == str(tools / "node") and found.npm == str(tools / "npm")
    assert found.bridge == install and found.path.startswith(str(tools)) and not (install / ".write_test").exists()

    install.chmod(0o555)                                                 # read-only, as in a Docker image
    try:
        assert whatsappbind.find_runtime("hermes", home, run=hermes, copy=False).bridge == install   # no copy yet
        found = whatsappbind.find_runtime("hermes", home, run=hermes)
        mirror = home / "scripts" / "whatsapp-bridge"
        assert found.bridge == mirror and (mirror / "node_modules" / "baileys").is_dir()   # what the image had
        (mirror / "node_modules" / "own").mkdir()
        install.chmod(0o755)
        (install / "bridge.js").write_text("// a newer bridge\n", encoding="utf-8")
        install.chmod(0o555)
        found = whatsappbind.find_runtime("hermes", home, run=hermes)
        assert (mirror / "bridge.js").read_text(encoding="utf-8") == "// a newer bridge\n" and (mirror / "node_modules" / "own").is_dir()
        assert whatsappbind.find_runtime("hermes", home, run=hermes, copy=False).bridge == mirror
    finally:
        install.chmod(0o755)

#!/usr/bin/env python3
"""employee/setup.sh, for Windows: make a Hermes profile into a sales employee for your company.
Safe to re-run.

    setup_profile.py [--again] [--preset NAME] [--answers FILE] [--set KEY=VALUE ...] [--yes]
                     [--force] [--no-model] [--no-mail] [--no-phone]

`dealora setup` runs it on Windows, where there is no bash; macOS and Linux run employee/setup.sh.
Its options, its environment (PROFILE, HERMES_HOME, HERMES, WEBAPP_PORT, WEBAPP_HOST,
WEBAPP_PUBLIC_URL, DEALORA_MODEL_PROVIDER, DEALORA_MODEL, DEALORA_MODEL_BASE_URL and the provider's
key variable) and what it does are setup.sh's, step by step and setting by setting:
tests/test_setup_profile.py compares the two. Where Windows differs: the dealora plugin is reached
through a directory junction (no administrator rights needed), and paths in settings are written
as JSON, backslashes and all.

Standard library only; run it on the agent runtime's own Python, as `dealora setup` does.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import brand  # noqa: E402
import lines  # noqa: E402
import winsys  # noqa: E402
from bindkit import LANGUAGES, NEUTRAL  # noqa: E402

REPO = HERE.parent
PY = sys.executable
DESCRIPTION = ("AI sales employee: finds customers, researches them, writes to them and follows up, "
               "around the clock")
# The runtime's Docker image reports a missing pnpm on every command (see setup.sh); dropped here too.
IMAGE_NOTICE = "install out of sync (pnpm: not installed or outdated) — this docker-managed install"


class SetupError(Exception):
    pass


class Setup:
    def __init__(self, hermes: str, root: Path, profile: str):
        self.hermes = hermes
        self.root = root
        self.profile = profile
        self.home = root / "profiles" / profile
        self.log = root / "logs" / "dealora-setup.log"
        self.first = False
        self.look = brand.Look()

    # ----------------------------------------------------------------- the runtime
    def run_hermes(self, *args: str, check: bool = False) -> subprocess.CompletedProcess:
        """The runtime, run from a neutral folder, its output kept in the setup log."""
        done = subprocess.run([self.hermes, *args], cwd=NEUTRAL, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", stdin=subprocess.DEVNULL, creationflags=winsys.hidden())
        err = "\n".join(line for line in (done.stderr or "").splitlines() if IMAGE_NOTICE not in line)
        if err.strip():
            self.note_log(f"hermes {' '.join(args[:4])}: {err.strip()}")
        if check and done.returncode != 0:
            raise SetupError(f"hermes {' '.join(args[:4])} failed: {(err or done.stdout or '').strip()[-600:]}")
        return done

    def note_log(self, text: str) -> None:
        try:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log, "a", encoding="utf-8") as log:
                log.write(text.rstrip() + "\n")
        except OSError:
            pass

    def cfg(self, key: str, value: str) -> None:
        self.run_hermes("-p", self.profile, "config", "set", key, value, check=True)

    def cfg_default(self, key: str, value: str) -> None:
        """A default: written only when the profile has no value yet, so whatever was tuned stays."""
        if self.run_hermes("-p", self.profile, "config", "get", key).returncode != 0:
            self.cfg(key, value)

    def tune(self, key: str, value: str) -> None:
        """A tunable setting: written on the profile's first setup, afterwards only when it has no value."""
        if self.first:
            self.cfg(key, value)
        else:
            self.cfg_default(key, value)

    def uncfg(self, key: str) -> None:
        self.run_hermes("-p", self.profile, "config", "unset", key)

    def cfg_or_unset(self, key: str, value: str) -> None:
        if value:
            self.cfg(key, value)
        else:
            self.uncfg(key)

    def host_cfg(self, key: str, value: str) -> None:
        self.run_hermes("config", "set", key, value, check=True)

    def host_get(self, key: str) -> Optional[str]:
        done = self.run_hermes("config", "get", key)
        return done.stdout.strip() if done.returncode == 0 else None

    def job_ids(self, name: str) -> List[str]:
        """The ids of this profile's scheduled jobs with exactly this name."""
        found, current = [], ""
        for line in (self.run_hermes("-p", self.profile, "cron", "list").stdout or "").splitlines():
            start = re.match(r"^  ([0-9a-f]+)( |$)", line)
            if start:
                current = start.group(1)
            named = re.match(r"^    Name: +(.*)$", line)
            if named and named.group(1).rstrip() == name and current:
                found.append(current)
        return found

    # ----------------------------------------------------------------- our own scripts
    def script(self, name: str, *args: str, quiet: bool = False) -> subprocess.CompletedProcess:
        env = dict(os.environ, HERMES=self.hermes)
        out = subprocess.DEVNULL if quiet else None
        return subprocess.run([PY, str(HERE / name), *args], env=env, stdout=out, stderr=out)

    def onboard(self, *args: str) -> None:
        if self.script("onboard.py", *args).returncode != 0:
            raise SetupError(f"onboard.py {args[0]} failed")

    def answer(self, key: str) -> str:
        done = subprocess.run([PY, str(HERE / "onboard.py"), "get", str(self.home), key], capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"))     # written as it is read
        return (done.stdout or "").rstrip("\r\n")

    def lang(self) -> str:
        given = os.environ.get("DEALORA_LANGUAGE")
        return given if given in LANGUAGES else lines.boss_language(self.home)

    def told(self, key: str, **values: str) -> str:
        try:
            return lines.line(key, self.lang(), **values)
        except Exception:
            return key

    def model_ready(self) -> bool:
        return self.script("modelbind.py", str(self.home), "--profile", self.profile, "--check", "--offline",
                           quiet=True).returncode == 0

    def mail_bound(self) -> bool:
        try:
            text = (self.home / ".env").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        if not re.search(r"^EMAIL_PASSWORD=.+", text, re.M):
            return False
        address = self.run_hermes("-p", self.profile, "config", "get",
                                  "plugins.entries.dealora.settings.mail_address").stdout or ""
        return "@" in address

    def soul_print(self) -> str:
        import hashlib
        try:
            return hashlib.sha256((self.home / "SOUL.md").read_bytes()).hexdigest()
        except OSError:
            return ""

    def gateway_serves_her(self) -> bool:
        if (self.home / "gateway.parked").exists():
            return False
        try:
            pid = int(json.loads((self.root / "gateway.pid").read_text(encoding="utf-8")).get("pid") or 0)
        except (OSError, ValueError, AttributeError, TypeError):
            return False
        return winsys.alive(pid, "python", "hermes")


def parse(argv: List[str]) -> dict:
    """setup.sh's options, sorted into what goes to onboard.py/wizard.py and what this script uses."""
    opts = {"ask_args": [], "wizard_args": [], "render_args": [], "need_model": True, "ask": True}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--preset", "--answers", "--set"):
            if i + 1 >= len(argv):
                raise SystemExit(f"{arg} needs a value")
            value = argv[i + 1]
            opts["ask_args"] += [arg, value]
            if arg == "--set" and value.startswith("boss_language="):
                os.environ["DEALORA_LANGUAGE"] = value.split("=", 1)[1]
            i += 1
        elif arg.startswith(("--preset=", "--answers=", "--set=")) or arg == "--again":
            opts["ask_args"].append(arg)
            if arg.startswith("--set=boss_language="):
                os.environ["DEALORA_LANGUAGE"] = arg[len("--set=boss_language="):]
        elif arg == "--yes":
            opts["ask_args"].append(arg)
            opts["ask"] = False
        elif arg in ("--no-mail", "--no-phone"):
            opts["wizard_args"].append(arg)
        elif arg == "--force":
            opts["render_args"].append(arg)
        elif arg in ("--no-model", "--no-key"):
            opts["need_model"] = False
            opts["wizard_args"].append("--no-model")
        elif arg in ("-h", "--help"):
            print(__doc__)
            raise SystemExit(0)
        else:
            print(f"unknown option: {arg} (see --help)", file=sys.stderr)
            raise SystemExit(2)
        i += 1
    return opts


def main(argv: Optional[List[str]] = None) -> int:
    opts = parse(list(sys.argv[1:] if argv is None else argv))
    profile = os.environ.get("PROFILE") or "dora"
    root = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser()
    hermes = os.environ.get("HERMES") or shutil.which("hermes") or ""
    if not hermes:
        print("hermes not found; install Hermes first (see the README)", file=sys.stderr)
        return 1
    s = Setup(hermes, root, profile)
    try:
        return setup(s, opts)
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        print(f"  ({s.log})", file=sys.stderr)
        return 1


def setup(s: Setup, opts: dict) -> int:
    look, home, profile = s.look, s.home, s.profile
    tty = sys.stdin.isatty()

    # Her model: chosen on the terminal (as dealora model does), or without questions from the
    # environment. A script that gives neither stops here, before changing anything.
    provider = os.environ.get("DEALORA_MODEL_PROVIDER") or ""
    if not provider and os.environ.get("DEEPSEEK_API_KEY"):
        provider = "deepseek"
    if opts["need_model"] and not provider and (not opts["ask"] or not tty) and not s.model_ready():
        print("she needs a model: set DEALORA_MODEL_PROVIDER and that provider's key (see .env.example),", file=sys.stderr)
        print("or pass --no-model and choose it later with dealora model", file=sys.stderr)
        return 1

    # The first setup of this profile, until her files are rendered once.
    s.first = not (home / "employee" / "rendered.json").is_file()

    # A new profile holds the runtime's own starter SOUL.md; its fingerprint is noted when the
    # profile is made, so her first job description replaces it without a backup.
    starter = home / "employee" / "starter-soul"
    if not home.is_dir():
        with look.spin(s.told("creating", profile=profile)):
            s.run_hermes("profile", "create", profile, "--description", DESCRIPTION, check=True)
            (home / "employee").mkdir(parents=True, exist_ok=True)
            starter.write_text(s.soul_print() + "\n", encoding="utf-8")

    # Her model from the environment, while she has none that works (scripts).
    if provider and not s.model_ready():
        look.say("her model")
        args = ["--lang", s.lang(), "--provider", provider]
        if os.environ.get("DEALORA_MODEL"):
            args += ["--model", os.environ["DEALORA_MODEL"]]
        if s.script("modelbind.py", str(home), "--profile", profile, *args).returncode != 0:
            print("her model is not set up: fix DEALORA_MODEL_PROVIDER or its key and run setup again, "
                  "or run dealora model", file=sys.stderr)
            return 1

    # On a terminal the wizard asks everything; otherwise the answers given are taken as they are.
    if opts["ask"] and tty:
        done = s.script("wizard.py", str(home), "--profile", profile, *opts["ask_args"], *opts["wizard_args"])
        if done.returncode != 0:
            return done.returncode
    else:
        look.say("company profile")
        s.onboard("ask", str(home), *opts["ask_args"])

    try:
        noted = starter.read_text(encoding="utf-8").strip()
    except OSError:
        noted = ""
    if s.first and noted and s.soul_print() == noted:
        (home / "SOUL.md").unlink(missing_ok=True)
    s.onboard("render", str(home), *opts["render_args"])
    starter.unlink(missing_ok=True)

    # From the practice market (releases before 0.2) to real mail: her records with simulated buyers
    # move to the archive, and so does her conversation with them.
    data_dir = home / "plugin-data" / "dealora"
    simulator = s.job_ids("dealora-simulator (test)")
    if (data_dir / "webhook.json").exists() or simulator:
        if s.gateway_serves_her():
            print(s.told("upgrade_running"), file=sys.stderr)
            return 1
        archive = home / "archive" / f"practice-market-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        look.say(s.told("upgrade_moving", archive=str(archive)))
        (archive / "desk").mkdir(parents=True, exist_ok=True)
        if data_dir.is_dir():
            shutil.move(str(data_dir), str(archive / "plugin-data"))
        for folder in ("companies", "market", "reviews", "worklog"):
            if (home / "desk" / folder).is_dir():
                shutil.move(str(home / "desk" / folder), str(archive / "desk" / folder))
        for job in simulator:
            s.run_hermes("-p", profile, "cron", "remove", job, check=True)
        (home / "scripts" / "dealora_simulator_tick.py").unlink(missing_ok=True)
        if s.run_hermes("-p", profile, "sessions", "archive", "--title", "Bot Chat", "--include-open",
                        "--yes").returncode != 0:
            look.say(s.told("upgrade_conversation"))
        s.run_hermes("config", "unset", f"platforms.webhook.extra.routes.{profile}-email-reply")
        routes = s.host_get("platforms.webhook.extra.routes") or ""
        if not re.search(r"^[A-Za-z0-9_-]*:", routes, re.M):
            s.host_cfg("platforms.webhook.enabled", "false")
        s.cfg("plugins.entries.dealora.settings.send_window", "business_hours")
    for folder in ("companies", "market", "reviews", "worklog"):
        (home / "desk" / folder).mkdir(parents=True, exist_ok=True)

    with look.spin(s.told("setting_up")):
        configure(s)

    # What she still lacks (the wizard offered both). From the installer, its own last word says
    # what to run first.
    if not os.environ.get("DEALORA_FROM_INSTALL") and not s.model_ready():
        look.warn(s.told("no_model"))
    if not s.mail_bound():
        look.warn(s.told("no_mail"))
    look.ok(s.told("ready", company=s.answer("company.name")))
    if (home / "gateway.parked").exists():
        look.say(f"the profile is parked: remove {home / 'gateway.parked'} before the gateway should serve it")
    return 0


def configure(s: Setup) -> None:
    """Everything setup.sh does between its two spinner lines, in the same order."""
    home, profile = s.home, s.profile
    cfg, tune, cfg_default, uncfg, cfg_or_unset = s.cfg, s.tune, s.cfg_default, s.uncfg, s.cfg_or_unset
    host_cfg = s.host_cfg

    # The dealora plugin, linked from this repo (a directory junction on Windows).
    (home / "plugins").mkdir(parents=True, exist_ok=True)
    how = winsys.link_folder(REPO / "plugin" / "dealora", home / "plugins" / "dealora")
    s.note_log(f"dealora plugin: {how} to {REPO / 'plugin' / 'dealora'}")
    s.run_hermes("-p", profile, "plugins", "enable", "dealora", check=True)

    # From the company profile.
    cfg("timezone", s.answer("tz.name"))
    cfg("plugins.entries.dealora.settings.language", s.answer("boss_language"))
    # Her emails go out in the owner's name, with their signature (dealora mail binds the mailbox).
    cfg_or_unset("plugins.entries.dealora.settings.owner_name", s.answer("owner.name"))
    cfg_or_unset("plugins.entries.dealora.settings.owner_title", s.answer("owner.title"))
    cfg("plugins.entries.dealora.settings.signature", s.answer("signature"))
    uncfg("plugins.entries.dealora.settings.sender")
    # The skills setup rendered; skills the employee writes herself go to the profile's own skills folder.
    cfg("skills.external_dirs", json.dumps([str(home / "employee" / "skills")]))
    uncfg("plugins.entries.dealora.settings.skills_dir")

    # Her thinking is shown in the workbench.
    tune("display.show_reasoning", "true")

    # One lifelong main session (the Bot Chat).
    cfg("sessions.orphan_end_grace_s", "0")
    tune("compression.threshold_tokens", "120000")
    cfg("tools.tool_search.enabled", "off")
    cfg("display.busy_input_mode", "steer")

    # Sub-agents: at most 3 at once, 80 steps each, ended after 15 minutes without activity.
    cfg("delegation.max_concurrent_children", "3")
    tune("delegation.max_iterations", "80")
    tune("delegation.child_timeout_seconds", "900")
    cfg("agent.disabled_toolsets", '["kanban", "cronjob", "clarify"]')

    # Dangerous commands wait for a person and are refused after 30 seconds.
    cfg("approvals.mode", "manual")
    cfg("approvals.timeout", "30")

    # Hermes does not rewrite her skills or memory behind her back (phase 1).
    cfg("auxiliary.background_review.enabled", "false")
    cfg("memory.nudge_interval", "0")
    cfg("skills.creation_nudge_interval", "0")
    cfg("curator.enabled", "false")

    # The plugin feeds events into the main session.
    cfg("plugins.entries.dealora.allow_gateway_injection", "true")
    # Mail: working days 9:00-18:00 her time, at most 30 first emails a day, chased after 3 working days.
    tune("plugins.entries.dealora.settings.send_window", "business_hours")
    cfg_default("plugins.entries.dealora.settings.daily_first_emails", "30")
    tune("plugins.entries.dealora.settings.follow_up_workdays", "3")
    uncfg("plugins.entries.dealora.settings.follow_up_hours")
    # The runtime's own email channel would read the owner's mailbox too; she reads it through the plugin.
    cfg("platforms.email.enabled", "false")
    tune("plugins.entries.dealora.settings.idle_minutes", "60")
    # The daily cap on spending is in the boss's currency; a cap set before 0.2 stays, in yuan.
    old_cap = s.run_hermes("-p", profile, "config", "get", "plugins.entries.dealora.settings.daily_cap_cny")
    if old_cap.returncode == 0 and old_cap.stdout.strip():
        cfg_default("plugins.entries.dealora.settings.daily_cap", old_cap.stdout.strip())
        cfg_default("plugins.entries.dealora.settings.currency", "CNY")
    uncfg("plugins.entries.dealora.settings.daily_cap_cny")
    uncfg("plugins.entries.dealora.settings.usd_cny")
    tune("plugins.entries.dealora.settings.low_water", "5")
    tune("plugins.entries.dealora.settings.max_workers", "3")

    # Settings of the task-card architecture this replaced.
    uncfg("kanban.auto_decompose")
    uncfg("kanban.auto_subscribe_on_create")
    uncfg("kanban.max_in_progress")
    uncfg("plugins.stream_reasoning_deltas")
    uncfg("loops.max_ticks")

    # A local proxy in fake-IP mode (Clash) answers DNS with 198.18.0.0/15: declare the range only
    # where DNS does that.
    if fake_ip_dns():
        cfg("security.fake_ip_ranges", '["198.18.0.0/15"]')

    # Earlier releases ran her heartbeat and daily review as cron jobs.
    for name in (f"[bot:{profile}] 心跳", f"[bot:{profile}] 每日复盘"):
        for job in s.job_ids(name):
            s.run_hermes("-p", profile, "cron", "remove", job, check=True)
    (home / "scripts" / "dealora_heartbeat.py").unlink(missing_ok=True)

    # kanban.dispatch_profiles is an allow-list; left alone when it is already set.
    if s.host_get("kanban.dispatch_profiles") is None:
        host_cfg("kanban.dispatch_profiles", '["default"]')
    # The plugin used to run on the host too.
    host_link = s.root / "plugins" / "dealora"
    target = winsys.link_target(host_link)
    if target is not None and _same(target, REPO / "plugin" / "dealora"):
        s.run_hermes("plugins", "disable", "dealora")
        winsys.unlink(host_link)
        s.run_hermes("config", "unset", "plugins.entries.dealora")

    # Her workbench.
    host_cfg("webapp.enabled", "true")
    if os.environ.get("WEBAPP_PORT"):
        host_cfg("webapp.port", os.environ["WEBAPP_PORT"])
    if os.environ.get("WEBAPP_HOST"):
        host_cfg("webapp.host", os.environ["WEBAPP_HOST"])
    if os.environ.get("WEBAPP_PUBLIC_URL"):
        host_cfg("webapp.public_url", os.environ["WEBAPP_PUBLIC_URL"])

    # Every continuing conversation rebuilds its instructions from the current SOUL.md and skills.
    s.run_hermes("-p", profile, "sessions", "refresh-prompts")


def fake_ip_dns() -> bool:
    try:
        return ipaddress.ip_address(socket.gethostbyname("example.com")) in ipaddress.ip_network("198.18.0.0/15")
    except (OSError, ValueError):
        return False


def _same(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))
    except OSError:
        return False


if __name__ == "__main__":
    sys.exit(main())

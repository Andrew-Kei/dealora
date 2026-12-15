#!/usr/bin/env python3
"""Connect WhatsApp: she writes to the boss there from a spare number, and the boss writes to her
from their own.

    whatsappbind.py <profile home> --profile NAME [--lang zh-hant|zh|en]
    whatsappbind.py <profile home> --profile NAME --check      look at what is saved, change nothing (doctor)
    whatsappbind.py <profile home> --profile NAME --remove     disconnect WhatsApp
    whatsappbind.py <profile home> --profile NAME --passkey-browser EXECUTABLE
                    when WhatsApp asks the spare number for its passkey: a local Chrome or Edge answers

She uses the agent runtime's own WhatsApp bridge (Baileys), linked to the number as one more device,
the way WhatsApp Web is. It is not WhatsApp's official interface and it breaks WhatsApp's terms:
WhatsApp may ban the number. So the number is a spare one, never the boss's own; the boss writes to
it from their own WhatsApp, the only number she listens to. The linking itself is whatsapp_pair.mjs,
on the Baileys installed for that bridge: the bridge's own pairing misses a notification WhatsApp
sends when the phone scans (why, in that file).

It warns first, then asks for the boss's own number, installs what the bridge needs with the
runtime's own node and npm (from npm's registry: set NPM_CONFIG_REGISTRY for a mirror), gives her
bridge a port of its own (platforms.whatsapp.extra.bridge_port), and shows a QR code to scan with
the spare phone. Linking again pairs into a folder of its own first, so a failed try keeps the old
link; it waits until she is stopped, as her running bridge has the link's keys open. Once linked it
saves, in the profile's .env, WHATSAPP_ENABLED=true, WHATSAPP_MODE=bot,
WHATSAPP_ALLOWED_USERS (the boss), WHATSAPP_DM_POLICY=allowlist and WHATSAPP_GROUP_POLICY=disabled
(strangers and groups never reach her), and the boss's number in the plugin's settings. She
greets the boss on WhatsApp once she runs. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bindkit import NEUTRAL, SETTINGS, Config, Terminal, language, make_terminal, phrase, plugin_part, runtime_path  # noqa: E402

envfile = plugin_part("envfile")

PORT_KEY = "platforms.whatsapp.extra.bridge_port"
PORTS = range(3001, 4000)                # the runtime's own range for a profile's bridge
PAIR_SECONDS = 600
PAIR_SCRIPT = Path(__file__).resolve().parent / "whatsapp_pair.mjs"
SETTINGS_ENV = (("WHATSAPP_MODE", "bot"), ("WHATSAPP_DM_POLICY", "allowlist"), ("WHATSAPP_GROUP_POLICY", "disabled"))
PASSED_ON = ("HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TMPDIR", "SYSTEMROOT")

TEXT: Dict[str, Dict[str, str]] = {
    "intro": {
        "zh-hant": "連接 WhatsApp：有事要你決定、客戶有意向、每日總結，她都在 WhatsApp 上告訴你；請示的選項有編號，回覆數字就是回答。"
                   "你也可以隨時在 WhatsApp 上找她。",
        "zh": "连接 WhatsApp：有事要你决定、客户有意向、每日总结，她都在 WhatsApp 上告诉你；请示的选项有编号，回复数字就是回答。"
              "你也可以随时在 WhatsApp 上找她。",
        "en": "Connect WhatsApp: she tells you there when something needs your decision (reply with an option's number "
              "to answer), when a buyer is interested, and how the day went. You can write to her there any time.",
    },
    "risks": {
        "zh-hant": "這是像 WhatsApp 網頁版那樣，把一個號碼連到她身上：不是 WhatsApp 的官方介面，違反 WhatsApp 的使用條款，"
                   "這個號碼可能會被 WhatsApp 封掉。\n"
                   "所以請用一個備用號碼（另一張 SIM 卡上的 WhatsApp 或 WhatsApp Business），不要用你自己的號碼。"
                   "她用那個號碼和你說話，你用自己的 WhatsApp 找她。",
        "zh": "这是像 WhatsApp 网页版那样，把一个号码连到她身上：不是 WhatsApp 的官方接口，违反 WhatsApp 的使用条款，"
              "这个号码可能会被 WhatsApp 封掉。\n"
              "所以请用一个备用号码（另一张 SIM 卡上的 WhatsApp 或 WhatsApp Business），不要用你自己的号码。"
              "她用那个号码和你说话，你用自己的 WhatsApp 找她。",
        "en": "This links a number to her the way WhatsApp Web does. It is not WhatsApp's official interface and it "
              "breaks WhatsApp's terms: WhatsApp may ban the number.\n"
              "So use a spare number (WhatsApp or WhatsApp Business on a second SIM), never your own. She talks to "
              "you from that number; you write to her from your own WhatsApp.",
    },
    "go_on": {"zh-hant": "要繼續嗎？", "zh": "要继续吗？", "en": "Go on?"},
    "spare_ok": {"zh-hant": "繼續，我用備用號碼", "zh": "继续，我用备用号码", "en": "Yes, with a spare number"},
    "not_now": {"zh-hant": "先不要", "zh": "先不要", "en": "Not now"},
    "keep_link": {
        "zh-hant": "她已經連著 WhatsApp：她用 +{hers}，你用 +{boss}。",
        "zh": "她已经连着 WhatsApp：她用 +{hers}，你用 +{boss}。",
        "en": "She is connected to WhatsApp: she writes from +{hers} to you at +{boss}.",
    },
    "linked_as": {
        "zh-hant": "這裏已經連著一個 WhatsApp 號碼：+{hers}。", "zh": "这里已经连着一个 WhatsApp 号码：+{hers}。",
        "en": "A WhatsApp number is linked here already: +{hers}.",
    },
    "keep": {"zh-hant": "保持這樣", "zh": "保持这样", "en": "Keep it"},
    "relink": {"zh-hant": "重新連接（換她的號碼）", "zh": "重新连接（换她的号码）", "en": "Link again (another number for her)"},
    "only_you": {
        "zh-hant": "先填你自己平時用的 WhatsApp 號碼，不是備用手機的：你用它找她，她只聽這個號碼的話，也只把事情發到這個號碼。",
        "zh": "先填你自己平时用的 WhatsApp 号码，不是备用手机的：你用它找她，她只听这个号码的话，也只把事情发到这个号码。",
        "en": "First the WhatsApp number you use every day, not the spare phone's: you write to her from it, and she "
              "listens only to it and sends only to it.",
    },
    "ask_number": {
        "zh-hant": "你平時用的 WhatsApp 號碼（帶 + 和國家碼，例如 +852 9123 4567）",
        "zh": "你平时用的 WhatsApp 号码（带 + 和国家码，例如 +86 139 1234 5678）",
        "en": "The WhatsApp number you use every day (with + and the country code, e.g. +44 7700 900123)",
    },
    "not_number": {
        "zh-hant": "請寫成 + 加國家碼加號碼，例如 +852 9123 4567。",
        "zh": "请写成 + 加国家码加号码，例如 +86 139 1234 5678。",
        "en": "Write it as + then the country code and the number, e.g. +44 7700 900123.",
    },
    "no_runtime": {
        "zh-hant": "找不到 agent runtime 的 WhatsApp 連接（{detail}）。",
        "zh": "找不到 agent runtime 的 WhatsApp 连接（{detail}）。",
        "en": "The agent runtime's WhatsApp bridge was not found ({detail}).",
    },
    "installing_node": {
        "zh-hant": "正在安裝 WhatsApp 連接要用的 Node.js……", "zh": "正在安装 WhatsApp 连接要用的 Node.js……",
        "en": "Installing Node.js for the WhatsApp bridge…",
    },
    "installing": {
        "zh-hant": "正在安裝 WhatsApp 連接需要的元件（第一次要幾分鐘）……",
        "zh": "正在安装 WhatsApp 连接需要的组件（第一次要几分钟）……",
        "en": "Installing what the WhatsApp bridge needs (a few minutes the first time)…",
    },
    "installed": {"zh-hant": "元件裝好了。", "zh": "组件装好了。", "en": "Installed."},
    "install_failed": {
        "zh-hant": "沒裝上（{detail}）。網絡慢的話，換一個近的 npm 鏡像再試，例如："
                   "NPM_CONFIG_REGISTRY=https://registry.npmmirror.com dealora whatsapp",
        "zh": "没装上（{detail}）。网络慢的话，换一个近的 npm 镜像再试，例如："
              "NPM_CONFIG_REGISTRY=https://registry.npmmirror.com dealora whatsapp",
        "en": "It did not install ({detail}). On a slow connection, set NPM_CONFIG_REGISTRY to a nearer npm mirror and "
              "run dealora whatsapp again.",
    },
    "scan": {
        "zh-hant": "在備用號碼的手機上打開 WhatsApp →「設定」→「已連結的裝置」→「連結裝置」，掃描下面的二維碼。（Ctrl+C 停止）",
        "zh": "在备用号码的手机上打开 WhatsApp →「设置」→「已关联的设备」→「关联设备」，扫描下面的二维码。（Ctrl+C 停止）",
        "en": "On the spare phone, open WhatsApp → Settings → Linked devices → Link a device, and scan the code below. "
              "(Ctrl+C stops.)",
    },
    "pair_failed": {
        "zh-hant": "沒有連上（{detail}）。再執行 dealora whatsapp 試一次。",
        "zh": "没有连上（{detail}）。再运行 dealora whatsapp 试一次。",
        "en": "It did not link ({detail}). Run dealora whatsapp to try again.",
    },
    "cancelled": {"zh-hant": "停下了", "zh": "停下了", "en": "stopped"},
    "running": {
        "zh-hant": "她正在用 WhatsApp。先執行 dealora stop，再執行 {command}，然後 dealora start。",
        "zh": "她正在用 WhatsApp。先运行 dealora stop，再运行 {command}，然后 dealora start。",
        "en": "She is using WhatsApp right now. Run dealora stop, then {command}, then dealora start.",
    },
    "waited": {"zh-hant": "等了 {minutes} 分鐘還沒掃碼", "zh": "等了 {minutes} 分钟还没扫码",
               "en": "no scan in {minutes} minutes"},
    "same_phone": {
        "zh-hant": "掃碼的手機是 +{number}，跟你填的「你平時用的號碼」是同一個。她要另一個號碼：再執行 dealora whatsapp，"
                   "號碼填你平時用的那個，再用備用手機掃碼。",
        "zh": "扫码的手机是 +{number}，跟你填的「你平时用的号码」是同一个。她要另一个号码：再运行 dealora whatsapp，"
              "号码填你平时用的那个，再用备用手机扫码。",
        "en": "The phone that scanned is +{number}, the number you gave as the one you use every day. She needs "
              "another: run dealora whatsapp again, give your everyday number, and scan with the spare phone.",
    },
    "log_out_own": {
        "zh-hant": "在掃碼那部手機的 WhatsApp「已連結的裝置」裏，登出這次的「Hermes Agent」。",
        "zh": "在扫码那部手机的 WhatsApp「已关联的设备」里，退出这次的「Hermes Agent」。",
        "en": "On the phone that scanned, log out this \"Hermes Agent\" in WhatsApp's Linked devices.",
    },
    "own_number": {
        "zh-hant": "+{number} 是她連著的號碼，不能也是你的。再執行 dealora whatsapp：號碼填你平時用的那個；"
                   "她連著的要是你自己的手機，就選「重新連接」，用備用手機掃碼。",
        "zh": "+{number} 是她连着的号码，不能也是你的。再运行 dealora whatsapp：号码填你平时用的那个；"
              "她连着的要是你自己的手机，就选「重新连接」，用备用手机扫码。",
        "en": "+{number} is the number she is linked to; it cannot be yours too. Run dealora whatsapp again: give "
              "the number you use every day, or, if she is linked to your own phone, choose to link again and scan "
              "with the spare phone.",
    },
    "bound": {
        "zh-hant": "WhatsApp 連好了：她用 +{hers}，你用 +{boss}。",
        "zh": "WhatsApp 连好了：她用 +{hers}，你用 +{boss}。",
        "en": "WhatsApp is connected: she writes from +{hers} to you at +{boss}.",
    },
    "greeting": {
        "zh-hant": "她開始工作後會先在 WhatsApp 上跟你打招呼；把她的號碼存進通訊錄就好找了。",
        "zh": "她开始工作后会先在 WhatsApp 上跟你打招呼；把她的号码存进通讯录就好找了。",
        "en": "Once she runs she greets you there first; save her number in your contacts to find her easily.",
    },
    "not_saved": {"zh-hant": "WhatsApp 沒有連上，甚麼也沒改。", "zh": "WhatsApp 没有连上，什么也没改。",
                  "en": "WhatsApp is not connected; nothing was changed."},
    "check_none": {"zh-hant": "還沒有連接 WhatsApp（dealora whatsapp）", "zh": "还没有连接 WhatsApp（dealora whatsapp）",
                   "en": "WhatsApp is not connected (dealora whatsapp)"},
    "check_ok": {"zh-hant": "WhatsApp：她用 +{hers}，你用 +{boss}", "zh": "WhatsApp：她用 +{hers}，你用 +{boss}",
                 "en": "WhatsApp: she writes from +{hers} to you at +{boss}"},
    "check_failed": {"zh-hant": "WhatsApp：{problems}（再執行 dealora whatsapp）",
                     "zh": "WhatsApp：{problems}（再运行 dealora whatsapp）",
                     "en": "WhatsApp: {problems} (run dealora whatsapp again)"},
    "problem.settings": {"zh-hant": "設定不全", "zh": "设置不全", "en": "its settings are incomplete"},
    "problem.unlinked": {"zh-hant": "她的號碼沒有連著", "zh": "她的号码没有连着", "en": "her number is not linked"},
    "problem.parts": {"zh-hant": "連接元件沒裝好", "zh": "连接组件没装好", "en": "the bridge's parts are not installed"},
    "removed": {"zh-hant": "WhatsApp 斷開了。", "zh": "WhatsApp 断开了。", "en": "WhatsApp is disconnected."},
    "log_out_too": {
        "zh-hant": "在備用號碼的手機上，也到 WhatsApp「已連結的裝置」裏登出「Hermes Agent」。",
        "zh": "在备用号码的手机上，也到 WhatsApp「已关联的设备」里退出「Hermes Agent」。",
        "en": "On the spare phone, also log out \"Hermes Agent\" in WhatsApp's Linked devices.",
    },
}


def say(key: str, lang: str, **values: Any) -> str:
    return phrase(TEXT, key, lang, **values)


def bare(value: Any) -> str:
    """A number or a WhatsApp id without its +, device or @domain: 85291234567."""
    return re.sub(r"[:@].*$", "", str(value or "").strip()).lstrip("+")


def parse_number(text: str) -> str:
    """The digits of a number written with + (or 00) and its country code, else ""."""
    text = text.strip()
    if text.startswith("00"):
        text = "+" + text[2:]
    if not text.startswith("+"):
        return ""
    digits = re.sub(r"[\s\-().]", "", text[1:])
    return digits if re.fullmatch(r"\d{7,15}", digits) else ""


# ---------------------------------------------------------------- the runtime's bridge

class Runtime(NamedTuple):
    """The runtime's node and npm, and the folder of its WhatsApp bridge."""

    node: str
    npm: str
    bridge: Path
    path: str             # PATH for the bridge's processes: the runtime's tools first


def _seconds(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name) or default))
    except ValueError:
        return default


def _tools(hermes: str, run: Callable[..., Any]) -> Tuple[str, Optional[str], Optional[str]]:
    """The runtime's tools on a PATH (hermes pm env), and its own node and npm among them."""
    try:
        tools = json.loads(run([hermes, "pm", "env"], cwd=NEUTRAL, capture_output=True, text=True, timeout=120).stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"hermes pm env: {exc}") from None
    own = str(tools.get("PATH") or "") if isinstance(tools, dict) else ""
    path = os.pathsep.join(part for part in (own, "/usr/bin:/bin:/usr/sbin:/sbin") if part)
    return path, shutil.which("node", path=own) if own else None, shutil.which("npm", path=own) if own else None


def find_runtime(hermes: str, home: Path, run: Callable[..., Any] = subprocess.run,
                 prepare: Optional[Callable[[], None]] = None, copy: bool = True) -> Runtime:
    """Through the runtime's own commands: its tools (with *prepare*, node and npm are installed
    through it when they are missing, as the runtime's own `hermes whatsapp` does) and its code (the
    folders its Python imports from). Raises RuntimeError saying what is missing."""
    path, node, npm = _tools(hermes, run)
    if (not node or not npm) and prepare is not None:
        prepare()
        try:
            run([hermes, "pm", "install", "node", "npm"], cwd=NEUTRAL, capture_output=True, text=True, timeout=900)
        except (OSError, subprocess.SubprocessError):
            pass
        path, node, npm = _tools(hermes, run)
    if not node or not npm:
        raise RuntimeError("no node or npm among the runtime's tools: dealora hermes pm install node npm")
    install = next((Path(folder) / "scripts" / "whatsapp-bridge" for folder in runtime_path(hermes)
                    if (Path(folder) / "scripts" / "whatsapp-bridge" / "bridge.js").is_file()), None)
    if install is None:
        raise RuntimeError("no scripts/whatsapp-bridge in the runtime")
    return Runtime(node, npm, bridge_folder(install, home, copy), path)


def bridge_folder(install: Path, home: Path, copy: bool = True) -> Path:
    """Where the bridge runs, as the runtime decides it: its own folder, or, when that is read-only
    (a Docker image), a copy in the profile, refreshed from it but for the packages installed in
    the copy. Without *copy*, where it runs now, writing nothing (for the doctor)."""
    mirror = home / "scripts" / "whatsapp-bridge"
    if not copy:
        return install if os.access(install, os.W_OK) or not mirror.exists() else mirror
    try:
        (install / ".write_test").touch()
        (install / ".write_test").unlink()
        return install
    except OSError:
        pass
    if mirror.exists():
        shutil.copytree(install, mirror, dirs_exist_ok=True, ignore=shutil.ignore_patterns("node_modules"))
    else:
        mirror.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(install, mirror)          # with any packages the image came with
    return mirror


def child_env(runtime: Runtime) -> Dict[str, str]:
    """A clean environment for npm and the bridge: none of her keys, only what they need and the
    proxy and npm settings of this terminal."""
    env = {key: os.environ[key] for key in PASSED_ON if key in os.environ}
    env.update({key: value for key, value in os.environ.items()
                if key.lower() in ("http_proxy", "https_proxy", "no_proxy", "all_proxy") or key.lower().startswith("npm_config_")})
    env["PATH"] = runtime.path
    return env


def parts_installed(bridge: Path) -> bool:
    """The bridge's packages, as its lock file wants them (the runtime's own check)."""
    try:
        wanted = json.loads((bridge / "package-lock.json").read_text(encoding="utf-8-sig"))["packages"]
        have = json.loads((bridge / "node_modules" / ".package-lock.json").read_text(encoding="utf-8-sig"))["packages"]
        for name in wanted[""]["dependencies"]:
            key = "node_modules/" + name
            if any(have.get(key, {}).get(field) != wanted[key].get(field) for field in ("version", "integrity")):
                return False
            if not (bridge / key / "package.json").is_file():
                return False
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    return True


def install_parts(runtime: Runtime, lang: str, ui: Any, run: Callable[..., Any] = subprocess.run) -> bool:
    if parts_installed(runtime.bridge):
        return True
    ui.say("  " + say("installing", lang))
    try:
        done = run([runtime.npm, "install", "--no-fund", "--no-audit", "--progress=false"], cwd=str(runtime.bridge),
                   env=child_env(runtime), capture_output=True, text=True,
                   timeout=_seconds("WHATSAPP_NPM_INSTALL_TIMEOUT", 600))
    except subprocess.TimeoutExpired as exc:
        ui.bad(say("install_failed", lang, detail=f"timed out after {int(exc.timeout)} s"))
        return False
    except KeyboardInterrupt:
        ui.say()
        ui.bad(say("install_failed", lang, detail=say("cancelled", lang)))
        return False
    except OSError as exc:
        ui.bad(say("install_failed", lang, detail=str(exc)[:200]))
        return False
    if done.returncode != 0 or not parts_installed(runtime.bridge):
        tail = " ".join((done.stderr or done.stdout or "").strip().splitlines()[-2:])[:300]
        ui.bad(say("install_failed", lang, detail=tail or f"exit {done.returncode}"))
        return False
    ui.ok(say("installed", lang))
    return True


def port_taken(port: int) -> bool:
    """Something listens on the port (the bridge binds 127.0.0.1 as this does, past TIME-WAIT)."""
    with socket.socket() as probe:
        if os.name != "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


def free_port(home: Path, taken: Callable[[int], bool] = port_taken) -> int:
    """A port of her bridge's own: the first in the runtime's range that nothing listens on and no
    other profile's bridge has claimed. (Port 3000, the runtime's default, is a favourite of other
    programs.)"""
    claimed = set()
    for record in home.parent.glob("*/platforms/whatsapp/bridge_port"):
        try:
            claimed.add(int(record.read_text(encoding="utf-8").strip()))
        except (OSError, ValueError):
            pass
    for port in PORTS:
        if port not in claimed and not taken(port):
            return port
    raise RuntimeError(f"no free port in {PORTS.start}–{PORTS.stop - 1}")


def _port(config: Any) -> Optional[int]:
    try:
        return int(config.block(PORT_KEY.rsplit(".", 1)[0]).get("bridge_port") or 0) or None
    except (TypeError, ValueError):
        return None


def bridge_running(config: Any, taken: Callable[[int], bool] = port_taken) -> bool:
    """Her bridge is up: her gateway runs it, on its port, with the link's keys open."""
    port = _port(config)
    return bool(port) and taken(port)


def session_folder(home: Path, config: Any) -> Path:
    """Where the link's keys are, as the runtime's adapter finds them: platforms.whatsapp.extra.
    session_path if set, else whatsapp/session when anything is in it (where the runtime's own
    `hermes whatsapp` pairs), else platforms/whatsapp/session (where its dashboard pairs)."""
    explicit = str(config.block(PORT_KEY.rsplit(".", 1)[0]).get("session_path") or "")
    if explicit:
        return Path(os.path.abspath(os.path.expanduser(explicit)))
    legacy = home / "whatsapp" / "session"
    try:
        if legacy.is_file() or (legacy.is_dir() and any(legacy.iterdir())):
            return legacy
    except OSError:
        return legacy                              # as the runtime does: unreadable counts as in use
    return home / "platforms" / "whatsapp" / "session"


def linked_number(session: Path) -> str:
    """Her number, once linked: the account the pairing saved, else ""."""
    try:
        creds = json.loads((session / "creds.json").read_text(encoding="utf-8-sig"))
        return bare(creds["me"]["id"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def pair(runtime: Runtime, session: Path, lang: str, ui: Any, run: Callable[..., Any] = subprocess.run,
         wait: float = PAIR_SECONDS, passkey_browser: str = "") -> bool:
    """whatsapp_pair.mjs, on the bridge's Baileys: it shows the QR code and exits once the phone has
    linked it. (With *passkey_browser*, a local Chrome or Edge answers WhatsApp's passkey check, if it
    asks, through the bridge's own passkey code.)"""
    session.mkdir(parents=True, exist_ok=True)
    os.chmod(session, 0o700)                       # the account's keys
    ui.say()
    ui.say("  " + say("scan", lang))
    ui.say()
    command = [runtime.node, str(PAIR_SCRIPT), "--bridge", str(runtime.bridge), "--session", str(session), "--lang", lang]
    if passkey_browser:
        command += ["--passkey-browser", passkey_browser]
    try:
        done = run(command, cwd=str(runtime.bridge), env=child_env(runtime), timeout=wait, umask=0o077)
    except subprocess.TimeoutExpired:
        ui.bad(say("pair_failed", lang, detail=say("waited", lang, minutes=max(1, round(wait / 60)))))
        return False
    except KeyboardInterrupt:
        ui.say()
        ui.bad(say("pair_failed", lang, detail=say("cancelled", lang)))
        return False
    except OSError as exc:
        ui.bad(say("pair_failed", lang, detail=str(exc)[:200]))
        return False
    if done.returncode != 0 or not linked_number(session):
        ui.bad(say("pair_failed", lang, detail=f"exit {done.returncode}"))
        return False
    return True


# ---------------------------------------------------------------- connecting

def current(config: Any) -> str:
    """The boss's number as saved (digits), or ""."""
    return bare(config.settings().get("whatsapp_chat") or "")


def save(home: Path, config: Any, boss: str, port: int) -> None:
    """The .env first (the step that can only fail locally), then the settings. Linking again for
    the same boss keeps whatsapp_since: no second greeting."""
    env = home / ".env"
    for key, value in (*SETTINGS_ENV, ("WHATSAPP_ALLOWED_USERS", boss), ("WHATSAPP_ENABLED", "true")):
        envfile.write_env_value(env, key, value)
    config.set(PORT_KEY, port)
    settings = config.settings()
    if bare(settings.get("whatsapp_chat") or "") != boss or not settings.get("whatsapp_since"):
        config.set(SETTINGS + "whatsapp_chat", boss)      # the runtime keeps it as a number: no +
        config.set(SETTINGS + "whatsapp_since", datetime.now(timezone.utc).isoformat(timespec="seconds"))


def bind(home: Path, config: Any, lang: str, ui: Any, hermes: str,
         runtime: Optional[Callable[[], Runtime]] = None, run: Callable[..., Any] = subprocess.run,
         free: Callable[[Path], int] = free_port, wait: float = PAIR_SECONDS,
         running: Callable[[Any], bool] = bridge_running, passkey_browser: str = "") -> bool:
    ui.say(say("intro", lang))
    ui.say()
    for line in say("risks", lang).splitlines():
        ui.warn(line)
    ui.say()
    if ui.choose(say("go_on", lang), [say("spare_ok", lang), say("not_now", lang)], 0) != 0:
        ui.say("  " + say("not_saved", lang))
        return False
    session = session_folder(home, config)
    boss, hers = current(config), linked_number(session)
    relink = True
    if hers:
        shown = say("keep_link", lang, hers=hers, boss=boss) if boss else say("linked_as", lang, hers=hers)
        relink = ui.choose(shown, [say("keep", lang), say("relink", lang)], 0) == 1
    if relink and running(config):                 # her bridge has the keys open: it would write into the new link
        ui.bad(say("running", lang, command="dealora whatsapp"))
        return False

    ui.say("  " + say("only_you", lang))
    while True:
        number = parse_number(ui.ask(say("ask_number", lang), f"+{boss}" if boss else "", edit=bool(boss)))
        if number:
            break
        ui.bad(say("not_number", lang))

    try:
        found = runtime() if runtime else find_runtime(
            hermes, home, prepare=lambda: ui.say("  " + say("installing_node", lang)))
    except (RuntimeError, OSError, shutil.Error) as exc:
        ui.bad(say("no_runtime", lang, detail=str(exc)[:200]))
        ui.say("  " + say("not_saved", lang))
        return False
    if not install_parts(found, lang, ui, run):
        ui.say("  " + say("not_saved", lang))
        return False
    try:
        port = _port(config) or free(home)
    except RuntimeError as exc:
        ui.bad(say("no_runtime", lang, detail=str(exc)))
        ui.say("  " + say("not_saved", lang))
        return False
    if relink:                                      # into a folder of its own: a failed try keeps the old link
        staged = session.with_name(session.name + "-new")
        shutil.rmtree(staged, ignore_errors=True)
        new = linked_number(staged) if pair(found, staged, lang, ui, run, wait, passkey_browser) else ""
        if not new or new == number:
            shutil.rmtree(staged, ignore_errors=True)
            if new:
                ui.bad(say("same_phone", lang, number=number))
                ui.say("  " + say("log_out_own", lang))
            ui.say("  " + say("not_saved", lang))
            return False
        shutil.rmtree(session, ignore_errors=True)
        os.replace(staged, session)
        hers = new
    elif hers == number:
        ui.bad(say("own_number", lang, number=number))
        ui.say("  " + say("not_saved", lang))
        return False
    save(home, config, number, port)
    ui.ok(say("bound", lang, hers=hers, boss=number))
    ui.say("  " + say("greeting", lang))
    return True


def check(home: Path, config: Any, lang: str, ui: Any, hermes: str = "",
          runtime: Optional[Callable[[], Runtime]] = None) -> bool:
    """For dealora doctor: what is saved fits together, her number is linked, the bridge's parts
    are there. (Whether WhatsApp still accepts the link, only the running bridge knows.)"""
    boss = current(config)
    if not boss:
        ui.warn(say("check_none", lang))
        return False
    env = envfile.read_env_file(home / ".env")
    problems = []
    allowed = {bare(item) for item in env.get("WHATSAPP_ALLOWED_USERS", "").split(",")}
    if (env.get("WHATSAPP_ENABLED", "").lower() != "true" or boss not in allowed
            or any(env.get(key, "").lower() != value for key, value in SETTINGS_ENV)):
        problems.append(say("problem.settings", lang))
    hers = linked_number(session_folder(home, config))
    if not hers:
        problems.append(say("problem.unlinked", lang))
    try:
        found = runtime() if runtime else find_runtime(hermes, home, copy=False)
        if not parts_installed(found.bridge):
            problems.append(say("problem.parts", lang))
    except (RuntimeError, OSError) as exc:
        problems.append(say("no_runtime", lang, detail=str(exc)[:120]))
    if problems:
        ui.bad(say("check_failed", lang, problems=("、" if lang.startswith("zh") else "; ").join(problems)))
        return False
    ui.ok(say("check_ok", lang, hers=hers, boss=boss))
    return True


def remove(home: Path, config: Any, lang: str, ui: Any, running: Callable[[Any], bool] = bridge_running) -> bool:
    """She stops using WhatsApp: switched off in the .env, the boss's number and the link's keys
    deleted. The phone still lists the link until it is logged out there."""
    if running(config):
        ui.bad(say("running", lang, command="dealora whatsapp --remove"))
        return False
    env = home / ".env"
    envfile.write_env_value(env, "WHATSAPP_ENABLED", "false")
    envfile.write_env_value(env, "WHATSAPP_ALLOWED_USERS", "")
    for key in ("whatsapp_chat", "whatsapp_since"):
        if key in config.settings():
            config.unset(SETTINGS + key)
    shutil.rmtree(session_folder(home, config), ignore_errors=True)
    ui.ok(say("removed", lang))
    ui.say("  " + say("log_out_too", lang))
    return True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("home", type=Path, help="the employee's profile home")
    parser.add_argument("--profile", required=True, help="the employee's profile name")
    parser.add_argument("--lang", help="zh-hant, zh or en (default: from the terminal's language)")
    parser.add_argument("--check", action="store_true", help="look at what is saved; change nothing")
    parser.add_argument("--remove", action="store_true", help="disconnect WhatsApp")
    parser.add_argument("--passkey-browser", default="", metavar="EXECUTABLE",
                        help="a local Chrome or Edge, for when WhatsApp asks the spare number for its passkey")
    args = parser.parse_args(argv)
    hermes = os.environ.get("HERMES") or ""
    if not hermes:
        print("whatsappbind: HERMES (the agent runtime's command) is not set; run it as dealora whatsapp", file=sys.stderr)
        return 2
    home, lang = args.home.expanduser(), language(args.lang)
    config = Config(hermes, args.profile)
    if args.check:
        return 0 if check(home, config, lang, Terminal(), hermes) else 1
    if args.remove:
        return 0 if remove(home, config, lang, Terminal()) else 1
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("whatsappbind: the QR code needs a terminal; run dealora whatsapp in one", file=sys.stderr)
        return 2
    try:
        return 0 if bind(home, config, lang, make_terminal(hermes), hermes, passkey_browser=args.passkey_browser) else 1
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())

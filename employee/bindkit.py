"""What the setup tools share: plugin parts loaded without the runtime, the profile's settings
through the runtime's own command, the terminal, and the three languages.

Standard library only (Python 3.9+): `dealora mail` and `dealora model` run before the agent
runtime has anything of hers loaded, and in Docker. On a terminal, the wizard's arrow keys and
colour come from the runtime's own prompt_toolkit and rich, when they can be reached
(runtime_packages); without them the same questions are asked plainly.
"""

from __future__ import annotations

import ast
import getpass
import importlib
import json
import locale
import os
import re
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from typing import Any, List, Sequence

from brand import marks

# Where the runtime's commands run from: never a project folder, whose files its tools would pick up.
# /tmp on macOS and Linux; the user's temporary folder on Windows, which has no /tmp.
NEUTRAL = "/tmp" if os.name != "nt" else tempfile.gettempdir()

REPO = Path(__file__).resolve().parent.parent
PLUGIN_DIR = REPO / "plugin" / "dealora"
SETTINGS = "plugins.entries.dealora.settings."
LANGUAGES = ("zh-hant", "zh", "en")
_PARTS = "dealora_parts"


def plugin_part(name: str) -> types.ModuleType:
    """One standard-library part of the plugin (mail, llm, envfile), loaded under a stand-in for
    the plugin package whose own __init__ never runs: importing the whole plugin needs the
    runtime. Parts may import each other (`from ..envfile import ...`)."""
    if _PARTS not in sys.modules:
        package = types.ModuleType(_PARTS)
        package.__path__ = [str(PLUGIN_DIR)]          # type: ignore[attr-defined]
        package.__package__ = _PARTS
        sys.modules[_PARTS] = package
    return importlib.import_module(f"{_PARTS}.{name}")


def language(value: Any) -> str:
    """zh-hant, zh or en: the one given, else the terminal's."""
    if value in LANGUAGES:
        return str(value)
    lang = (os.environ.get("LC_ALL") or os.environ.get("LANG") or locale.getlocale()[0] or "").lower()
    return "zh-hant" if re.match(r"zh[_-](tw|hk|mo)|zh-hant", lang) else "zh" if lang.startswith("zh") else "en"


def phrase(table: dict[str, dict[str, str]], key: str, lang: str, **values: Any) -> str:
    entry = table[key]
    return (entry.get(lang) or entry["en"]).format(**values)


def join(lang: str, *parts: str) -> str:
    """Sentences one after another: no space between Chinese ones, one between English ones."""
    return ("" if lang.startswith("zh") else " ").join(part for part in parts if part)


class Config:
    """The profile's settings, through the runtime's own command (so its file stays as it writes it)."""

    def __init__(self, hermes: str, profile: str):
        self.hermes, self.profile = hermes, profile
        self._read = {}           # section -> what `config get` printed, until the next change

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([self.hermes, "-p", self.profile, "config", *args], cwd=NEUTRAL,
                              capture_output=True, text=True, timeout=120)

    def settings(self) -> dict[str, Any]:
        """The plugin's settings as `config get` prints them: one "key: value" line each."""
        return self.block(SETTINGS.rstrip("."))

    def block(self, key: str) -> dict[str, Any]:
        """A section of the settings (model, plugins.entries.dealora.settings): its scalar
        "key: value" lines. Nested values (lists, maps) come back as ""."""
        if key not in self._read:
            done = self._run("get", key)
            found: dict[str, Any] = {}
            for line in done.stdout.splitlines() if done.returncode == 0 else []:
                match = re.match(r"^([A-Za-z_]\w*):\s*(.*)$", line)
                if match:
                    value = match.group(2).strip()
                    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                        value = value[1:-1]
                    found[match.group(1)] = value
            self._read[key] = found
        return dict(self._read[key])

    def set(self, key: str, value: Any) -> None:
        self._read.clear()
        done = self._run("set", key, str(value))
        if done.returncode != 0:
            raise RuntimeError(f"could not set {key}: {(done.stderr or done.stdout).strip()[:300]}")

    def unset(self, key: str) -> None:
        self._read.clear()
        self._run("unset", key)


def runtime_path(hermes: str) -> List[str]:
    """The folders the agent runtime's own Python imports from, its own code first, as that Python
    reports them (--print-runtime-command)."""
    try:
        command = json.loads(subprocess.run([hermes, "--print-runtime-command", "--module", "site"], cwd=NEUTRAL,
                                            capture_output=True, text=True, timeout=60).stdout)
        report = subprocess.run(command, cwd=NEUTRAL, capture_output=True, text=True, timeout=60).stdout
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return []
    folders = []
    for line in report.splitlines():
        # Each one as Python writes a string: quoted, a Windows path's backslashes doubled.
        match = re.match(r"^\s+('.+'|\".+\"),$", line)
        if match:
            try:
                folders.append(str(ast.literal_eval(match.group(1))))
            except (ValueError, SyntaxError):
                continue
    return folders


def runtime_site(hermes: str) -> List[str]:
    """The agent runtime's package folders."""
    return [folder for folder in runtime_path(hermes) if folder.endswith(("site-packages", "dist-packages"))]


def runtime_has(hermes: str, package: str) -> bool:
    """Is one of the runtime's optional packages installed (for example telegram)? Nothing is imported."""
    return any((Path(folder) / package / "__init__.py").is_file() for folder in runtime_site(hermes))


def runtime_packages(hermes: str) -> bool:
    """Put the agent runtime's own packages (prompt_toolkit, rich) within reach of this Python, when
    it is the same version: their folder, from the search path the runtime's Python reports
    (its launcher's --print-runtime-command). Nothing of the runtime is imported or changed."""
    if _have_ui():
        return True
    if not hermes:
        return False
    for folder in runtime_site(hermes):
        if same_python(folder) and folder not in sys.path:
            sys.path.append(folder)
    return _have_ui()


def same_python(folder: str) -> bool:
    """Is a package folder this Python's version? Its path says so on macOS and Linux
    (lib/python3.14/site-packages); on Windows (Lib\\site-packages) the environment's pyvenv.cfg does."""
    version = f"{sys.version_info[0]}.{sys.version_info[1]}"
    if f"python{version}" in folder:
        return True
    try:
        text = (Path(folder).parent.parent / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    found = re.search(r"^\s*version(?:_info)?\s*=\s*(\d+\.\d+)\.", text, re.M)
    return bool(found) and found.group(1) == version


def _have_ui() -> bool:
    try:
        import prompt_toolkit  # noqa: F401
        import rich  # noqa: F401
    except ImportError:
        return False
    return True


def watchable_stdin() -> bool:
    """Can the answers on stdin be waited for (as prompt_toolkit does)? macOS's kqueue refuses /dev/tty
    itself, and that is where they come from when the installer is piped from curl: there, stdin is
    opened again from the terminal's own device (/dev/ttys003), named by stdout or stderr."""
    if os.name == "nt":
        return True             # prompt_toolkit reads Windows' console itself, not through a selector
    import selectors
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(sys.stdin.fileno(), selectors.EVENT_READ)
        return True
    except (OSError, ValueError):
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            name = os.ttyname(stream.fileno())
        except (OSError, ValueError):
            continue
        if name != "/dev/tty":
            device = os.open(name, os.O_RDONLY)
            os.dup2(device, sys.stdin.fileno())
            os.close(device)
            return True
    return False


def make_terminal(hermes: str = "") -> "Terminal":
    """Arrow keys and colour on a terminal that has them within reach; plain questions otherwise."""
    if (sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb" and watchable_stdin()
            and runtime_packages(hermes)):
        try:
            return RichTerminal()
        except Exception:
            pass
    return Terminal()


class Terminal:
    """Plain questions and answers. RichTerminal puts arrow keys and colour in front of the same calls."""

    def say(self, text: str = "") -> None:
        print(text)

    def hint(self, text: str) -> None:
        """What a step is for: a quieter line under its heading."""
        print(f"  {text}")

    def step(self, number: int, total: int, title: str) -> None:
        """A heading for one step of the wizard (no numbers when *total* is 0)."""
        print(f"\n\033[1m{marks()['head']} {title}{f'  {number}/{total}' if total else ''}\033[0m")

    def card(self, title: str, rows: Sequence[tuple]) -> None:
        """A small box: a title, then (label, value) rows; a row with an empty label is a line of its own."""
        print(f"\n  \033[1m{title}\033[0m")
        width = max((_width(label) for label, _ in rows if label), default=0)
        for label, value in rows:
            print(f"    {label}{' ' * (width - _width(label))}  {value}" if label else f"    {value}")

    def ok(self, text: str) -> None:
        print(f"  \033[32m{marks()['ok']}\033[0m {text}")

    def bad(self, text: str) -> None:
        print(f"  \033[31m{marks()['bad']}\033[0m {text}")

    def warn(self, text: str) -> None:
        print(f"  \033[33m!\033[0m {text}")

    def ask(self, prompt: str, default: str = "", edit: bool = False) -> str:
        """The answer, or *default* for Enter. (*edit*: the default is the boss's own earlier
        answer, which a terminal with arrow keys offers for editing.)"""
        shown = f" [{default}]" if default else ""
        try:
            answer = input(f"  {prompt}{shown}: ").strip()
        except EOFError:
            raise SystemExit("this needs a terminal; see the options in --help for setting it up without one") from None
        return answer or default

    def secret(self, prompt: str) -> str:
        try:
            return getpass.getpass(f"  {prompt}: ").strip()
        except EOFError:
            raise SystemExit("this needs a terminal; see --help for passing the secret in the environment") from None

    def choose(self, prompt: str, options: Sequence[str], default: int = 0) -> int:
        """The index of the option picked: by number, or Enter for the default."""
        for number, option in enumerate(options, 1):
            print(f"    {number}. {option}")
        while True:
            answer = self.ask(prompt, str(default + 1))
            if answer.isdigit() and 1 <= int(answer) <= len(options):
                return int(answer) - 1
            print(f"    1–{len(options)}")


class Quiet(Terminal):
    """Says nothing: for checks whose verdict is all that is wanted."""

    def say(self, text: str = "") -> None:
        pass

    def ok(self, text: str) -> None:
        pass

    bad = warn = hint = ok

    def step(self, number: int, total: int, title: str) -> None:
        pass

    def card(self, title: str, rows: Sequence[tuple]) -> None:
        pass


def _width(text: str) -> int:
    """Columns on a terminal: Chinese characters take two."""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


# Her colours, as on the website and in the workbench (and in employee/brand.sh).
INDIGO, LAVENDER, SHADE = "#6e70f6", "#a3a5ff", "#3a3d6b"


class RichTerminal(Terminal):
    """The same calls with arrow keys, editable answers and colour: prompt_toolkit and rich.
    Questions and notes are printed by rich, wrapped at words with their indent kept; prompt_toolkit
    reads only the answer line (its own prompt line is cut, not wrapped, at the terminal's edge)."""

    def __init__(self) -> None:
        from rich.console import Console
        # prompt_toolkit asks the terminal where the cursor is. One that does not answer (some app and
        # web terminals) gets a warning and a menu whose question is drawn twice; ours need no answer.
        os.environ.setdefault("PROMPT_TOOLKIT_NO_CPR", "1")
        self.console = Console(highlight=False)

    def _print(self, text: Any, indent: int = 0) -> None:
        from rich.padding import Padding
        self.console.print(Padding(text, (0, 0, 0, indent)) if indent else text)

    def _line(self, mark: str, style: str, text: str) -> None:
        from rich.table import Table
        from rich.text import Text
        grid = Table.grid(padding=(0, 1))
        grid.add_column(no_wrap=True)
        grid.add_column(overflow="fold")     # Chinese has no spaces to wrap at: fold it, never cut it with "…"
        grid.add_row(Text(mark, style=style), Text(text))
        self._print(grid, 2)

    def say(self, text: str = "") -> None:
        from rich.text import Text
        body = text.lstrip(" ")
        self._print(Text(body), len(text) - len(body))

    def ok(self, text: str) -> None:
        self._line(marks()["ok"], "green", text)

    def bad(self, text: str) -> None:
        self._line(marks()["bad"], "red", text)

    def warn(self, text: str) -> None:
        self._line("!", "yellow", text)

    def hint(self, text: str) -> None:
        from rich.text import Text
        self._print(Text(text, style="bright_black"), 2)

    def step(self, number: int, total: int, title: str) -> None:
        """◆ the title, the count at the right, and under them a bar that fills as the steps go by."""
        from rich.table import Table
        from rich.text import Text
        self.console.print()
        head = Table.grid(expand=True, padding=0)
        head.add_column(ratio=1)
        head.add_column(justify="right", no_wrap=True)
        head.add_row(Text(f"{marks()['head']} {title}", style=f"bold {LAVENDER}"), Text(f"{number} / {total}" if total else "",
                                                                         style="bright_black"))
        self._print(head, 1)
        if total:
            width = max(10, self.console.width - 3)
            done = round(width * number / total)
            self._print(Text("━" * done, style=INDIGO) + Text("─" * (width - done), style=SHADE), 1)

    def card(self, title: str, rows: Sequence[tuple]) -> None:
        from rich import box
        from rich.panel import Panel
        from rich.table import Table
        from rich.text import Text
        grid = Table.grid(padding=(0, 2))
        grid.add_column(style="bright_black", no_wrap=True)
        grid.add_column(overflow="fold")
        for label, value in rows:
            grid.add_row(Text(label), Text(value))
        self.console.print()
        self._print(Panel(grid, title=Text(f" {title} ", style=f"bold {LAVENDER}"), title_align="left",
                          border_style=INDIGO, box=box.ROUNDED, padding=(0, 2), expand=False), 1)

    def _question(self, prompt: str) -> None:
        from rich.text import Text
        self._print(Text(prompt, style="bold"), 2)

    def ask(self, prompt: str, default: str = "", edit: bool = False) -> str:
        from prompt_toolkit import prompt as ask
        from prompt_toolkit.formatted_text import FormattedText
        self._question(prompt)
        try:
            if edit:
                answer = ask("  › ", default=default)
            else:
                answer = ask("  › ", placeholder=FormattedText([("fg:ansibrightblack", default)]) if default else None)
        except EOFError:
            raise SystemExit("this needs a terminal") from None
        return answer.strip() or ("" if edit else default)

    def secret(self, prompt: str) -> str:
        from prompt_toolkit import prompt as ask
        self._question(prompt)
        try:
            return ask("  › ", is_password=True).strip()
        except EOFError:
            raise SystemExit("this needs a terminal") from None

    def choose(self, prompt: str, options: Sequence[str], default: int = 0) -> int:
        from prompt_toolkit.filters import is_done
        from prompt_toolkit.formatted_text import FormattedText
        from prompt_toolkit.shortcuts import choice
        from prompt_toolkit.styles import Style
        # choice() indents its question by one and wraps it itself. A frame in her colour while it is
        # open; once answered, the plain list stays, the answer marked.
        style = Style.from_dict({"frame.border": INDIGO, "selected-option": f"bold {LAVENDER}",
                                 "number": "fg:ansibrightblack"})
        picked = choice(FormattedText([("bold", f" {prompt}")]), options=[(index, f" {label}") for index, label in enumerate(options)],
                        default=default, symbol="›", style=style, show_frame=~is_done)
        return int(picked)


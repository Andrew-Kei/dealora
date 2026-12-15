"""Dealora on a terminal, in Python: employee/brand.sh for Windows, where there is no bash.

The same picture as brand.sh (Dora in half-block pixels beside the DEALORA logo, her one-line
introduction, a short opening animation), a step that runs behind a spinner, and the line styles.
employee/tests/test_brand.py keeps the picture equal to brand.sh's. Without a terminal it prints plain
lines and never moves the cursor; NO_COLOR drops the colours; DEALORA_NO_ANIMATION=1 (and CI) show the
logo without moving it.

On Windows it switches the console to reading colour codes (Windows 10 and later can). A console with
a Chinese, Japanese or Korean code page draws box-drawing characters two cells wide, which breaks the
picture apart, so there (outside Windows Terminal) the logo is the word DEALORA. Standard library only.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
import unicodedata
from typing import List, Optional

AT = (0, 8, 16, 24, 32, 41, 49, 57)        # where each letter of DEALORA starts in a row of the logo
ROWS = (
    "######7 #######7 #####7 ##7      ######7 ######7  #####7 ",
    "##F==##7##F====J##F==##7##|     ##F===##7##F==##7##F==##7",
    "##|  ##|#####7  #######|##|     ##|   ##|######FJ#######|",
    "##|  ##|##F==J  ##F==##|##|     ##|   ##|##F==##7##F==##|",
    "######FJ#######7##|  ##|#######7L######FJ##|  ##|##|  ##|",
    "L=====J L======JL=J  L=JL======J L=====J L=J  L=JL=J  L=J",
)
BODY = (
    "...bbbbbbbbbb...", ".bbbhhhhhhhhbbb.", ".bhhbbbbbbbbbbb.", "bhbbbbbbbbbbbbbb",
    "bhbbbbbbbbbbbbbl", "bhbbbbbbbbbbbbbl", "bhbbbbbbbbbbbbbl", "bbbbbbbbbbbbbbbl",
    "bbbbbbbbbbbbbbbl", "bbbbbbbbbbbbbbbl", "bbbbbbbbbbbbbbbl", ".bbbbbbbbbbbbbb.",
    ".llllllllllllll.", "...llllllllll...",
)
TAGLINES = {
    "zh-hant": "你的 |AI |銷售|員工|：|找|客戶|、|寫|開發信|、|跟進|回覆|，|全天|不停|。",
    "zh": "你的 |AI |销售|员工|：|找|客户|、|写|开发信|、|跟进|回复|，|全天|不停|。",
    "en": "Your |AI |sales |employee: |finds |buyers, |writes, |follows |up.",
}
COLOURS = {   # (red, green, blue), and the nearest of 256 colours
    "b": ((110, 112, 246), 63),     # indigo: her body
    "h": ((163, 165, 255), 147),    # its light edge
    "l": ((77, 75, 208), 62),       # its shadow
    "d": ((53, 50, 146), 60),       # the logo's shadow
    "w": ((255, 255, 255), 231),    # her eyes, and a letter as it lights up
    "c": ((126, 231, 255), 117),    # cyan
}
GLYPHS = {"#": "█", "=": "═", "|": "║", "7": "╗", "F": "╔", "J": "╝", "L": "╚"}
SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
CJK_CODE_PAGES = (932, 936, 949, 950)
MARKS = {"ok": "✓", "bad": "✗", "head": "◆", "spin": SPIN}
# The marks the fonts of Windows' own console window (Consolas, NSimSun) have, where Windows
# Terminal, VS Code and every other terminal have the ones above.
PLAIN_MARKS = {"ok": "√", "bad": "×", "head": "■", "spin": "|/-\\"}


def _windows_console() -> bool:
    """Windows: let the console read colour codes. False where it cannot (before Windows 10)."""
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)              # standard output
        mode = ctypes.c_ulong()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        return bool(mode.value & ENABLE_VIRTUAL_TERMINAL_PROCESSING
                    or kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING))
    except Exception:
        return False


def _console_window() -> bool:
    """Windows' own console window (conhost), whose fonts lack ✓, ✗ and the spinner's dots."""
    return (os.name == "nt" and not os.environ.get("WT_SESSION")
            and os.environ.get("TERM_PROGRAM", "") != "vscode")


def marks(stream=None) -> dict:
    """✓, ✗, ◆ and the spinner's frames, or the plainer ones where STREAM is Windows' own console window."""
    out = stream or sys.stdout
    tty = bool(getattr(out, "isatty", lambda: False)())
    return PLAIN_MARKS if tty and _console_window() else MARKS


def _wide_boxes() -> bool:
    """Does this console draw box-drawing characters two cells wide (a CJK code page, outside Windows
    Terminal)?"""
    if os.name != "nt" or os.environ.get("WT_SESSION"):
        return False
    try:
        import ctypes
        return int(ctypes.windll.kernel32.GetConsoleOutputCP()) in CJK_CODE_PAGES
    except Exception:
        return False


class Look:
    """What this terminal can do, and her colours on it."""

    def __init__(self, stream=None):
        self.out = stream or sys.stdout
        tty = bool(getattr(self.out, "isatty", lambda: False)()) and os.environ.get("TERM", "") != "dumb"
        if tty and os.name == "nt":
            tty = _windows_console()
        self.tty = tty
        self.color = tty and not os.environ.get("NO_COLOR")
        self.true = (os.environ.get("COLORTERM", "") in ("truecolor", "24bit")
                     or os.environ.get("TERM_PROGRAM", "") in ("iTerm.app", "vscode", "WezTerm", "ghostty")
                     or (os.name == "nt" and self.color))
        self.animate = self.color and not os.environ.get("DEALORA_NO_ANIMATION") and not os.environ.get("CI")
        self.picture = not _wide_boxes()
        self.marks = marks(self.out)
        try:
            self.width = int(os.environ.get("COLUMNS") or 0) or shutil.get_terminal_size((80, 24)).columns
        except ValueError:
            self.width = 80
        self.r = self.bold = self.dim = self.accent = self.soft = self.green = self.red = self.yellow = ""
        if self.color:
            self.r, self.bold, self.dim = "\033[0m", "\033[1m", "\033[2m"
            self.accent, self.soft = self.esc(38, "h"), self.esc(38, "b")
            self.green, self.red, self.yellow = "\033[32m", "\033[31m", "\033[33m"

    def write(self, text: str) -> None:
        try:
            self.out.write(text)
        except UnicodeEncodeError:                         # a console that cannot show it
            self.out.write(text.encode("ascii", "replace").decode("ascii"))
        self.out.flush()

    def esc(self, layer: int, name: str) -> str:
        """One of her colours, as foreground (38) or background (48)."""
        (red, green, blue), n = COLOURS.get(name, COLOURS["c"])
        return f"\033[{layer};2;{red};{green};{blue}m" if self.true else f"\033[{layer};5;{n}m"

    def shade(self, col: int) -> str:
        """The logo's colour at column COL (of 57): lavender, then indigo, then cyan."""
        if self.true:
            if col < 28:
                red, green, blue = 163 - 53 * col // 28, 165 - 53 * col // 28, 255 - 9 * col // 28
            else:
                red, green, blue = (110 + 16 * (col - 28) // 28, 112 + 119 * (col - 28) // 28,
                                    246 + 9 * (col - 28) // 28)
            return f"\033[38;2;{red};{green};{blue}m"
        steps = (147, 147, 141, 105, 105, 69, 69, 75, 75, 81, 117, 117)
        return f"\033[38;5;{steps[col * 12 // 57]}m"

    # -- the picture

    def dora(self, eyes: str = "open") -> List[str]:
        """Her seven lines, with her eyes open, shut, or looking right (at the logo)."""
        rows = [list(row) for row in BODY]
        if eyes == "shut":
            for x in (4, 5, 10, 11):
                rows[7][x] = "w"
        else:
            shift = 1 if eyes == "right" else 0
            for y in range(5, 9):
                for x in (4, 5, 10, 11):
                    rows[y][x + shift] = "w"
        lines = []
        for y in range(7):
            top, bottom, line = rows[2 * y], rows[2 * y + 1], ""
            for x in range(16):
                t, b = top[x], bottom[x]
                if t == "." and b == ".":
                    line += self.r + " "
                elif t == ".":
                    line += self.r + self.esc(38, b) + "▄"
                elif b == ".":
                    line += self.r + self.esc(38, t) + "▀"
                elif t == b:
                    line += self.r + self.esc(38, t) + "█"
                else:
                    line += self.r + self.esc(38, t) + self.esc(48, b) + "▀"
            lines.append(line + self.r)
        return lines

    def letter(self, row: int, k: int, flash: bool = False) -> str:
        """Letter K of DEALORA in row ROW of the logo, in its colours or lit up white."""
        text = ""
        for x in range(AT[k], AT[k + 1]):
            ch = ROWS[row][x]
            if self.color and not flash:
                text += self.shade(x) if ch == "#" else self.esc(38, "d")
            text += GLYPHS.get(ch, " ")
        if not self.color:
            return text
        return (self.bold + self.esc(38, "w") + text + self.r) if flash else (text + self.r)

    def row(self, r: int, eyes_lines: List[str], letters: int, flash: bool, tag: List[str], typed: int) -> str:
        line = "  "
        if self.width >= 80:
            line += eyes_lines[r] + "   "
        if r < 6:
            line += "".join(self.letter(r, k, flash and k == letters - 1) for k in range(letters))
        else:
            line += self.soft + "".join(tag[:typed]) + self.r
        return line

    def logo(self, lang: str, animate: bool = False) -> None:
        """The logo, with her introduction in LANG: played once (animate) or just shown."""
        tag = TAGLINES.get(lang, TAGLINES["en"]).split("|")
        if not self.tty:
            self.write("Dealora · " + "".join(tag) + "\n")
            return
        if self.width < 60 or not self.picture:
            self.write(f"\n  {self.bold}{self.accent}DEALORA{self.r}  " + "".join(tag) + "\n\n")
            return
        self.write("\n")
        if not (animate and self.animate):
            eyes = self.dora("open")
            for r in range(7):
                self.write(self.row(r, eyes, 7, False, tag, len(tag)) + "\n")
            self.write("\n")
            return
        self.write("\033[?25l" + "\n" * 7)

        def frame(eyes: str, letters: int, flash: bool, typed: int) -> None:
            drawn = self.dora(eyes)
            self.write("\033[7A" + "".join(f"\r{self.row(r, drawn, letters, flash, tag, typed)}\033[K\n"
                                           for r in range(7)))
        try:
            frame("shut", 0, False, 0); time.sleep(0.35)
            frame("open", 0, False, 0); time.sleep(0.2)
            for k in range(1, 8):
                frame("right", k, True, 0); time.sleep(0.06)
            frame("right", 7, False, 0); time.sleep(0.3)
            frame("shut", 7, False, 0); time.sleep(0.1)
            frame("open", 7, False, 0)
            drawn = self.dora("open")
            for k in range(1, len(tag) + 1):
                self.write(f"\033[1A\r{self.row(6, drawn, 7, False, tag, k)}\033[K\n")
                time.sleep(0.03)
        finally:
            self.write("\033[?25h\n")

    # -- lines

    def head(self, text: str, step: Optional[int] = None, steps: Optional[int] = None) -> None:
        after = f"  {self.dim}{step}/{steps}{self.r}" if step is not None else ""
        self.write(f"\n  {self.bold}{self.accent}{self.marks['head']} {text}{self.r}{after}\n")

    def ok(self, text: str) -> None:
        self.write(f"  {self.green}{self.marks['ok']}{self.r} {text}\n")

    def bad(self, text: str) -> None:
        self.write(f"  {self.red}{self.marks['bad']}{self.r} {text}\n")

    def warn(self, text: str) -> None:
        self.write(f"  {self.yellow}!{self.r} {text}\n")

    def note(self, text: str) -> None:
        self.write(f"  {self.dim}{text}{self.r}\n")

    def say(self, text: str) -> None:
        self.write(f"{self.accent}→{self.r} {text}\n")

    def spin(self, label: str, hint: str = "") -> "Spinner":
        return Spinner(self, label, hint)


def clock(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


class Spinner:
    """One line that turns while the work after it runs (with HINT, such as how long it usually takes),
    until done() ends it as ✓ or ✗ with the time it took. Without a terminal: the label, once.

        with look.spin("Downloading") as line:
            ...
            line.label = "Downloaded v0.2.1"       # what the ✓ line says
    """

    def __init__(self, look: Look, label: str, hint: str = ""):
        self.look, self.label, self.hint = look, label, hint
        self.started = time.monotonic()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.finished = False

    def __enter__(self) -> "Spinner":
        if not self.look.tty:
            self.look.write(f"→ {self.label}\n")
            return self
        self.look.write("\033[?25l")
        self._thread = threading.Thread(target=self._turn, daemon=True)
        self._thread.start()
        return self

    def _turn(self) -> None:
        look, i = self.look, 0
        while not self._stop.is_set():
            spin = look.marks["spin"]
            look.write(f"\r  {look.accent}{spin[i % len(spin)]}{look.r} {self.label}  {look.dim}"
                       f"{clock(time.monotonic() - self.started)}  {self.hint}{look.r}\033[K")
            i += 1
            self._stop.wait(0.1)

    def done(self, ok: bool = True) -> None:
        if self.finished:
            return
        self.finished = True
        if self._thread is not None:
            self._stop.set()
            self._thread.join()
            look = self.look
            if ok:
                look.write(f"\r  {look.green}{look.marks['ok']}{look.r} {self.label}  {look.dim}"
                           f"{clock(time.monotonic() - self.started)}{look.r}\033[K\n")
            else:
                look.write(f"\r  {look.red}{look.marks['bad']}{look.r} {self.label}\033[K\n")
            look.write("\033[?25h")

    def __exit__(self, kind, value, trace) -> None:
        self.done(kind is None)


def width(text: str) -> int:
    """Columns TEXT takes on a terminal (Chinese characters take two)."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)

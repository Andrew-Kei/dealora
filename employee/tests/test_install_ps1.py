"""install.ps1, the installer for Windows: it says what install.sh says, and Windows PowerShell 5.1 reads it
the same in every code page. (5.1 reads a script file without a byte-order mark in the computer's own
code page, so the file is ASCII and its Chinese is written in \\u escapes.)

When install.sh's lines change, this test fails and prints the block install.ps1 should carry instead:

    python employee/tests/test_install_ps1.py > block.txt
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
REPO = HERE.parent
PS1 = REPO / "install.ps1"
SH = REPO / "install.sh"
sys.path.insert(0, str(HERE))

import brand  # noqa: E402

LANGS = ("zh", "zh-hant", "en")
# install.sh's lines Windows has no use for: the dealora command as a link, Apple's command line tools.
MAC_ONLY = {"link_taken", "clt", "clt_hint", "clt_wait", "clt_failed", "clt_broken"}

# Lines only the Windows installer has.
WINDOWS_TEXTS = {
    "unsupported": {
        "zh": "Dealora 需要 64 位的 Windows 10 或更新的版本。",
        "zh-hant": "Dealora 需要 64 位元的 Windows 10 或更新的版本。",
        "en": "Dealora needs 64-bit Windows 10 or later.",
    },
    "update_stop": {
        "zh": "她正在工作：先停下来换新版本，装完再开工。",
        "zh-hant": "她正在工作：先停下來換新版本，裝完再開工。",
        "en": "She is at work: she stops for the new version and starts again at the end.",
    },
    "too_old": {
        "zh": "Dealora %s 还不能装在 Windows 上：不指定版本再运行一次安装，就会装上最新版。",
        "zh-hant": "Dealora %s 還不能裝在 Windows 上：不指定版本再執行一次安裝，就會裝上最新版。",
        "en": "Dealora %s does not install on Windows: run the installer without a version for the latest.",
    },
    "tagline": {lang: brand.TAGLINES[lang].replace("|", "") for lang in LANGS},
}
# The language menu, before there is a language.
MENU = {"title": "选择语言 · 選擇語言 · Language", "zh": "简体中文", "zh-hant": "繁體中文", "en": "English"}


def sh_texts() -> dict:
    """install.sh's own lines (its t function), in each language."""
    src = SH.read_text(encoding="utf-8")
    start = src.index("\nt() {\n") + 1
    func = src[start:src.index("\n}\n", start) + 3].replace('printf "$text" "$@"', "printf '%s' \"$text\"")
    keys = [key for key in dict.fromkeys(re.findall(r"^      ([a-z_]+)\) text=", func, re.M)) if key not in MAC_ONLY]
    texts: dict = {}
    for lang in LANGS:
        script = f"LANG_CODE={lang}\n{func}\n" + "".join(f"t {key}; printf '\\0'\n" for key in keys)
        done = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True)
        texts[lang] = dict(zip(keys, done.stdout.split("\0")))
    return texts


def escape(text: str) -> str:
    """TEXT as an ASCII PowerShell string for [regex]::Unescape."""
    out = "".join(ch if 32 <= ord(ch) < 127 and ch != "\\" else ("\\\\" if ch == "\\" else f"\\u{ord(ch):04x}")
                  for ch in text)
    return "'" + out.replace("'", "''") + "'"


def unescape(literal: str) -> str:
    body = literal[1:-1].replace("''", "'")
    return re.sub(r"\\u([0-9a-f]{4})|\\\\", lambda m: chr(int(m.group(1), 16)) if m.group(1) else "\\", body)


def expected_block() -> str:
    texts = sh_texts()
    for key, by_lang in WINDOWS_TEXTS.items():
        for lang in LANGS:
            texts[lang][key] = by_lang[lang]
    rows = ["    # >>> texts (employee/tests/test_install_ps1.py writes this block: install.sh's lines, and Windows' own)",
            "    $Texts = @{"]
    for lang in LANGS:
        rows.append(f"        '{lang}' = @{{")
        rows += [f"            '{key}' = {escape(value)}" for key, value in texts[lang].items()]
        rows.append("        }")
    rows.append("    }")
    rows.append("    $Menu = @{ " + "; ".join(f"'{key}' = {escape(value)}" for key, value in MENU.items()) + " }")
    rows.append("    # <<< texts")
    return "\n".join(rows) + "\n"


def carried_block() -> str:
    text = PS1.read_text(encoding="ascii").replace("\r\n", "\n")
    start = text.index("    # >>> texts")
    end = text.index("    # <<< texts", start)
    return text[start:end] + "    # <<< texts\n"


def test_install_ps1_is_ascii():
    PS1.read_bytes().decode("ascii")


@pytest.mark.skipif(os.name == "nt", reason="reads install.sh with bash")
def test_install_ps1_says_what_install_sh_says():
    assert carried_block() == expected_block(), "install.ps1's texts are out of date: see this file's header"


def test_every_language_has_every_line():
    literals = re.findall(r"^            '([a-z_]+)' = ('(?:[^']|'')*')$", carried_block(), re.M)
    by_key: dict = {}
    for key, literal in literals:
        by_key.setdefault(key, []).append(unescape(literal))
    assert by_key and all(len(values) == len(LANGS) for values in by_key.values())
    assert any("你的" in value for value in by_key["tagline"])
    used = set(re.findall(r"\(T ([a-z_]+)", PS1.read_text(encoding="ascii")))
    assert used and used <= set(by_key), f"lines install.ps1 uses but does not carry: {used - set(by_key)}"


if __name__ == "__main__":
    sys.stdout.write(expected_block())

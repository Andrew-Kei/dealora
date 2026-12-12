"""The profile's .env file: read the way the agent runtime reads it, and one value written safely.

Standard library only (Python 3.9+), so the setup tools can load it without the runtime.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

__all__ = ["read_env_file", "env_line", "write_env_value"]


def read_env_file(path: Path | str) -> dict[str, str]:
    """KEY=VALUE lines of a .env file, read the way the agent runtime reads them (its own reader
    when it can be imported, else the same rules: export prefix, # comments, 'single' quotes,
    "double" quotes with \\" and \\\\ escapes)."""
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        from agent.secret_scope import load_env_file  # type: ignore
        return dict(load_env_file(path))
    except Exception:
        pass
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, value = line.partition("=")
        if sep and key.strip():
            values[key.strip()] = _env_value(_without_comment(value))
    return values


def _without_comment(value: str) -> str:
    value = value.strip()
    if value[:1] in ("'", '"'):
        quote, i = value[0], 1
        while i < len(value):
            if quote == '"' and value[i] == "\\":
                i += 2
                continue
            if value[i] == quote:
                return value[:i + 1] if value[i + 1:].lstrip().startswith("#") else value
            i += 1
        return value
    return re.split(r"\s+#", value, maxsplit=1)[0].strip()


def _env_value(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        out, i, inner = [], 0, value[1:-1]
        while i < len(inner):
            escaped = inner[i] == "\\" and inner[i + 1:i + 2] in ('"', "\\")
            out.append(inner[i + 1] if escaped else inner[i])
            i += 2 if escaped else 1
        return "".join(out)
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1]
    return value


def env_line(key: str, value: str) -> str:
    """KEY=value as the runtime reads it back unchanged: bare when that is safe, else in double
    quotes with \\ and " escaped. (No $: the runtime expands ${...} when it loads the file.)"""
    if value and re.fullmatch(r"[A-Za-z0-9._~+/=:@%^*!?,-]+", value):
        return f"{key}={value}"
    return f'{key}="' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_env_value(path: Path | str, key: str, value: str) -> None:
    """Set one KEY in a .env file, keeping every other line; the file stays readable by its owner only."""
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    pattern = re.compile(rf"^\s*(export\s+)?{re.escape(key)}\s*=")
    kept = [line for line in lines if not pattern.match(line)]
    temp = path.with_name(path.name + ".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write("\n".join([*kept, env_line(key, value)]) + "\n")
    os.chmod(temp, 0o600)
    os.replace(temp, path)

"""Run the installers' release selection offline, recording each lookup and warning in order."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def shell_command():
    bash = shutil.which("bash") if os.name != "nt" else Path(os.environ["ProgramFiles"]) / "Git/bin/bash.exe"
    if not bash or not Path(bash).is_file():
        pytest.skip("needs bash")
    text = (REPO / "install.sh").read_text(encoding="utf-8")
    start = text.index("resolve_latest_release() {")
    end = text.index('  label="$(t getting)"', start)
    # Descriptor 3 keeps the trace out of the command substitutions that capture curl's output.
    stubs = r'''
set -euo pipefail
exec 3>&1
here=""
DEALORA_HOME=.
GITHUB_REPO=Leonxu6/dealora
VERSION="$PIN"
t() { echo "$1"; }
dl_warn() { echo "$1" >&3; }
curl() {
  case "$*" in
    *https://api.github.com/repos/Leonxu6/dealora/releases/latest*)
      echo api >&3
      [ -n "$API_TAG" ] || return 22
      printf '{"tag_name":"%s"}' "$API_TAG" ;;
    *https://github.com/Leonxu6/dealora/releases/latest*)
      echo redirect >&3
      printf '%s' "$LOCATION" ;;
    *) echo unexpected >&3; return 1 ;;
  esac
}
'''
    return [bash, "-c", stubs + text[start:end] + 'fi\necho "$VERSION"\n']


def powershell_command():
    shell = shutil.which("powershell.exe" if os.name == "nt" else "pwsh")
    if not shell:
        pytest.skip("needs PowerShell")
    text = (REPO / "install.ps1").read_text(encoding="ascii")
    start = text.index("$Version = if ($Opts.Version)")
    end = text.index("$fresh = -not (Test-Path", start)
    block = text[start:end]
    create = '[System.Net.HttpWebRequest]::Create("https://github.com/$GithubRepo/releases/latest")'
    assert block.count(create) == 1
    stubs = r'''
$ErrorActionPreference = 'Stop'
$GithubRepo = 'Leonxu6/dealora'
$Opts = @{ Version = $env:PIN }
function T($key) { $key }
function Warn($text) { $text }
function New-Request {
    [Console]::WriteLine('redirect')
    $request = [pscustomobject]@{ Timeout = 0; AllowAutoRedirect = $true }
    $request | Add-Member ScriptMethod GetResponse {
        if ($this.AllowAutoRedirect) { throw 'redirect was followed' }
        $response = [pscustomobject]@{ Headers = @{ Location = $env:LOCATION } }
        $response | Add-Member ScriptMethod Close {}
        $response
    }
    $request
}
function Invoke-RestMethod {
    [Console]::WriteLine('api')
    if (-not $env:API_TAG) { throw 'rate limited' }
    @{ tag_name = $env:API_TAG }
}
'''
    script = stubs + block.replace(create, "(New-Request)") + "\n$Version"
    return [shell, "-NoProfile", "-NonInteractive", "-Command", script]


@pytest.mark.parametrize("command", [shell_command, powershell_command], ids=["bash", "powershell"])
@pytest.mark.parametrize("redirect, api, pin, expected", [
    ("tag/v2", "v1", "", ["redirect", "v2"]),
    ("latest", "v1", "", ["redirect", "api", "v1"]),
    ("latest", "", "", ["redirect", "api", "version_main", "main"]),
    ("tag/v2", "v1", "v0", ["v0"]),
], ids=["redirect", "api-fallback", "warn-on-main", "pinned"])
def test_release_selection(tmp_path, command, redirect, api, pin, expected):
    env = dict(os.environ, LOCATION="https://github.com/Leonxu6/dealora/releases/" + redirect,
               API_TAG=api, PIN=pin, DEALORA_ARCHIVE="", DEALORA_VERSION="")
    done = subprocess.run(command(), env=env, cwd=tmp_path, capture_output=True, text=True, timeout=20)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == expected

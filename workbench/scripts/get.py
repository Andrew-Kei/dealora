#!/usr/bin/env python3
"""Put the workbench (the boss's web app) in workbench/dist, where `dealora start` serves it from:
workbench/scripts/get.sh, for Windows.

    python workbench/scripts/get.py

When this checkout is a release's (DEALORA_VERSION, which install.ps1 sets, or a git tag with nothing
under workbench/ changed since), that release's prebuilt bundle is downloaded. A bundle already in
place is kept when it is the same release's, or was supplied with DEALORA_WORKBENCH_TARBALL (a path or
a URL of a bundle to use instead). Windows does not build the workbench from source: for a checkout
between releases, build it on macOS or Linux (workbench/scripts/build.sh) and pass the bundle in
DEALORA_WORKBENCH_TARBALL. Standard library only.
"""

from __future__ import annotations

import http.client
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # <repo>/workbench
REPO = HERE.parent
OUT = HERE / "dist"
NEW = HERE / ".dist-new"
STAMP = HERE / ".dist-version"     # where the bundle in dist came from: a release tag, or "bundle <path or URL>"
GITHUB_REPO = "Leonxu6/dealora"


def say(text: str) -> None:
    print(f"→ {text}", flush=True)


def git(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return subprocess.CompletedProcess(args, 1, "", str(exc))


def this_release() -> str:
    """The release whose bundle is this checkout's workbench, or ""."""
    release = os.environ.get("DEALORA_VERSION", "").strip()
    if not release:
        tag = git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*").stdout.strip()
        if tag and git("diff", "--quiet", tag, "--", "workbench").returncode == 0:
            release = tag
    return "" if release == "main" else release


# HTTP answers worth trying again: GitHub now and then turns a download away (429: too many requests from
# a shared address), or a server in between is briefly unwell.
AGAIN = {408, 429, 500, 502, 503, 504}


def download(url: str, to: Path, tries: int = 5) -> None:
    """URL into the file TO. A refused or dropped download is tried again, 5, 10, 20 and 40 seconds apart;
    an answer that will not change (404, say) is not."""
    delay = 5
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=120) as response, open(to, "wb") as out:
                shutil.copyfileobj(response, out)
            return
        except urllib.error.HTTPError as exc:
            if exc.code not in AGAIN or attempt == tries:
                raise
        except (OSError, http.client.HTTPException):    # no connection, a timeout, a transfer cut short
            if attempt == tries:
                raise
        say(f"the download did not go through: trying again in {delay} seconds")
        time.sleep(delay)
        delay *= 2


def unpack(source: str, into: Path) -> None:
    """A .tar.gz bundle, from a path or a URL, into INTO (nothing outside it)."""
    with tempfile.TemporaryDirectory() as scratch:
        archive = Path(source)
        if not archive.is_file():
            archive = Path(scratch) / "bundle.tar.gz"
            download(source, archive)
        with tarfile.open(archive, "r:gz") as bundle:
            if hasattr(tarfile, "data_filter"):
                bundle.extractall(into, filter="data")
            else:                                        # Python before 3.12: check every name
                root = into.resolve()
                for member in bundle.getmembers():
                    if not (into / member.name).resolve().is_relative_to(root) or member.issym() or member.islnk():
                        raise ValueError(f"unsafe path in the bundle: {member.name}")
                bundle.extractall(into)


def main() -> int:
    if len(sys.argv) > 1:
        print(__doc__)
        return 0 if sys.argv[1] in ("-h", "--help") else 2
    release = this_release()
    try:
        have = STAMP.read_text(encoding="utf-8").strip()
    except OSError:
        have = ""
    tarball = os.environ.get("DEALORA_WORKBENCH_TARBALL", "").strip()
    if not tarball:
        if (OUT / "index.html").is_file():
            if release and have == release:
                say(f"workbench: in place ({have})")
                return 0
            if not release and have.startswith("bundle "):
                say(f"workbench: in place ({have[len('bundle '):]})")
                return 0
        if release:
            tarball = f"https://github.com/{GITHUB_REPO}/releases/download/{release}/dealora-workbench-{release}.tar.gz"
    if not tarball:
        print("this checkout is not a release, and Windows does not build the workbench: build it on macOS or "
              "Linux (workbench/scripts/build.sh) and set DEALORA_WORKBENCH_TARBALL to the bundle", file=sys.stderr)
        return 1
    say(f"downloading the workbench{f' of {release}' if release else ''}")
    shutil.rmtree(NEW, ignore_errors=True)
    NEW.mkdir(parents=True)
    try:
        unpack(tarball, NEW)
    except Exception as exc:                            # a failed download or a broken bundle
        print(f"no workbench bundle at {tarball}: {exc}", file=sys.stderr)
    if not (NEW / "index.html").is_file():
        shutil.rmtree(NEW, ignore_errors=True)
        print(f"no workbench bundle at {tarball}", file=sys.stderr)
        return 1
    shutil.rmtree(OUT, ignore_errors=True)
    NEW.rename(OUT)
    STAMP.write_text((release if release else f"bundle {tarball}") + "\n", encoding="utf-8")
    say(f"workbench: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

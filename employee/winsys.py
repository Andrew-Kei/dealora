"""What Dealora needs from Windows itself, in one place: processes without a console window, whether a
process is alive, the proxy the computer is set to use, the user's PATH, and folder links.

Imported on every system (the tests run on macOS and Linux too); the Windows calls are made only on
Windows. Standard library only.
"""

from __future__ import annotations

import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Union

WINDOWS = os.name == "nt"

# Process creation flags (winbase.h).
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def hidden() -> int:
    """creationflags for a child that must not open a console window (0 elsewhere)."""
    return CREATE_NO_WINDOW if WINDOWS else 0


def spawn_detached(command: Union[List[str], str], cwd: str, env: Dict[str, str]) -> int:
    """Start COMMAND in the background, on its own: no window, not stopped with this console or this
    process. On Windows it also leaves the job object a terminal may put its children in (when the
    job allows it). Returns its process id."""
    kwargs: dict = dict(cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, close_fds=True)
    if not WINDOWS:
        return subprocess.Popen(command, start_new_session=True, **kwargs).pid
    flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    try:
        return subprocess.Popen(command, creationflags=flags | CREATE_BREAKAWAY_FROM_JOB, **kwargs).pid
    except OSError:
        return subprocess.Popen(command, creationflags=flags, **kwargs).pid


def process_image(pid: int) -> Optional[str]:
    """The program a live process runs (its full path on Windows), or None when no such process lives.
    On macOS and Linux: "" for a live process (the name is not looked up)."""
    if pid <= 0:
        return None
    if not WINDOWS:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return None
        except PermissionError:
            return ""
        return ""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    PROCESS_QUERY_LIMITED_INFORMATION, STILL_ACTIVE = 0x1000, 259
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != STILL_ACTIVE:
            return None
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return buffer.value
        return ""
    finally:
        kernel32.CloseHandle(handle)


def alive(pid: int, *names: str) -> bool:
    """Is process PID alive, and (on Windows, when NAMES are given) running a program whose file name
    contains one of them? A process id the system gave to someone else since does not count."""
    image = process_image(pid)
    if image is None:
        return False
    if not names or not WINDOWS or not image:
        return True
    base = Path(image).name.lower()
    return any(name.lower() in base for name in names)


def kill_tree(pid: int) -> None:
    """Stop a process and every process it started, at once."""
    if pid <= 0:
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=CREATE_NO_WINDOW)
        return
    import signal
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass


def keep_awake() -> None:
    """While this process lives, the computer does not go to sleep by itself (Windows only; on a Mac
    the runner uses caffeinate)."""
    if not WINDOWS:
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    except Exception:
        pass


def system_proxy() -> str:
    """The proxy this computer is set to use for the web, as http://host:port, or "" for none: an
    HTTPS_PROXY variable, else (on Windows) the system proxy setting that Clash, v2rayN and the like
    switch on. The runtime finds a Mac's system proxy by itself, but not Windows'."""
    try:
        proxies = urllib.request.getproxies()
    except Exception:
        return ""
    proxy = (proxies.get("https") or proxies.get("http") or "").strip()
    if proxy and "://" not in proxy:
        proxy = "http://" + proxy
    return proxy if proxy.split("://", 1)[0].lower() in ("http", "https") else ""


def with_proxy(env: Dict[str, str]) -> Dict[str, str]:
    """ENV with the computer's proxy as HTTPS_PROXY and HTTP_PROXY (unless one is set already), and
    this computer's own addresses kept off any proxy (the workbench, the runtime's local servers)."""
    env = dict(env)
    names = ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")
    if not any(env.get(name) for name in names):
        proxy = system_proxy()
        if proxy:
            env["HTTPS_PROXY"] = env["HTTP_PROXY"] = proxy
    given = [part.strip() for part in (env.get("NO_PROXY") or env.get("no_proxy") or "").split(",") if part.strip()]
    env["NO_PROXY"] = env["no_proxy"] = ",".join(given + [host for host in LOCAL_HOSTS if host not in given])
    return env


# ------------------------------------------------------------------ the user's PATH

def _user_path_key(write: bool = False):
    import winreg
    access = winreg.KEY_READ | (winreg.KEY_SET_VALUE if write else 0)
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, access)


def user_path() -> List[str]:
    """The folders on this user's own PATH (Windows only; [] elsewhere)."""
    if not WINDOWS:
        return []
    import winreg
    try:
        with _user_path_key() as key:
            value, _ = winreg.QueryValueEx(key, "Path")
    except OSError:
        return []
    return [part for part in str(value).split(";") if part]


def set_user_path(folders: List[str]) -> None:
    """Write this user's PATH (folders such as %USERPROFILE%\\bin kept as they are written) and tell
    running programs, so that windows opened from now on have it."""
    import winreg
    value = ";".join(folders)
    with _user_path_key(write=True) as key:
        kind = winreg.REG_EXPAND_SZ if "%" in value else winreg.REG_SZ
        winreg.SetValueEx(key, "Path", 0, kind, value)
    announce_environment()


def announce_environment() -> None:
    """Tell running programs (Explorer above all) that the user's environment changed: a window opened
    from the Start menu afterwards gets the new PATH."""
    if not WINDOWS:
        return
    import ctypes
    HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x001A, 0x0002
    result = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment",
                                             SMTO_ABORTIFHUNG, 3000, ctypes.byref(result))


def _same_folder(a: str, b: str) -> bool:
    return os.path.normcase(os.path.expandvars(a).rstrip("\\/")) == os.path.normcase(os.path.expandvars(b).rstrip("\\/"))


def add_to_user_path(folder: str) -> bool:
    """Put FOLDER first on this user's PATH. False when it was there already."""
    folders = user_path()
    if any(_same_folder(part, folder) for part in folders):
        return False
    set_user_path([folder, *folders])
    return True


def remove_from_user_path(folder: str) -> bool:
    folders = user_path()
    kept = [part for part in folders if not _same_folder(part, folder)]
    if kept == folders:
        return False
    set_user_path(kept)
    return True


# ------------------------------------------------------------------ links between folders

def is_link(path: Path) -> bool:
    """A symbolic link, or (on Windows) a junction: any reparse point, which every Python reports."""
    path = Path(path)
    if path.is_symlink():
        return True
    if not WINDOWS:
        return False
    import stat
    try:
        return bool(getattr(os.lstat(path), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return False


def link_target(path: Path) -> Optional[Path]:
    """Where a link (or junction) points, resolved; None when PATH is not one."""
    if not is_link(path):
        return None
    try:
        return Path(os.path.realpath(path))
    except OSError:
        return None


def unlink(path: Path) -> None:
    """Remove a link or junction itself, never what it points at."""
    path = Path(path)
    try:
        path.unlink()
    except (IsADirectoryError, PermissionError):
        os.rmdir(path)                  # a junction (or a directory link) on Windows


def link_folder(target: Path, link: Path) -> str:
    """Make LINK point at the folder TARGET: a symbolic link, or on Windows a junction (which needs no
    administrator rights). Where neither can be made (a FAT drive), a copy. Returns how: "link",
    "junction" or "copy"."""
    target, link = Path(target), Path(link)
    link.parent.mkdir(parents=True, exist_ok=True)
    if is_link(link):
        unlink(link)
    elif link.is_dir():
        import shutil
        shutil.rmtree(link)
    elif link.exists():
        link.unlink()
    if not WINDOWS:
        link.symlink_to(target, target_is_directory=True)
        return "link"
    try:
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        return "junction"
    except (ImportError, OSError, AttributeError):
        pass
    import shutil
    shutil.copytree(target, link, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "tests"))
    return "copy"


def open_url(url: str) -> bool:
    """Open URL in the default browser."""
    try:
        if WINDOWS:
            os.startfile(url)  # type: ignore[attr-defined]
            return True
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False

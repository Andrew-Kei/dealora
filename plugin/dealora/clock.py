"""The employee's clock: one time zone for everything Dealora stores and shows.

Every timestamp in the business database is written in the employee's own time zone, as ISO-8601
with its offset. The records then read naturally to her and to the boss ("09:30" means 09:30
where the company is), and the SQL can compare and range them as plain text.

The zone is Hermes's own ``timezone`` setting, which ``dealora setup`` fills in from the company
profile; without one, the computer's zone. The plugin records it in the database (meta
``timezone``), so the scripts, which run outside Hermes, keep the same
clock; when the setting changes, the stored timestamps are re-stamped into the new zone
(``Store.set_zone``) so that text comparisons stay true.

``TZ`` is a stand-in tzinfo that forwards to the zone in use, so modules import it once
(``datetime.now(TZ)``) and the zone can still be chosen when the plugin starts. One zone per
process: a gateway serves one Dealora employee.

Standard library only.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

# How Dora's prompts name some zones; any other zone is called by its IANA name.
LABELS = {
    "Asia/Hong_Kong": "香港时间",
    "Asia/Macau": "澳门时间",
    "Asia/Shanghai": "北京时间",
    "Asia/Taipei": "台北时间",
    "Asia/Singapore": "新加坡时间",
    "Asia/Kuala_Lumpur": "吉隆坡时间",
    "Asia/Tokyo": "东京时间",
    "Asia/Seoul": "首尔时间",
    "Asia/Dubai": "迪拜时间",
    "Europe/London": "伦敦时间",
    "Europe/Berlin": "柏林时间",
    "Europe/Paris": "巴黎时间",
    "America/New_York": "纽约时间",
    "America/Chicago": "芝加哥时间",
    "America/Los_Angeles": "洛杉矶时间",
    "Australia/Sydney": "悉尼时间",
    "UTC": "UTC 时间",
}


class _EmployeeZone(tzinfo):
    """Forwards to the zone in use. ZoneInfo.fromutc insists on being the datetime's own tzinfo,
    so the conversion borrows it for a moment and hands the result back under this name."""

    def __init__(self) -> None:
        self.zone = ZoneInfo("UTC")

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        return self.zone.utcoffset(dt)

    def dst(self, dt: datetime | None) -> timedelta | None:
        return self.zone.dst(dt)

    def tzname(self, dt: datetime | None) -> str | None:
        return self.zone.tzname(dt)

    def fromutc(self, dt: datetime) -> datetime:
        return self.zone.fromutc(dt.replace(tzinfo=self.zone)).replace(tzinfo=self)

    def __repr__(self) -> str:
        return f"<employee time zone {self.zone.key}>"


TZ = _EmployeeZone()


def valid(name: str | None) -> bool:
    try:
        ZoneInfo(str(name or "").strip())
        return bool(str(name or "").strip())
    except Exception:
        return False


# Windows names its zones itself ("China Standard Time"): the IANA zone each stands for, as the
# Unicode CLDR maps them (windowsZones.xml, territory 001), for the places her customers most likely are,
# by the zone's current name (newer Linux systems drop the old aliases, such as Asia/Calcutta).
WINDOWS_ZONES = {
    "China Standard Time": "Asia/Shanghai",
    "Taipei Standard Time": "Asia/Taipei",
    "Singapore Standard Time": "Asia/Singapore",
    "Tokyo Standard Time": "Asia/Tokyo",
    "Korea Standard Time": "Asia/Seoul",
    "SE Asia Standard Time": "Asia/Bangkok",
    "India Standard Time": "Asia/Kolkata",
    "Arabian Standard Time": "Asia/Dubai",
    "West Asia Standard Time": "Asia/Tashkent",
    "W. Australia Standard Time": "Australia/Perth",
    "AUS Eastern Standard Time": "Australia/Sydney",
    "E. Australia Standard Time": "Australia/Brisbane",
    "New Zealand Standard Time": "Pacific/Auckland",
    "GMT Standard Time": "Europe/London",
    "W. Europe Standard Time": "Europe/Berlin",
    "Romance Standard Time": "Europe/Paris",
    "Central Europe Standard Time": "Europe/Budapest",
    "Central European Standard Time": "Europe/Warsaw",
    "E. Europe Standard Time": "Europe/Chisinau",
    "FLE Standard Time": "Europe/Kyiv",
    "GTB Standard Time": "Europe/Bucharest",
    "Russian Standard Time": "Europe/Moscow",
    "Turkey Standard Time": "Europe/Istanbul",
    "Israel Standard Time": "Asia/Jerusalem",
    "South Africa Standard Time": "Africa/Johannesburg",
    "Eastern Standard Time": "America/New_York",
    "Central Standard Time": "America/Chicago",
    "Mountain Standard Time": "America/Denver",
    "US Mountain Standard Time": "America/Phoenix",
    "Pacific Standard Time": "America/Los_Angeles",
    "Alaskan Standard Time": "America/Anchorage",
    "Hawaiian Standard Time": "Pacific/Honolulu",
    "Central Standard Time (Mexico)": "America/Mexico_City",
    "E. South America Standard Time": "America/Sao_Paulo",
    "SA Pacific Standard Time": "America/Bogota",
    "Argentina Standard Time": "America/Argentina/Buenos_Aires",
    "UTC": "UTC",
}


def windows_zone() -> str | None:
    """The IANA zone for the zone Windows is set to, or None (not Windows, or a zone not listed)."""
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation") as key:
            name = str(winreg.QueryValueEx(key, "TimeZoneKeyName")[0]).strip("\x00 ")
    except OSError:
        return None
    return WINDOWS_ZONES.get(name)


def system_zone() -> str:
    """The computer's IANA zone: $TZ, the /etc/localtime link, /etc/timezone, Windows' own setting,
    else UTC."""
    env = os.environ.get("TZ", "").lstrip(":").strip()
    if valid(env):
        return env
    found = windows_zone()
    if found and valid(found):
        return found
    try:
        match = re.search(r"zoneinfo[^/]*/(.+)$", os.path.realpath("/etc/localtime"))
        if match and valid(match.group(1)):
            return match.group(1)
    except OSError:
        pass
    try:
        name = Path("/etc/timezone").read_text(encoding="utf-8").strip()
        if valid(name):
            return name
    except OSError:
        pass
    return "UTC"


def use(name: str | None = None) -> str:
    """Put the clock on *name* (an IANA zone; empty means the computer's). Returns the zone in use.
    An unknown name raises ValueError and leaves the clock as it was."""
    key = str(name or "").strip() or system_zone()
    if not valid(key):
        raise ValueError(f"unknown time zone {key!r}")
    TZ.zone = ZoneInfo(key)
    return key


def zone() -> str:
    return TZ.zone.key


def label(key: str | None = None) -> str:
    """The zone as Dora's prompts name it: 「香港时间」, or 「当地时间（Europe/Madrid）」."""
    key = key or zone()
    return LABELS.get(key, f"当地时间（{key}）")


def now() -> datetime:
    return datetime.now(TZ)

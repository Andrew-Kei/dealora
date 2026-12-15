"""The employee's clock: one zone for every stored and shown time, chosen when the plugin starts."""

from datetime import datetime, timedelta, timezone

import pytest

from dealora import clock
from dealora.clock import TZ
from dealora.store import Store, parse_iso, restamp


@pytest.fixture
def zone():
    """Run a test on another clock and put the suite's Hong Kong clock back afterwards."""
    yield clock.use
    clock.use("Asia/Hong_Kong")


def test_the_clock_follows_the_zone_it_is_put_on(zone):
    instant = datetime(2026, 7, 1, 4, 0, tzinfo=timezone.utc)
    zone("Asia/Hong_Kong")
    assert instant.astimezone(TZ).isoformat() == "2026-07-01T12:00:00+08:00"
    zone("America/New_York")
    assert instant.astimezone(TZ).isoformat() == "2026-07-01T00:00:00-04:00"
    assert datetime(2026, 12, 1, 9, 0, tzinfo=TZ).isoformat() == "2026-12-01T09:00:00-05:00"   # winter time
    assert clock.now().utcoffset() in (timedelta(hours=-4), timedelta(hours=-5))


def test_a_time_without_an_offset_is_read_as_local_time(zone):
    zone("Asia/Singapore")
    assert parse_iso("2026-12-04T09:30").isoformat() == "2026-12-04T09:30:00+08:00"
    zone("Europe/London")
    assert parse_iso("2026-12-04T09:30").isoformat() == "2026-12-04T09:30:00+00:00"


def test_labels_name_the_zone_for_the_prompts(zone):
    assert clock.label("Asia/Hong_Kong") == "香港时间"
    assert clock.label("Europe/Madrid") == "当地时间（Europe/Madrid）"
    zone("Asia/Singapore")
    assert clock.label() == "新加坡时间"


def test_an_unknown_zone_is_refused_and_the_clock_stays(zone):
    zone("Asia/Tokyo")
    with pytest.raises(ValueError):
        clock.use("Mars/Olympus_Mons")
    assert clock.zone() == "Asia/Tokyo"
    assert clock.use("") == clock.system_zone()


def test_restamp_keeps_the_instant_and_the_precision(zone):
    zone("Europe/London")
    assert restamp("2026-12-04T09:30:00+08:00") == "2026-12-04T01:30:00+00:00"
    assert restamp("2026-12-04T09:30+08:00") == "2026-12-04T01:30+00:00"
    assert restamp("2026-12-04T09:30:00.250000+08:00") == "2026-12-04T01:30:00.250000+00:00"


def test_changing_the_zone_restamps_the_records_so_text_comparison_stays_true(tmp_path, zone):
    zone("Asia/Hong_Kong")
    store = Store(tmp_path / "dealora.db")
    assert store.set_zone("Asia/Hong_Kong") == "Asia/Hong_Kong"
    company = store.add_company("Acme Ltd")
    # due 09:00 Hong Kong = 01:00 London, booked before the boss moves the company's clock
    store.agenda_add("Follow up", "2026-12-07T09:00:00+08:00", company_id=company["id"])

    assert store.set_zone("Europe/London") == "Europe/London"
    assert store.meta_get("timezone") == "Europe/London"
    reminder = store.agenda_list()[0]
    assert reminder["due_at"] == "2026-12-07T01:00:00+00:00"
    # 02:00 London is after the reminder: as text too, which is how the SQL compares
    assert store.agenda_counts("2026-12-07T02:00:00+00:00", "2026-12-07T23:59:59+00:00")["overdue"] == 1
    assert store.agenda_counts("2026-12-07T00:30:00+00:00", "2026-12-07T23:59:59+00:00")["overdue"] == 0
    assert store.get_company(company["id"])["created_at"].endswith("+00:00")


def test_other_processes_follow_the_recorded_zone(tmp_path, zone):
    zone("Asia/Hong_Kong")
    Store(tmp_path / "dealora.db").set_zone("Asia/Singapore")
    zone("UTC")                                  # a fresh process (a script) starts on another clock
    assert Store(tmp_path / "dealora.db").use_recorded_zone() == "Asia/Singapore"
    assert clock.zone() == "Asia/Singapore"


class _Registry:
    """winreg's two calls windows_zone makes, answering with one zone name."""
    HKEY_LOCAL_MACHINE = "HKLM"

    def __init__(self, name):
        self.name = name

    def OpenKey(self, root, path):
        assert path == r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation"
        registry = self

        class Key:
            def __enter__(self):
                return registry

            def __exit__(self, *exc):
                return False
        return Key()

    def QueryValueEx(self, key, name):
        return self.name, 1


@pytest.mark.parametrize("windows, zone_name", [("China Standard Time", "Asia/Shanghai"),
                                                ("Taipei Standard Time\x00", "Asia/Taipei"),
                                                ("Pacific Standard Time", "America/Los_Angeles"),
                                                ("Somewhere Standard Time", None)])
def test_on_windows_the_computers_zone_comes_from_its_own_setting(monkeypatch, windows, zone_name):
    import sys
    monkeypatch.setitem(sys.modules, "winreg", _Registry(windows))
    monkeypatch.setattr(clock.os, "name", "nt")
    monkeypatch.delenv("TZ", raising=False)
    assert clock.windows_zone() == zone_name
    if zone_name:
        assert clock.system_zone() == zone_name


def test_every_windows_zone_named_is_a_real_zone():
    assert [name for name in clock.WINDOWS_ZONES.values() if not clock.valid(name)] == []

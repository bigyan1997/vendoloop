from datetime import UTC, date, datetime, time, timedelta

import pytest

from common import time as sydney_time
from common.time import sydney_datetime, sydney_today, to_sydney


def test_sydney_today_is_a_day_ahead_of_utc_in_the_evening_utc(monkeypatch):
    # 30/06/2026 3:00 pm UTC is 01/07/2026 1:00 am in Sydney (AEST, +10).
    monkeypatch.setattr(
        sydney_time.timezone, "now", lambda: datetime(2026, 6, 30, 15, 0, tzinfo=UTC)
    )
    assert sydney_today() == date(2026, 7, 1)


def test_summer_times_use_daylight_saving_offset():
    assert sydney_datetime(date(2026, 1, 15), time(14, 0)).utcoffset() == timedelta(hours=11)


def test_winter_times_use_standard_offset():
    assert sydney_datetime(date(2026, 6, 15), time(14, 0)).utcoffset() == timedelta(hours=10)


def test_offsets_on_daylight_saving_change_days():
    # Daylight saving ends 05/04/2026 and starts 04/10/2026 (first Sundays, at 3 am / 2 am).
    assert sydney_datetime(date(2026, 4, 5), time(9, 0)).utcoffset() == timedelta(hours=10)
    assert sydney_datetime(date(2026, 10, 4), time(9, 0)).utcoffset() == timedelta(hours=11)


def test_to_sydney_rejects_naive_datetimes():
    with pytest.raises(ValueError):
        to_sydney(datetime(2026, 1, 1, 9, 0))

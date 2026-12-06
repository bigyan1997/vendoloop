"""Sydney time helpers.

The database stores UTC. Business rules (cutoffs, delivery days, "today") use Sydney time,
so always go through these helpers instead of calling datetime.now() or date.today().
"""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.utils import timezone

SYDNEY = ZoneInfo("Australia/Sydney")


def sydney_now() -> datetime:
    return timezone.now().astimezone(SYDNEY)


def sydney_today() -> date:
    """Today's date in Sydney. Between 10/11 am UTC and midnight UTC this is a day ahead of UTC."""
    return sydney_now().date()


def to_sydney(value: datetime) -> datetime:
    if timezone.is_naive(value):
        raise ValueError("Expected a timezone-aware datetime.")
    return value.astimezone(SYDNEY)


def sydney_datetime(day: date, at: time) -> datetime:
    """A wall-clock time on a Sydney date, e.g. a cutoff of 2 pm on 04/10/2026.

    Daylight saving is handled by zoneinfo. On the October change day, times between
    2:00 and 3:00 am don't exist; they resolve to the same instant one hour later.
    """
    return datetime.combine(day, at, tzinfo=SYDNEY)

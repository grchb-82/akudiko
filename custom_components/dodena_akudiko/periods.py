"""Points in time as a language model names them."""
from datetime import date, datetime, timedelta

from homeassistant.util import dt as dt_util

from .policy import Denied

NOW = {"now", "jetzt"}
DAYS = {"today": 0, "heute": 0, "yesterday": -1, "gestern": -1, "vorgestern": -2, "tomorrow": 1, "morgen": 1, "übermorgen": 2}


class InvalidPeriod(Denied):
    """The model can correct this by itself; nothing was refused."""


def named_day(value: str) -> date | None:
    """Day without a time, as a date or as a word."""
    text = value.strip().casefold()
    if text in DAYS:
        return dt_util.now().date() + timedelta(days=DAYS[text])
    return dt_util.parse_date(text)


def local_time(value: str, *, end: bool = False) -> datetime:
    """Local time; a day without a time begins at midnight, as an end it is included completely."""
    if value.strip().casefold() in NOW:
        return dt_util.now()
    if (day := named_day(value)) is not None:
        return dt_util.start_of_local_day(day + timedelta(days=1 if end else 0))
    if (result := dt_util.parse_datetime(value.strip())) is None:
        raise InvalidPeriod("invalid period")
    return result if result.tzinfo else result.replace(tzinfo=dt_util.get_default_time_zone())

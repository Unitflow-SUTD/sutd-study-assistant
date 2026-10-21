"""Pure timing for serial session observations; never accesses school services."""

from datetime import datetime, time, timedelta, timezone


UTC = timezone.utc
SINGAPORE = timezone(timedelta(hours=8))
_LABELS = ("idle_1h", "idle_4h", "overnight", "idle_24h")
_MINIMUM_SECONDS = (3600, 14400, 28800, 86400)


def _as_utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("Expected a timezone-aware datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("A timezone is required; local time is never inferred")
    return value.astimezone(UTC)


def parse_utc(text: str) -> datetime:
    """Parse an offset-bearing ISO timestamp and normalise it to UTC."""
    return _as_utc(datetime.fromisoformat(text))


def utc_now() -> datetime:
    return datetime.now(UTC)


def make_trial(index: int, started_at: datetime) -> dict | None:
    """Plan one idle interval; index 4 marks the end of the series.

    Overnight ends at 09:00 Singapore time on the next local calendar date.
    Its eight-hour minimum is an acceptance floor, not its exact duration.
    """
    if type(index) is not int:
        raise TypeError("Trial index must be an integer")
    if not 0 <= index <= len(_LABELS):
        raise ValueError("Trial index must be between 0 and 4")
    started = _as_utc(started_at)
    if index == len(_LABELS):
        return None

    minimum = _MINIMUM_SECONDS[index]
    if index == 2:
        next_date = started.astimezone(SINGAPORE).date() + timedelta(days=1)
        due = datetime.combine(next_date, time(9), SINGAPORE).astimezone(UTC)
    else:
        due = started + timedelta(seconds=minimum)

    return {
        "index": index,
        "label": _LABELS[index],
        "startedAt": started.isoformat(),
        "dueAt": due.isoformat(),
        "minimumSeconds": minimum,
        "condition": "MODULE_AND_BROWSER_CLOSED",
    }


def is_due(trial: dict, now: datetime) -> bool:
    return _as_utc(now) >= parse_utc(trial["dueAt"])


def elapsed_seconds(trial: dict, now: datetime) -> float:
    return (_as_utc(now) - parse_utc(trial["startedAt"])).total_seconds()

"""Reading and checking cron expressions."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from itertools import islice
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from croniter import CroniterBadCronError, CroniterBadDateError, croniter

from .responses import bad_request

MACROS = {
    "@hourly": "0 * * * *",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@weekly": "0 0 * * 0",
    "@monthly": "0 0 1 * *",
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
}

_ZONES = available_timezones() | {"UTC"}

# How far ahead to look for the shortest gap between runs.
_LOOK_RUNS = 1000
_LOOK_DAYS = 400


def normalize(expression: str) -> str:
    """The expression with single spaces and macros written out. Raises a
    400 error naming what's wrong."""
    expression = " ".join(expression.split())
    expression = MACROS.get(expression.lower(), expression)
    if expression.startswith("@"):
        raise bad_request(f'"{expression}" isn\'t a schedule this service runs.')
    if len(expression.split(" ")) != 5:
        raise bad_request(
            "A schedule needs 5 fields: minute, hour, day of the month, month and day of the week, "
            "such as */15 * * * *."
        )
    if not croniter.is_valid(expression):
        raise bad_request(f'"{expression}" isn\'t a valid cron expression.')
    return expression


def zone(name: str) -> ZoneInfo:
    if name not in _ZONES:
        raise bad_request(f'"{name}" isn\'t a time zone. Use a name such as UTC or Asia/Kolkata.')
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        raise bad_request(f'"{name}" isn\'t a time zone.') from None


def _runs(expression: str, tz: ZoneInfo, start: datetime) -> Iterator[datetime]:
    """Every run from `start` on, in UTC.

    When clocks go back, an hour happens twice. Like standard cron, a job
    that runs every hour (* in the hour field) runs in both, and any other
    job runs only the first time, so a daily 1:30 doesn't run twice.
    """
    every_hour = expression.split()[1] == "*"
    runs = croniter(expression, start.astimezone(tz))
    while True:
        run = runs.get_next(datetime).astimezone(UTC)
        if every_hour or not run.astimezone(tz).fold:
            yield run


def next_runs(expression: str, timezone: str, count: int, after: datetime | None = None) -> list[datetime]:
    """The next runs after `after` (now by default), in UTC."""
    tz = zone(timezone)
    try:
        return list(islice(_runs(expression, tz, after or datetime.now(UTC)), count))
    except CroniterBadDateError:
        # Such as 0 0 30 2 *: the 30th of February never comes.
        raise bad_request(f'"{expression}" never runs.') from None
    except CroniterBadCronError:
        raise bad_request(f'"{expression}" isn\'t a valid cron expression.') from None


def next_run(expression: str, timezone: str) -> datetime:
    return next_runs(expression, timezone, 1)[0]


def shortest_gap(expression: str, timezone: str) -> timedelta:
    """The shortest time between two runs, over the next year or 1,000 runs."""
    tz = zone(timezone)
    start = datetime.now(UTC)
    end = start + timedelta(days=_LOOK_DAYS)
    try:
        # In UTC, so a clock change can't hide a short gap.
        runs = _runs(expression, tz, start)
        previous = next(runs)
        gap = timedelta(days=_LOOK_DAYS)
        for _ in range(_LOOK_RUNS):
            current = next(runs)
            gap = min(gap, current - previous)
            if current > end or gap <= timedelta(minutes=1):
                break
            previous = current
        return gap
    except CroniterBadDateError:
        raise bad_request(f'"{expression}" never runs.') from None


def check_interval(expression: str, timezone: str, min_minutes: int) -> None:
    gap = shortest_gap(expression, timezone)
    if gap < timedelta(minutes=min_minutes):
        unit = "minute" if min_minutes == 1 else f"{min_minutes} minutes"
        raise bad_request(f"On your plan a Cron Job can run at most once every {unit}.")

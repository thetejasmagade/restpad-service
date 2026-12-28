from datetime import UTC, datetime, timedelta

import pytest

from app import schedule
from app.responses import RequestError


@pytest.mark.parametrize(
    ("expression", "gap"),
    [
        ("*/15 * * * *", timedelta(minutes=15)),
        ("0,10 * * * *", timedelta(minutes=10)),
        ("0 9 * * 1-5", timedelta(days=1)),
        ("0 0 1 * *", timedelta(days=28)),
        ("* * * * *", timedelta(minutes=1)),
    ],
)
def test_shortest_gap(expression, gap):
    assert schedule.shortest_gap(expression, "UTC") == gap


def test_a_clock_change_cannot_hide_a_short_gap():
    # 1:30 and 2:30 local can be 1 hour apart in UTC, never less than the schedule allows.
    assert schedule.shortest_gap("30 * * * *", "Europe/London") <= timedelta(hours=1)


def test_unknown_time_zones_are_refused():
    with pytest.raises(RequestError):
        schedule.zone("Nowhere/Town")


def _local(expression, timezone, after, count):
    tz = schedule.zone(timezone)
    runs = schedule.next_runs(expression, timezone, count, after=datetime.fromisoformat(after))
    return [run.astimezone(tz).strftime("%m-%d %H:%M %Z") for run in runs]


def test_runs_at_local_time_in_half_hour_zones():
    assert _local("0 9 * * *", "Asia/Kolkata", "2026-12-25T00:00:00+00:00", 2) == ["12-25 09:00 IST", "12-26 09:00 IST"]
    runs = schedule.next_runs("0 9 * * *", "Asia/Kolkata", 1, after=datetime.fromisoformat("2026-12-25T00:00:00+00:00"))
    assert runs[0] == datetime(2026, 12, 25, 3, 30, tzinfo=UTC)
    assert _local("0 9 * * *", "Asia/Kathmandu", "2026-12-25T00:00:00+00:00", 1) == ["12-25 09:00 +0545"]


def test_old_zone_names_still_work():
    after = "2026-12-25T00:00:00+00:00"
    assert _local("0 9 * * *", "Asia/Calcutta", after, 1) == _local("0 9 * * *", "Asia/Kolkata", after, 1)


def test_keeps_local_time_when_clocks_go_forward():
    # New York, 14 March 2027: 2:00 becomes 3:00.
    after = "2027-03-13T12:00:00+00:00"
    assert _local("0 9 * * *", "America/New_York", after, 2) == ["03-13 09:00 EST", "03-14 09:00 EDT"]
    # 2:30 doesn't exist that night, so it runs as soon as the clock passes it.
    assert _local("30 2 * * *", "America/New_York", after, 2) == ["03-14 03:00 EDT", "03-15 02:30 EDT"]


def test_a_set_hour_runs_once_when_clocks_go_back():
    # New York, 7 November 2027: 1:00 to 1:59 happens twice.
    assert _local("30 1 * * *", "America/New_York", "2027-11-06T12:00:00+00:00", 2) == [
        "11-07 01:30 EDT",
        "11-08 01:30 EST",
    ]
    assert _local("30 1 * * *", "Europe/London", "2027-10-30T12:00:00+00:00", 2) == [
        "10-31 01:30 BST",
        "11-01 01:30 GMT",
    ]


def test_every_hour_jobs_run_through_a_repeated_hour():
    assert _local("*/15 * * * *", "America/New_York", "2027-11-07T05:40:00+00:00", 3) == [
        "11-07 01:45 EDT",
        "11-07 01:00 EST",
        "11-07 01:15 EST",
    ]

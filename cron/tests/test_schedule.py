from datetime import timedelta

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

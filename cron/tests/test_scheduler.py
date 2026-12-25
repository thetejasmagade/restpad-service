from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app import runner, runs, scheduler

from .conftest import DATABASE_URL, JOB


@pytest.fixture
def pool(db):
    with ConnectionPool(DATABASE_URL, min_size=1, max_size=4, kwargs={"row_factory": dict_row}) as pool:
        yield pool


def make_job(client, person, **changes):
    return client.post("/api/v1/jobs", json={**JOB, **changes}, headers=person.headers).json()["data"]


def due(db, job_id, ago=timedelta(seconds=5)):
    at = datetime.now(UTC) - ago
    db.execute("UPDATE cron.jobs SET next_run_at = %s WHERE id = %s", (at, job_id))
    return at


def answered(status=200, error=None):
    calls = []

    def call(url, method, headers, body):
        calls.append((url, method, headers, body))
        return runner.Outcome(status, status is not None and 200 <= status < 300, 42, error, "pong")

    return call, calls


def test_a_due_job_runs_once_and_moves_on(client, db, pool, person):
    job = make_job(client, person, method="POST", headers={"X-A": "1"}, body="hi")
    other = make_job(client, person, name="Not due yet")
    was_due = due(db, job["id"])

    call, calls = answered()
    with ThreadPoolExecutor(2) as workers:
        assert scheduler.tick(pool, workers, call) == 1
        assert scheduler.tick(pool, workers, call) == 0
    assert calls == [(JOB["url"], "POST", {"X-A": "1"}, "hi")]

    after = db.execute("SELECT next_run_at FROM cron.jobs WHERE id = %s", (job["id"],)).fetchone()[0]
    assert after > datetime.now(UTC) and after.minute % 15 == 0

    [run] = db.execute("SELECT * FROM cron.runs").fetchall()
    assert run[1] == job["id"]
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        [shown] = runs.for_job(conn, job["id"], 10)
    assert shown["trigger"] == "schedule" and shown["ok"] is True and shown["status_code"] == 200
    assert datetime.fromisoformat(shown["scheduled_for"]) == was_due
    assert shown["finished_at"] is not None and shown["late"] is False
    assert (
        other["next_run_at"]
        == db.execute("SELECT next_run_at FROM cron.jobs WHERE id = %s", (other["id"],)).fetchone()[0].isoformat()
    )


def test_paused_jobs_dont_run(client, db, pool, person):
    job = make_job(client, person, enabled=False)
    db.execute("UPDATE cron.jobs SET next_run_at = now() - interval '1 minute' WHERE id = %s", (job["id"],))
    call, calls = answered()
    with ThreadPoolExecutor(1) as workers:
        assert scheduler.tick(pool, workers, call) == 0
    assert calls == []


def test_missed_runs_run_once_marked_late(client, db, pool, person):
    job = make_job(client, person)
    due(db, job["id"], ago=timedelta(hours=3))  # 12 runs missed while asleep
    call, calls = answered()
    with ThreadPoolExecutor(1) as workers:
        scheduler.tick(pool, workers, call)
        scheduler.tick(pool, workers, call)
    assert len(calls) == 1
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        [run] = runs.for_job(conn, job["id"], 10)
    assert run["late"] is True


def test_two_schedulers_never_claim_the_same_job(client, db, pool, person):
    job = make_job(client, person)
    due(db, job["id"])
    with (
        psycopg.connect(DATABASE_URL, row_factory=dict_row) as first,
        psycopg.connect(DATABASE_URL, row_factory=dict_row) as second,
    ):
        first.execute("BEGIN")
        first.execute("SELECT id FROM cron.jobs WHERE id = %s FOR UPDATE", (job["id"],))
        assert scheduler.claim_due(second) == []  # skipped, not waited for
        first.execute("ROLLBACK")
        assert [claimed["id"] for claimed in scheduler.claim_due(second)] == [job["id"]]


def test_a_failed_call_is_recorded(client, db, pool, person):
    job = make_job(client, person)
    due(db, job["id"])
    call, _ = answered(status=None, error="No answer within 10 seconds.")
    with ThreadPoolExecutor(1) as workers:
        scheduler.tick(pool, workers, call)
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        [run] = runs.for_job(conn, job["id"], 10)
    assert (run["ok"], run["status_code"], run["error"]) == (False, None, "No answer within 10 seconds.")


def test_a_crash_in_the_runner_is_recorded_not_lost(client, db, pool, person):
    job = make_job(client, person)
    due(db, job["id"])

    def broken(*args):
        raise ValueError("boom")

    with ThreadPoolExecutor(1) as workers:
        scheduler.tick(pool, workers, broken)
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        [run] = runs.for_job(conn, job["id"], 10)
    assert run["ok"] is False and run["finished_at"] is not None
    assert run["error"] == "Something went wrong in RestPad while calling."


def test_only_the_newest_100_runs_are_kept(client, db, pool, person):
    job = make_job(client, person)
    db.execute(
        """INSERT INTO cron.runs (job_id, trigger, scheduled_for, started_at, finished_at, ok)
           SELECT %s, 'schedule', t, t, t, true
           FROM generate_series(now() - interval '200 hours', now() - interval '1 hour', interval '1 hour') AS t""",
        (job["id"],),
    )
    due(db, job["id"])
    call, _ = answered()
    with ThreadPoolExecutor(1) as workers:
        scheduler.tick(pool, workers, call)
    count, oldest = db.execute(
        "SELECT count(*), min(started_at) FROM cron.runs WHERE job_id = %s", (job["id"],)
    ).fetchone()
    assert count == runs.KEEP_PER_JOB
    assert oldest > datetime.now(UTC) - timedelta(hours=100)


def test_runs_cut_off_by_a_restart_are_closed(client, db, person):
    job = make_job(client, person)
    db.execute(
        """INSERT INTO cron.runs (job_id, trigger, scheduled_for, started_at)
           VALUES (%s, 'schedule', %s, %s), (%s, 'schedule', now(), now())""",
        (job["id"], datetime.now(UTC) - timedelta(minutes=10), datetime.now(UTC) - timedelta(minutes=10), job["id"]),
    )
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        assert runs.recover_stuck(conn) == 1
    errors = [row[0] for row in db.execute("SELECT error FROM cron.runs ORDER BY started_at").fetchall()]
    assert errors == ["The service restarted during this call.", None]

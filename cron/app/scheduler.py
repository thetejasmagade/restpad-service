"""Runs the Cron Jobs that are due.

The schedule lives in the database, not in memory: every few seconds the loop
claims the enabled jobs whose next_run_at has passed, moves each next_run_at
on, and records a run, all in one transaction. FOR UPDATE SKIP LOCKED means
two copies of the service never claim the same job. Runs missed while the
service was asleep aren't made up one by one: a job that's due runs once,
marked late, and its next run is the next one from now.
"""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from psycopg import Connection
from psycopg_pool import ConnectionPool

from . import runner, runs, schedule
from .responses import RequestError

log = logging.getLogger("restpad.cron.scheduler")

TICK_SECONDS = 15
CLAIM_AT_ONCE = 20
WORKERS = 8

Call = Callable[..., runner.Outcome]


def claim_due(conn: Connection, now: datetime | None = None, limit: int = CLAIM_AT_ONCE) -> list[dict[str, Any]]:
    """The due jobs, each with the id of the run just started for it. Commits."""
    now = now or datetime.now(UTC)
    claimed = []
    with conn.transaction():
        due = conn.execute(
            """SELECT id, url, method, headers, body, schedule, timezone, next_run_at FROM cron.jobs
               WHERE enabled AND next_run_at <= %s
               ORDER BY next_run_at
               LIMIT %s
               FOR UPDATE SKIP LOCKED""",
            (now, limit),
        ).fetchall()
        for job in due:
            try:
                following = schedule.next_runs(job["schedule"], job["timezone"], 1, after=now)[0]
            except RequestError:
                # Saved before a rule changed and now never runs: pause it rather than loop.
                conn.execute("UPDATE cron.jobs SET enabled = false, next_run_at = NULL WHERE id = %s", (job["id"],))
                continue
            conn.execute("UPDATE cron.jobs SET next_run_at = %s WHERE id = %s", (following, job["id"]))
            run_id = runs.start(conn, job["id"], "schedule", job["next_run_at"])
            claimed.append({**job, "run_id": run_id})
    return claimed


def execute(pool: ConnectionPool, job: dict[str, Any], call: Call = runner.call) -> None:
    """Makes the call and records how it went."""
    try:
        outcome = call(job["url"], job["method"], job["headers"], job["body"])
    except Exception:
        log.exception("Cron Job %s failed in the runner", job["id"])
        outcome = runner.Outcome(None, False, 0, "Something went wrong in RestPad while calling.", None)
    with pool.connection() as conn:
        runs.finish(conn, job["run_id"], outcome)
        runs.prune(conn, job["id"])


def tick(pool: ConnectionPool, workers: ThreadPoolExecutor, call: Call = runner.call) -> int:
    """Claims and runs what's due, waiting for the calls. Returns how many ran."""
    with pool.connection() as conn:
        claimed = claim_due(conn)
    for future in [workers.submit(execute, pool, job, call) for job in claimed]:
        future.result()
    return len(claimed)


class Scheduler:
    """A background thread that ticks until stopped."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool
        self._stop = threading.Event()
        self._workers = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="cron-run")
        self._thread = threading.Thread(target=self._loop, name="cron-scheduler", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=30)
        self._workers.shutdown(wait=True, cancel_futures=True)

    def _loop(self) -> None:
        try:
            with self._pool.connection() as conn:
                if stuck := runs.recover_stuck(conn):
                    log.warning("Closed %d runs a restart cut off", stuck)
        except Exception:
            log.exception("Couldn't close the runs a restart cut off")
        while not self._stop.is_set():
            try:
                # Keep going while there's more due than one claim takes.
                while tick(self._pool, self._workers) == CLAIM_AT_ONCE and not self._stop.is_set():
                    pass
            except Exception:
                log.exception("A scheduler tick failed; trying again in %d seconds", TICK_SECONDS)
            self._stop.wait(TICK_SECONDS)

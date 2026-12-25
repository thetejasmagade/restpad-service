"""The run history: one row per call a Cron Job made."""

from datetime import datetime, timedelta
from typing import Any

from psycopg import Connection

from .runner import Outcome

KEEP_PER_JOB = 100
# A scheduled run that starts more than this after its time is marked late,
# such as after the free instance slept.
LATE_AFTER = timedelta(minutes=1)
# A call takes at most about 15 seconds, so a run unfinished for this long
# was cut off by a restart.
STUCK_AFTER = timedelta(minutes=2)

_COLUMNS = "id, job_id, trigger, scheduled_for, started_at, finished_at, status_code, ok, duration_ms, error, response"


def start(conn: Connection, job_id: str, trigger: str, scheduled_for: datetime) -> int:
    row = conn.execute(
        "INSERT INTO cron.runs (job_id, trigger, scheduled_for) VALUES (%s, %s, %s) RETURNING id",
        (job_id, trigger, scheduled_for),
    ).fetchone()
    return row["id"]


def finish(conn: Connection, run_id: int, outcome: Outcome) -> dict[str, Any]:
    row = conn.execute(
        f"""UPDATE cron.runs
            SET finished_at = now(), status_code = %s, ok = %s, duration_ms = %s, error = %s, response = %s
            WHERE id = %s
            RETURNING {_COLUMNS}""",
        (outcome.status_code, outcome.ok, outcome.duration_ms, outcome.error, outcome.response, run_id),
    ).fetchone()
    return row


def prune(conn: Connection, job_id: str) -> None:
    """Deletes all but the newest KEEP_PER_JOB runs of this job."""
    conn.execute(
        """DELETE FROM cron.runs
           WHERE job_id = %s AND id NOT IN (
               SELECT id FROM cron.runs WHERE job_id = %s ORDER BY started_at DESC, id DESC LIMIT %s
           )""",
        (job_id, job_id, KEEP_PER_JOB),
    )


def recover_stuck(conn: Connection) -> int:
    """Closes runs a restart cut off, so they don't look like they're still going."""
    return conn.execute(
        """UPDATE cron.runs
           SET finished_at = now(), ok = false, error = 'The service restarted during this call.'
           WHERE finished_at IS NULL AND started_at < now() - %s""",
        (STUCK_AFTER,),
    ).rowcount


def for_job(conn: Connection, job_id: str, limit: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM cron.runs WHERE job_id = %s ORDER BY started_at DESC, id DESC LIMIT %s",
        (job_id, limit),
    ).fetchall()
    return [public(row) for row in rows]


def last_of(conn: Connection, job_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Each job's newest run, for the job list."""
    if not job_ids:
        return {}
    rows = conn.execute(
        f"""SELECT DISTINCT ON (job_id) {_COLUMNS} FROM cron.runs
            WHERE job_id = ANY(%s) ORDER BY job_id, started_at DESC, id DESC""",
        (job_ids,),
    ).fetchall()
    return {row["job_id"]: public(row) for row in rows}


def last_manual_start(conn: Connection, job_id: str) -> datetime | None:
    row = conn.execute(
        "SELECT max(started_at) AS at FROM cron.runs WHERE job_id = %s AND trigger = 'manual'", (job_id,)
    ).fetchone()
    return row["at"]


def public(row: dict[str, Any]) -> dict[str, Any]:
    run = dict(row)
    run["late"] = run["trigger"] == "schedule" and run["started_at"] - run["scheduled_for"] > LATE_AFTER
    for key in ("scheduled_for", "started_at", "finished_at"):
        if run[key] is not None:
            run[key] = run[key].isoformat()
    return run

"""Creating, reading, changing and deleting Cron Jobs."""

import secrets
import string
from typing import Any

from psycopg import Connection, errors
from psycopg.types.json import Jsonb

from . import plans, requests, runs, schedule
from .models import JobCreate, JobUpdate
from .responses import RequestError, bad_request, not_found

_ID_ALPHABET = string.digits + string.ascii_lowercase
ID_LENGTH = 10

_COLUMNS = "id, name, url, method, headers, body, schedule, timezone, enabled, next_run_at, created_at, updated_at"


def new_id() -> str:
    return "".join(secrets.choice(_ID_ALPHABET) for _ in range(ID_LENGTH))


def _public(row: dict[str, Any]) -> dict[str, Any]:
    """A job as the API shows it to its owner."""
    job = dict(row)
    for key in ("next_run_at", "created_at", "updated_at"):
        if job[key] is not None:
            job[key] = job[key].isoformat()
    return job


def _clean(name: str, url: str, method: str, headers: dict[str, str], body: str | None, expression: str, tz: str):
    name = name.strip()
    if not name:
        raise bad_request("A Cron Job needs a name.")
    return (
        name,
        requests.check_url(url),
        method,
        requests.check_headers(headers),
        requests.check_body(method, body),
        schedule.normalize(expression),
        schedule.zone(tz).key,
    )


def with_last_run(conn: Connection, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Adds each job's newest run, or None before its first."""
    last = runs.last_of(conn, [job["id"] for job in jobs])
    return [{**job, "last_run": last.get(job["id"])} for job in jobs]


def list_jobs(conn: Connection, user_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM cron.jobs WHERE user_id = %s ORDER BY created_at, id", (user_id,)
    ).fetchall()
    return with_last_run(conn, [_public(row) for row in rows])


def get_job(conn: Connection, user_id: str, job_id: str, *, lock: bool = False) -> dict[str, Any]:
    query = f"SELECT {_COLUMNS} FROM cron.jobs WHERE id = %s AND user_id = %s"
    row = conn.execute(query + (" FOR UPDATE" if lock else ""), (job_id, user_id)).fetchone()
    if row is None:
        raise not_found()
    return row


def create_job(conn: Connection, user_id: str, job: JobCreate) -> dict[str, Any]:
    limits = plans.limits_of(conn, user_id)
    name, url, method, headers, body, expression, tz = _clean(
        job.name, job.url, job.method, job.headers, job.body, job.schedule, job.timezone
    )
    schedule.check_interval(expression, tz, limits.min_interval_minutes)
    next_run_at = schedule.next_run(expression, tz) if job.enabled else None

    # One at a time per person, so two requests at once can't pass the limit.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"cron-jobs:{user_id}",))
    count = conn.execute("SELECT count(*) AS n FROM cron.jobs WHERE user_id = %s", (user_id,)).fetchone()["n"]
    if count >= limits.jobs:
        noun = "Cron Job" if limits.jobs == 1 else "Cron Jobs"
        raise RequestError(403, f"Your plan allows {limits.jobs} {noun}. Delete one to add another.")

    for _ in range(5):
        try:
            with conn.transaction():
                row = conn.execute(
                    f"""INSERT INTO cron.jobs
                            (id, user_id, name, url, method, headers, body, schedule, timezone, enabled, next_run_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING {_COLUMNS}""",
                    (
                        new_id(),
                        user_id,
                        name,
                        url,
                        method,
                        Jsonb(headers),
                        body,
                        expression,
                        tz,
                        job.enabled,
                        next_run_at,
                    ),
                ).fetchone()
            return {**_public(row), "last_run": None}
        except errors.UniqueViolation:
            continue  # the id was taken: try another
    raise RuntimeError("Couldn't find a free Cron Job id.")


def update_job(conn: Connection, user_id: str, job_id: str, patch: JobUpdate) -> dict[str, Any]:
    current = get_job(conn, user_id, job_id, lock=True)
    changes = patch.model_dump(exclude_unset=True)
    for key in ("name", "url", "method", "headers", "schedule", "timezone", "enabled"):
        if key in changes and changes[key] is None:
            raise bad_request(f'"{key}" can\'t be empty.')
    merged = {**current, **changes}

    name, url, method, headers, body, expression, tz = _clean(
        merged["name"],
        merged["url"],
        merged["method"],
        merged["headers"],
        merged["body"],
        merged["schedule"],
        merged["timezone"],
    )
    timing_changed = expression != current["schedule"] or tz != current["timezone"]
    if timing_changed:
        limits = plans.limits_of(conn, user_id)
        schedule.check_interval(expression, tz, limits.min_interval_minutes)

    next_run_at = current["next_run_at"]
    if not merged["enabled"]:
        next_run_at = None
    elif timing_changed or not current["enabled"] or next_run_at is None:
        next_run_at = schedule.next_run(expression, tz)

    row = conn.execute(
        f"""UPDATE cron.jobs
            SET name = %s, url = %s, method = %s, headers = %s, body = %s, schedule = %s,
                timezone = %s, enabled = %s, next_run_at = %s, updated_at = now()
            WHERE id = %s AND user_id = %s
            RETURNING {_COLUMNS}""",
        (name, url, method, Jsonb(headers), body, expression, tz, merged["enabled"], next_run_at, job_id, user_id),
    ).fetchone()
    return with_last_run(conn, [_public(row)])[0]


def delete_job(conn: Connection, user_id: str, job_id: str) -> None:
    deleted = conn.execute("DELETE FROM cron.jobs WHERE id = %s AND user_id = %s", (job_id, user_id)).rowcount
    if deleted == 0:
        raise not_found()


def public(conn: Connection, row: dict[str, Any]) -> dict[str, Any]:
    return with_last_run(conn, [_public(row)])[0]

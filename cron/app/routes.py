"""The API under /api/v1. Every route needs a signed-in person, and only ever
sees that person's Cron Jobs."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from psycopg import Connection

from . import jobs, plans, runner, runs, schedule
from .auth import CurrentUser
from .db import connection
from .models import JobCreate, JobUpdate
from .responses import RequestError, success

router = APIRouter(prefix="/api/v1")
Conn = Annotated[Connection, Depends(connection)]


@router.get("/limits")
def get_limits(user: CurrentUser, conn: Conn) -> dict[str, Any]:
    """What the person's plan allows, and how many Cron Jobs they have."""
    limits = plans.limits_of(conn, user.id)
    used = conn.execute("SELECT count(*) AS n FROM cron.jobs WHERE user_id = %s", (user.id,)).fetchone()["n"]
    return success(
        {"plan": limits.plan, "jobs": limits.jobs, "min_interval_minutes": limits.min_interval_minutes, "used": used}
    )


@router.get("/schedule")
def preview_schedule(user: CurrentUser, expression: str, timezone: str = "UTC") -> dict[str, Any]:
    """The next 3 runs of a schedule, for the form to show before saving."""
    expression = schedule.normalize(expression)
    runs = schedule.next_runs(expression, schedule.zone(timezone).key, 3)
    return success({"schedule": expression, "next_runs": [run.isoformat() for run in runs]})


@router.get("/jobs")
def list_jobs(user: CurrentUser, conn: Conn) -> dict[str, Any]:
    return success(jobs.list_jobs(conn, user.id))


@router.post("/jobs", status_code=201)
def create_job(job: JobCreate, user: CurrentUser, conn: Conn) -> dict[str, Any]:
    return success(jobs.create_job(conn, user.id, job))


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: CurrentUser, conn: Conn) -> dict[str, Any]:
    return success(jobs.public(conn, jobs.get_job(conn, user.id, job_id)))


@router.patch("/jobs/{job_id}")
def update_job(job_id: str, patch: JobUpdate, user: CurrentUser, conn: Conn) -> dict[str, Any]:
    return success(jobs.update_job(conn, user.id, job_id, patch))


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str, user: CurrentUser, conn: Conn) -> dict[str, Any]:
    jobs.delete_job(conn, user.id, job_id)
    return success({"id": job_id})


# "Run now" can't be used to call someone's server faster than this.
MANUAL_RUN_EVERY = timedelta(minutes=1)


@router.post("/jobs/{job_id}/run", status_code=201)
def run_now(job_id: str, user: CurrentUser, conn: Conn) -> dict[str, Any]:
    """Calls the job's URL now, paused or not, and answers with the run."""
    job = jobs.get_job(conn, user.id, job_id, lock=True)  # one "Run now" at a time per job
    last = runs.last_manual_start(conn, job_id)
    now = datetime.now(UTC)
    if last is not None and now - last < MANUAL_RUN_EVERY:
        wait = int((MANUAL_RUN_EVERY - (now - last)).total_seconds()) + 1
        raise RequestError(429, f"A Cron Job can be run by hand once a minute. Try again in {wait} seconds.")
    run_id = runs.start(conn, job_id, "manual", now)
    outcome = runner.call(job["url"], job["method"], job["headers"], job["body"])
    run = runs.finish(conn, run_id, outcome)
    runs.prune(conn, job_id)
    return success(runs.public(run))


@router.get("/jobs/{job_id}/runs")
def list_runs(
    job_id: str, user: CurrentUser, conn: Conn, limit: Annotated[int, Query(ge=1, le=runs.KEEP_PER_JOB)] = 50
) -> dict[str, Any]:
    """The job's newest runs first."""
    jobs.get_job(conn, user.id, job_id)
    return success(runs.for_job(conn, job_id, limit))

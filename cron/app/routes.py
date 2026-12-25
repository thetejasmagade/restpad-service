"""The API under /api/v1. Every route needs a signed-in person, and only ever
sees that person's Cron Jobs."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from psycopg import Connection

from . import jobs, plans, schedule
from .auth import CurrentUser
from .db import connection
from .models import JobCreate, JobUpdate
from .responses import success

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
    return success(jobs.public(jobs.get_job(conn, user.id, job_id)))


@router.patch("/jobs/{job_id}")
def update_job(job_id: str, patch: JobUpdate, user: CurrentUser, conn: Conn) -> dict[str, Any]:
    return success(jobs.update_job(conn, user.id, job_id, patch))


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str, user: CurrentUser, conn: Conn) -> dict[str, Any]:
    jobs.delete_job(conn, user.id, job_id)
    return success({"id": job_id})

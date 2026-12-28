"""What each plan allows for Cron Jobs. The plan names match public.users.plan;
the Mock API limits live in restpad-service's plans package."""

from dataclasses import dataclass

from psycopg import Connection


@dataclass(frozen=True)
class CronLimits:
    plan: str
    jobs: int  # how many Cron Jobs one person can have
    min_interval_minutes: int  # the shortest time allowed between two runs


FREE = CronLimits(plan="FREE", jobs=3, min_interval_minutes=15)
ALL = [
    FREE,
    CronLimits(plan="STARTER", jobs=25, min_interval_minutes=5),
    CronLimits(plan="PREMIUM", jobs=100, min_interval_minutes=1),
]


def by_plan(plan: str) -> CronLimits:
    """The limits of this plan, or Free's for a plan it doesn't know."""
    return next((limits for limits in ALL if limits.plan == plan), FREE)


def limits_of(conn: Connection, user_id: str) -> CronLimits:
    """The limits of this person's plan. Only the database decides the plan;
    someone not yet registered is on Free."""
    row = conn.execute("SELECT plan FROM public.users WHERE user_id = %s", (user_id,)).fetchone()
    return by_plan(row["plan"]) if row else FREE

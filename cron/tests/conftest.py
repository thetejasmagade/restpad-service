"""Tests run against a real Postgres. TEST_DATABASE_URL picks it; CI starts one.
Each test session makes the tables from the create scripts, as a fresh
database would have them."""

import os
import time
import uuid
from pathlib import Path

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

CRON = Path(__file__).resolve().parent.parent
SERVICE = CRON.parent
DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/postgres")
SECRET = "test-jwt-secret-that-is-long-enough-for-hs256"


@pytest.fixture(scope="session")
def database() -> str:
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS cron CASCADE")
        conn.execute("DROP TABLE IF EXISTS public.users CASCADE")
        conn.execute((SERVICE / "db" / "create_users_table.sql").read_text())
        conn.execute((CRON / "db" / "create_cron_tables.sql").read_text())
    return DATABASE_URL


@pytest.fixture
def db(database: str):
    """A connection for setting up and checking rows; tables start empty."""
    with psycopg.connect(database, autocommit=True) as conn:
        conn.execute("TRUNCATE cron.jobs, cron.runs, public.users")
        yield conn


@pytest.fixture
def client(db) -> TestClient:
    app = create_app(Settings(database_url=DATABASE_URL, supabase_jwt_secret=SECRET, run_scheduler=False))
    with TestClient(app) as client:
        yield client


def token(user_id: str, *, role: str = "authenticated", expires_in: int = 3600, secret: str = SECRET) -> str:
    claims = {"sub": user_id, "email": f"{user_id[:8]}@example.com", "role": role, "exp": int(time.time()) + expires_in}
    return jwt.encode(claims, secret, algorithm="HS256")


class Person:
    """Someone signed in, with the headers their requests send."""

    def __init__(self, user_id: str) -> None:
        self.id = user_id
        self.headers = {"Authorization": f"Bearer {token(user_id)}"}


@pytest.fixture
def person() -> Person:
    return Person(str(uuid.uuid4()))


@pytest.fixture
def other() -> Person:
    return Person(str(uuid.uuid4()))


def on_plan(db, someone: Person, plan: str) -> None:
    db.execute(
        "INSERT INTO public.users (user_id, email, full_name, plan) VALUES (%s, %s, %s, %s)",
        (someone.id, f"{someone.id[:8]}@example.com", "Test Person", plan),
    )


JOB = {"name": "Ping my site", "url": "https://example.com/health", "schedule": "*/15 * * * *"}

"""Settings, read from the environment. Render sets them on the service; locally
they can come from a .env file next to this folder."""

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv() -> None:
    """Sets the variables in cron/.env that aren't already set."""
    path = Path(__file__).resolve().parent.parent / ".env"
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


@dataclass(frozen=True)
class Settings:
    database_url: str
    supabase_jwt_secret: str
    # Off in tests, and for a copy of the service that should only answer requests.
    run_scheduler: bool = True


def _database_url() -> str:
    """DATABASE_URL, or the same DB_* variables the Go service reads."""
    if url := os.environ.get("DATABASE_URL", "").strip():
        return url
    parts = {
        "host": os.environ.get("DB_HOST", "").strip(),
        "port": os.environ.get("DB_PORT", "").strip(),
        "user": os.environ.get("DB_USER", "").strip(),
        "password": os.environ.get("DB_PASSWORD", "").strip(),
        "dbname": os.environ.get("DB_NAME", "").strip(),
        "sslmode": os.environ.get("DB_SSLMODE", "").strip(),
    }
    return " ".join(f"{key}={value}" for key, value in parts.items() if value)


def load() -> Settings:
    _load_dotenv()
    return Settings(
        database_url=_database_url(),
        supabase_jwt_secret=os.environ.get("SUPABASE_JWT_SECRET", "").strip(),
        run_scheduler=os.environ.get("CRON_SCHEDULER", "on").strip().lower() != "off",
    )

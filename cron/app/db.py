"""The connection pool every request shares."""

from collections.abc import Iterator

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pool: ConnectionPool | None = None


def open_pool(conninfo: str) -> None:
    global _pool
    _pool = ConnectionPool(
        conninfo,
        min_size=1,
        max_size=5,
        kwargs={"row_factory": dict_row},
        open=True,
        # Render's free Postgres drops idle connections: check before handing one out.
        check=ConnectionPool.check_connection,
    )


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def connection() -> Iterator[Connection]:
    """A FastAPI dependency: one connection for the request, committed at the
    end, or rolled back if the request fails."""
    if _pool is None:
        raise RuntimeError("The database pool isn't open.")
    with _pool.connection() as conn:
        yield conn

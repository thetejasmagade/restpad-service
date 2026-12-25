"""The FastAPI app. Run it with: uvicorn app.main:app"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import config, db
from .responses import RequestError, failure, success
from .routes import router
from .scheduler import Scheduler

log = logging.getLogger("restpad.cron")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx logs every request with its URL, which can hold a job's secrets.
logging.getLogger("httpx").setLevel(logging.WARNING)

# The largest request body taken, in bytes. A job's body is at most 10,000
# characters, so this leaves room for its headers and other fields.
MAX_REQUEST_BODY = 64 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = app.state.settings
    if not settings.database_url:
        raise RuntimeError("Set DATABASE_URL or the DB_* variables.")
    db.open_pool(settings.database_url)
    scheduler = Scheduler(db.pool()) if settings.run_scheduler else None
    if scheduler:
        scheduler.start()
    try:
        yield
    finally:
        if scheduler:
            scheduler.stop()
        db.close_pool()


def create_app(settings: config.Settings | None = None) -> FastAPI:
    app = FastAPI(title="RestPad Cron Jobs", lifespan=lifespan, docs_url="/docs", redoc_url=None)
    app.state.settings = settings or config.load()

    # The token is sent in a header, not a cookie, so any origin may call.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=12 * 60 * 60,
    )

    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        length = request.headers.get("content-length")
        if length is not None and (not length.isdigit() or int(length) > MAX_REQUEST_BODY):
            return failure(413, f"A request can be at most {MAX_REQUEST_BODY // 1024} KB.")
        return await call_next(request)

    @app.exception_handler(RequestError)
    async def request_error(_: Request, error: RequestError):
        return failure(error.status, error.message)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError):
        return failure(400, _describe(error.errors()))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, error: StarletteHTTPException):
        if error.status_code == 404:
            return failure(404, "There is nothing at this address for this method.")
        if error.status_code == 405:
            return failure(405, "There is nothing at this address for this method.")
        return failure(error.status_code, str(error.detail))

    @app.exception_handler(Exception)
    async def unexpected(_: Request, error: Exception):
        log.exception("Error handling a request", exc_info=error)
        return failure(500, "Something went wrong. Please try again.")

    @app.get("/health")
    def health() -> dict[str, Any]:
        """For Render's health check and the keep-awake ping. Doesn't touch the
        database, so pings stay cheap."""
        return success({"ok": True})

    app.include_router(router)
    return app


def _describe(problems: list[dict[str, Any]]) -> str:
    """One sentence about the first problem in the request."""
    if not problems:
        return "The request isn't valid."
    problem = problems[0]
    where = [str(part) for part in problem.get("loc", ()) if part not in ("body", "query", "path")]
    field = ".".join(where)
    kind = problem.get("type", "")
    if kind == "json_invalid":
        return "The request body isn't valid JSON."
    if kind == "missing":
        return f'"{field}" is required.' if field else "The request body is missing."
    if kind == "extra_forbidden":
        return f'"{field}" isn\'t a field of a Cron Job.'
    if kind == "literal_error" and where and where[0] == "method":
        return '"method" must be GET, POST, PUT, PATCH, DELETE or HEAD.'
    if kind == "string_too_short":
        return f'"{field}" can\'t be empty.'
    if kind == "string_too_long":
        return f'"{field}" is too long.'
    if kind == "model_attributes_type" or (kind.endswith("_type") and not field):
        return "The request body must be a JSON object."
    if kind.endswith(("_type", "_parsing")):
        return f'"{field}" has the wrong type.'
    return f'"{field}" isn\'t valid.' if field else "The request isn't valid."


app = create_app()

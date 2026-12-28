"""The same answer shapes as restpad-service: {status, data} or {status, message}."""

from typing import Any

from fastapi.responses import JSONResponse


class RequestError(Exception):
    """A problem the caller can be told about."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def bad_request(message: str) -> RequestError:
    return RequestError(400, message)


def not_found() -> RequestError:
    return RequestError(404, "There is no Cron Job with this id.")


def success(data: Any) -> dict[str, Any]:
    return {"status": "success", "data": data}


def failure(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"status": "error", "message": message})

"""The JSON bodies the API takes. Types are checked here; the rules about
values (URLs, schedules, plan limits) are in requests.py, schedule.py and jobs.py."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"]


class JobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    url: str
    method: Method = "GET"
    headers: dict[str, str] = {}
    body: str | None = None
    schedule: str
    timezone: str = "UTC"
    enabled: bool = True


class JobUpdate(BaseModel):
    """Only the fields that are sent change."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    url: str | None = None
    method: Method | None = None
    headers: dict[str, str] | None = None
    body: str | None = None
    schedule: str | None = None
    timezone: str | None = None
    enabled: bool | None = None

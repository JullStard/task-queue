from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_ID = 2**63 - 1
Status = Literal["Queued", "Running", "Succeeded", "Failed", "Cancelled"]
Attempts = Annotated[int, Field(strict=True, ge=1, le=10)]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = Field(min_length=1, max_length=50)
    params: dict[str, Any] = Field(default_factory=dict)
    max_attempts: Attempts = 3
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=100)


class TaskOut(BaseModel):
    id: int
    type: str
    params: dict[str, Any]
    status: Status
    attempts: int
    max_attempts: int
    result: Any = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    run_after: datetime


class TaskList(BaseModel):
    items: list[TaskOut]
    total: int
    page: int
    page_size: int

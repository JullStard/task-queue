from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from .. import schemas
from ..services import tasks as service

router = APIRouter(tags=["tasks"])
TaskId = Annotated[int, Path(ge=1, le=schemas.MAX_ID)]


@router.post("/tasks", status_code=201, response_model=schemas.TaskOut)
def create_task(body: schemas.TaskCreate, response: Response):
    task, created = service.create_task(
        body.type, body.params, body.max_attempts, body.idempotency_key
    )
    if not created:
        response.status_code = 200
    return task


@router.get("/tasks", response_model=schemas.TaskList)
def list_tasks(
    status: Annotated[schemas.Status | None, Query()] = None,
    task_type: Annotated[str | None, Query(alias="type", max_length=50)] = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return service.list_tasks(status, task_type, page, page_size)


@router.get("/tasks/{task_id}", response_model=schemas.TaskOut)
def get_task(task_id: TaskId):
    return service.get_task(task_id)


@router.post("/tasks/{task_id}/cancel", response_model=schemas.TaskOut)
def cancel_task(task_id: TaskId):
    return service.cancel_task(task_id)

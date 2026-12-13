from pydantic import ValidationError

from .. import db, errors
from ..repositories import tasks as repo
from ..task_types import TASK_TYPES


def _validate(task_type, params):
    spec = TASK_TYPES.get(task_type)
    if spec is None:
        raise errors.UnknownTaskType(task_type, sorted(TASK_TYPES))
    try:
        return spec.params_model.model_validate(params).model_dump()
    except ValidationError as exc:
        details = [
            {"field": ".".join(str(p) for p in err["loc"]), "message": err["msg"]}
            for err in exc.errors()
        ]
        raise errors.InvalidParams(task_type, details) from None


def create_task(task_type, params, max_attempts, idempotency_key):
    clean = _validate(task_type, params)
    with db.transaction() as conn:
        task = repo.insert(conn, task_type, clean, max_attempts, idempotency_key)
        if task is not None:
            return task, True
        existing = repo.get_by_key(conn, idempotency_key)
        if existing["type"] != task_type or existing["params"] != clean:
            raise errors.IdempotencyConflict(idempotency_key)
        return existing, False


def get_task(task_id):
    with db.transaction() as conn:
        task = repo.get(conn, task_id)
    if task is None:
        raise errors.TaskNotFound(task_id)
    return task


def list_tasks(status, task_type, page, page_size):
    with db.transaction() as conn:
        items, total = repo.search(conn, status, task_type, page_size, (page - 1) * page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def cancel_task(task_id):
    with db.transaction() as conn:
        task = repo.cancel_queued(conn, task_id)
        if task is None:
            current = repo.get(conn, task_id)
            if current is None:
                raise errors.TaskNotFound(task_id)
            raise errors.TaskNotCancellable(task_id, current["status"])
        return task

import logging

from .. import config, db
from ..repositories import tasks as repo
from ..task_types import TASK_TYPES, TemporaryError

log = logging.getLogger(__name__)
MAX_BACKOFF = 300.0


def claim(worker_id, lease_seconds):
    with db.transaction() as conn:
        recovered = repo.recover_expired(conn)
        task = repo.claim(conn, worker_id, lease_seconds)
    if recovered:
        log.warning("Восстановлено задач с истёкшей арендой: %s", recovered)
    return task


def _store(action, task, worker_id, *args):
    with db.transaction() as conn:
        return action(conn, task["id"], worker_id, task["attempts"], *args)


def process(task, worker_id, retry_base_delay):
    spec = TASK_TYPES.get(task["type"])
    try:
        if spec is None:
            raise ValueError(f"Неизвестный тип задачи: {task['type']}")
        result = spec.run(task["params"])
    except TemporaryError as exc:
        message = f"TemporaryError: {exc}"
        if task["attempts"] >= task["max_attempts"]:
            saved = _store(repo.mark_failed, task, worker_id, "Попытки исчерпаны. " + message)
            outcome = "Failed" if saved else "Lost"
        else:
            delay = min(retry_base_delay * 2 ** (task["attempts"] - 1), MAX_BACKOFF)
            saved = _store(repo.mark_retry, task, worker_id, message, delay)
            outcome = "Retry" if saved else "Lost"
    except Exception as exc:
        saved = _store(repo.mark_failed, task, worker_id, f"{type(exc).__name__}: {exc}")
        outcome = "Failed" if saved else "Lost"
    else:
        saved = _store(repo.mark_succeeded, task, worker_id, result)
        outcome = "Succeeded" if saved else "Lost"
    if outcome == "Lost":
        # Аренда истекла и задачу забрал другой исполнитель: наш результат отбрасывается.
        log.warning("Задача %s: результат отброшен, аренда утрачена", task["id"])
    return outcome


def run_one(worker_id, lease_seconds=None, retry_base_delay=None):
    lease = config.lease_seconds() if lease_seconds is None else lease_seconds
    delay = config.retry_base_delay() if retry_base_delay is None else retry_base_delay
    task = claim(worker_id, lease)
    if task is None:
        return None
    return process(task, worker_id, delay)

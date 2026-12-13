import threading
import time
from concurrent.futures import ThreadPoolExecutor

from app.services import tasks as tasks_service

BAD_URL = "postgresql://nobody:nothing@127.0.0.1:1/none"


def run_parallel(count, func):
    barrier = threading.Barrier(count)

    def task(index):
        barrier.wait(timeout=15)
        try:
            return True, func(index)
        except Exception as exc:
            return False, exc

    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(task, range(count)))


def wait_status(task_id, status, timeout=10):
    deadline = time.monotonic() + timeout
    current = None
    while time.monotonic() < deadline:
        current = tasks_service.get_task(task_id)
        if current["status"] == status:
            return current
        time.sleep(0.05)
    raise AssertionError(f"Задача {task_id}: ожидали {status}, сейчас {current['status']}")


def new_task(task_type="sum", params=None, max_attempts=3, key=None):
    if params is None:
        params = {"numbers": [1, 2, 3]}
    return tasks_service.create_task(task_type, params, max_attempts, key)[0]

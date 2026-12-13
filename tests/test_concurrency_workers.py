import threading
from collections import Counter

from app.services import executor
from app.services import tasks as tasks_service
from app.worker import WorkerPool
from tests.helpers import BAD_URL, new_task, run_parallel, wait_status


def make_pool(count=2):
    return WorkerPool(count, poll_interval=0.05, lease_seconds=30, retry_base_delay=0)


def test_single_task_is_claimed_by_one_worker_only():
    new_task()
    results = run_parallel(10, lambda i: executor.claim(f"w{i}", 60))
    assert all(ok for ok, _ in results)
    claimed = [value for _, value in results if value is not None]
    assert len(claimed) == 1 and claimed[0]["attempts"] == 1


def test_each_task_is_executed_exactly_once(register, sql):
    seen, lock = Counter(), threading.Lock()

    def work(params):
        with lock:
            seen[params["n"]] += 1
        return {"n": params["n"]}

    register("count", work)
    for n in range(30):
        new_task("count", {"n": n})

    def drain(index):
        done = 0
        while executor.run_one(f"w{index}"):
            done += 1
        return done

    results = run_parallel(6, drain)
    assert all(ok for ok, _ in results)
    assert sum(value for _, value in results) == 30
    assert len(seen) == 30 and set(seen.values()) == {1}
    rows = sql("SELECT status, attempts FROM tasks")
    assert {(r["status"], r["attempts"]) for r in rows} == {("Succeeded", 1)}


def test_pool_processes_many_tasks():
    pool = make_pool(3)
    pool.start()
    try:
        ids = [new_task("sum", {"numbers": [i, 1]})["id"] for i in range(12)]
        for task_id in ids:
            wait_status(task_id, "Succeeded")
    finally:
        assert pool.stop(5) == 0


def test_restart_recovers_task_of_dead_worker(sql):
    task = new_task()
    executor.claim("crashed-worker", 60)
    sql("UPDATE tasks SET lease_until = now() - interval '1 second'")
    pool = make_pool(1)
    pool.start()
    try:
        done = wait_status(task["id"], "Succeeded")
    finally:
        pool.stop(5)
    assert done["attempts"] == 2


def test_graceful_shutdown_finishes_current_task():
    task = new_task("sleep", {"seconds": 0.6})
    pool = make_pool(1)
    pool.start()
    wait_status(task["id"], "Running")
    assert pool.stop(5) == 0
    assert tasks_service.get_task(task["id"])["status"] == "Succeeded"
    later = new_task()
    import time
    time.sleep(0.3)
    assert tasks_service.get_task(later["id"])["status"] == "Queued"


def test_shutdown_timeout_returns_task_to_queue():
    task = new_task("sleep", {"seconds": 1.5})
    pool = make_pool(1)
    pool.start()
    wait_status(task["id"], "Running")
    assert pool.stop(0.2) == 1
    back = tasks_service.get_task(task["id"])
    assert back["status"] == "Queued" and back["attempts"] == 0


def test_workers_survive_database_outage(monkeypatch, database):
    pool = make_pool(2)
    monkeypatch.setenv("DATABASE_URL", BAD_URL)
    pool.start()
    import time
    time.sleep(0.4)
    monkeypatch.setenv("DATABASE_URL", database)
    try:
        task = new_task()
        wait_status(task["id"], "Succeeded")
    finally:
        assert pool.stop(5) == 0


def test_api_starts_and_stops_workers(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setenv("WORKER_COUNT", "1")
    with TestClient(create_app()) as client:
        resp = client.post("/api/tasks", json={"type": "sum", "params": {"numbers": [1, 2]}})
        task = wait_status(resp.json()["id"], "Succeeded")
        assert client.get(f"/api/tasks/{task['id']}").json()["result"]["sum"] == 3

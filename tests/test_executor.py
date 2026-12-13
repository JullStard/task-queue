from datetime import datetime, timezone

from app.services import executor
from app.services import tasks as tasks_service
from app.task_types import TemporaryError
from tests.helpers import new_task


def test_sum_task_succeeds(sql):
    task = new_task("sum", {"numbers": [1, 2, 3, 0.5]})
    assert executor.run_one("w1") == "Succeeded"
    done = tasks_service.get_task(task["id"])
    assert done["status"] == "Succeeded"
    assert done["result"] == {"count": 4, "sum": 6.5}
    assert done["attempts"] == 1 and done["error"] is None
    assert done["started_at"] and done["finished_at"]
    assert sql("SELECT worker_id, lease_until FROM tasks")[0]["lease_until"] is None


def test_text_stats_task():
    task = new_task("text_stats", {"text": "Привет мир привет\nещё строка"})
    executor.run_one("w1")
    result = tasks_service.get_task(task["id"])["result"]
    assert result["chars"] == 28 and result["words"] == 5 and result["lines"] == 2
    assert result["unique_words"] == 4
    assert result["top_words"][0] == {"word": "привет", "count": 2}


def test_sleep_task():
    task = new_task("sleep", {"seconds": 0})
    assert executor.run_one("w1") == "Succeeded"
    assert tasks_service.get_task(task["id"])["result"] == {"slept_seconds": 0}


def test_no_tasks_returns_none():
    assert executor.run_one("w1") is None


def test_temporary_error_is_retried(register):
    calls = []

    def flaky(params):
        calls.append(1)
        if len(calls) < 3:
            raise TemporaryError("сеть недоступна")
        return {"ok": True}

    register("flaky", flaky)
    task = new_task("flaky", {})
    assert [executor.run_one("w") for _ in range(3)] == ["Retry", "Retry", "Succeeded"]
    done = tasks_service.get_task(task["id"])
    assert done["status"] == "Succeeded" and done["attempts"] == 3
    assert done["result"] == {"ok": True} and done["error"] is None


def test_attempts_are_exhausted(register):
    def always(params):
        raise TemporaryError("boom")

    register("always", always)
    task = new_task("always", {}, max_attempts=2)
    assert [executor.run_one("w") for _ in range(2)] == ["Retry", "Failed"]
    done = tasks_service.get_task(task["id"])
    assert done["status"] == "Failed" and done["attempts"] == 2
    assert "Попытки исчерпаны" in done["error"] and "boom" in done["error"]
    assert executor.run_one("w") is None


def test_retry_waits_for_delay(register):
    def always(params):
        raise TemporaryError("later")

    register("always", always)
    task = new_task("always", {})
    assert executor.run_one("w", retry_base_delay=100) == "Retry"
    waiting = tasks_service.get_task(task["id"])
    assert waiting["status"] == "Queued"
    assert waiting["run_after"] > datetime.now(timezone.utc)
    assert executor.run_one("w") is None


def test_permanent_error_is_not_retried(register):
    def broken(params):
        raise ValueError("плохие данные")

    register("broken", broken)
    task = new_task("broken", {})
    assert executor.run_one("w") == "Failed"
    done = tasks_service.get_task(task["id"])
    assert done["status"] == "Failed" and done["attempts"] == 1
    assert done["error"] == "ValueError: плохие данные"
    assert executor.run_one("w") is None


def test_unknown_type_in_database_fails(sql):
    sql("INSERT INTO tasks (type, params) VALUES ('ghost', '{}')")
    assert executor.run_one("w") == "Failed"
    assert "ghost" in sql("SELECT error FROM tasks")[0]["error"]


def test_live_lease_is_not_taken():
    task = new_task()
    assert executor.claim("A", 60)["id"] == task["id"]
    assert executor.claim("B", 60) is None


def test_expired_lease_goes_back_to_queue(sql):
    task = new_task()
    executor.claim("dead", 60)
    sql("UPDATE tasks SET lease_until = now() - interval '1 second'")
    retaken = executor.claim("B", 60)
    assert retaken["id"] == task["id"] and retaken["attempts"] == 2


def test_expired_lease_with_no_attempts_left_fails(sql):
    task = new_task(max_attempts=1)
    executor.claim("dead", 60)
    sql("UPDATE tasks SET lease_until = now() - interval '1 second'")
    assert executor.claim("B", 60) is None
    done = tasks_service.get_task(task["id"])
    assert done["status"] == "Failed" and "аренда" in done["error"]


def test_stale_worker_cannot_overwrite_result(sql):
    task = new_task()
    stale = executor.claim("A", 60)
    sql("UPDATE tasks SET lease_until = now() - interval '1 second'")
    fresh = executor.claim("B", 60)
    assert fresh["attempts"] == 2
    assert executor.process(stale, "A", 0) == "Lost"
    assert tasks_service.get_task(task["id"])["status"] == "Running"
    assert executor.process(fresh, "B", 0) == "Succeeded"
    done = tasks_service.get_task(task["id"])
    assert done["status"] == "Succeeded" and done["attempts"] == 2


def test_lost_lease_on_failure_paths(sql, register):
    def always(params):
        raise TemporaryError("x")

    def broken(params):
        raise ValueError("y")

    register("always", always)
    register("broken", broken)
    for kind, max_attempts in (("always", 1), ("always", 3), ("broken", 3)):
        new_task(kind, {}, max_attempts=max_attempts)
        stale = executor.claim("A", 60)
        sql("UPDATE tasks SET status = 'Cancelled', lease_until = NULL, worker_id = NULL")
        assert executor.process(stale, "A", 0) == "Lost"
        sql("DELETE FROM tasks")

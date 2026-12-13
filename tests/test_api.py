import pytest

from app.services import executor
from tests.helpers import BAD_URL


def create(client, task_type="sum", params=None, **extra):
    if params is None:
        params = {"numbers": [1, 2, 3]}
    return client.post("/api/tasks", json={"type": task_type, "params": params, **extra})


def test_create_sum_task(client):
    resp = create(client)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "Queued"
    assert body["attempts"] == 0 and body["max_attempts"] == 3
    assert body["params"] == {"numbers": [1, 2, 3]}
    assert body["result"] is None and body["error"] is None
    assert body["id"] >= 1 and body["created_at"]


def test_create_text_task_and_get(client):
    created = create(client, "text_stats", {"text": "a b a"}, max_attempts=5).json()
    resp = client.get(f"/api/tasks/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["type"] == "text_stats" and resp.json()["max_attempts"] == 5


def test_get_task_not_found_and_bad_id(client):
    missing = client.get("/api/tasks/999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "task_not_found"
    for bad in ("0", "-5", "abc"):
        assert client.get(f"/api/tasks/{bad}").status_code == 422


def test_unknown_task_type(client):
    resp = create(client, "rm_rf", {})
    assert resp.status_code == 422
    error = resp.json()["error"]
    assert error["code"] == "unknown_task_type"
    assert "sum" in error["details"]["known_types"]


@pytest.mark.parametrize(
    "task_type, params",
    [
        ("sum", {}),
        ("sum", {"numbers": []}),
        ("sum", {"numbers": ["1", "2"]}),
        ("sum", {"numbers": [True]}),
        ("sum", {"numbers": [1e13]}),
        ("sum", {"numbers": [1] * 10_001}),
        ("sum", {"numbers": [1], "extra": 1}),
        ("text_stats", {"text": ""}),
        ("text_stats", {"text": 5}),
        ("text_stats", {}),
        ("sleep", {"seconds": -1}),
        ("sleep", {"seconds": 31}),
        ("sleep", {"seconds": "1"}),
    ],
)
def test_invalid_params(client, task_type, params):
    resp = create(client, task_type, params)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "invalid_params"
    assert client.get("/api/tasks").json()["total"] == 0


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"type": ""},
        {"type": "sum", "params": "not-an-object"},
        {"type": "sum", "params": {"numbers": [1]}, "max_attempts": 0},
        {"type": "sum", "params": {"numbers": [1]}, "max_attempts": 11},
        {"type": "sum", "params": {"numbers": [1]}, "max_attempts": "3"},
        {"type": "sum", "params": {"numbers": [1]}, "unknown": 1},
    ],
)
def test_invalid_request_body(client, payload):
    resp = client.post("/api/tasks", json=payload)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_idempotency_key(client):
    first = create(client, idempotency_key="order-1")
    again = create(client, idempotency_key="order-1")
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["id"] == again.json()["id"]
    conflict = create(client, params={"numbers": [9]}, idempotency_key="order-1")
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_key_conflict"
    assert client.get("/api/tasks").json()["total"] == 1


def test_list_filters_and_pagination(client):
    for i in range(5):
        create(client, params={"numbers": [i]})
    create(client, "text_stats", {"text": "hello"})
    executor.run_one("w")
    everything = client.get("/api/tasks", params={"page_size": 4}).json()
    assert everything["total"] == 6 and len(everything["items"]) == 4
    ids = [t["id"] for t in everything["items"]]
    assert ids == sorted(ids, reverse=True)
    assert len(client.get("/api/tasks", params={"page": 2, "page_size": 4}).json()["items"]) == 2
    assert client.get("/api/tasks", params={"status": "Succeeded"}).json()["total"] == 1
    assert client.get("/api/tasks", params={"status": "Queued"}).json()["total"] == 5
    assert client.get("/api/tasks", params={"type": "text_stats"}).json()["total"] == 1
    both = client.get("/api/tasks", params={"type": "sum", "status": "Queued"}).json()
    assert both["total"] == 4


@pytest.mark.parametrize(
    "params", [{"status": "Done"}, {"page": 0}, {"page_size": 0}, {"page_size": 101}]
)
def test_list_validation(client, params):
    assert client.get("/api/tasks", params=params).status_code == 422


def test_cancel_queued_task(client):
    task = create(client).json()
    resp = client.post(f"/api/tasks/{task['id']}/cancel")
    assert resp.status_code == 200
    assert resp.json()["status"] == "Cancelled" and resp.json()["finished_at"]
    assert executor.run_one("w") is None
    again = client.post(f"/api/tasks/{task['id']}/cancel")
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "task_not_cancellable"


def test_cancel_running_is_forbidden(client):
    task = create(client).json()
    claimed = executor.claim("w1", 60)
    assert claimed["id"] == task["id"]
    resp = client.post(f"/api/tasks/{task['id']}/cancel")
    assert resp.status_code == 409
    assert resp.json()["error"]["details"]["status"] == "Running"
    assert client.get(f"/api/tasks/{task['id']}").json()["status"] == "Running"


def test_cancel_unknown_task(client):
    resp = client.post("/api/tasks/404/cancel")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "task_not_found"


def test_health_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


def test_database_unavailable(client, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", BAD_URL)
    health = client.get("/health")
    assert health.status_code == 503
    assert health.json() == {"status": "degraded", "database": "unavailable"}
    for resp in (create(client), client.get("/api/tasks/1"), client.get("/api/tasks")):
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "database_unavailable"


def test_unknown_route_and_method(client):
    missing = client.get("/api/nothing")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "http_error"
    assert client.delete("/api/tasks").status_code == 405

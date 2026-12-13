from psycopg.types.json import Jsonb

COLUMNS = (
    "id, type, params, status, attempts, max_attempts, result, error, "
    "created_at, updated_at, started_at, finished_at, run_after"
)
GUARD = "WHERE id = %s AND status = 'Running' AND worker_id = %s AND attempts = %s"


def insert(conn, task_type, params, max_attempts, key):
    return conn.execute(
        "INSERT INTO tasks (type, params, max_attempts, idempotency_key) "
        "VALUES (%s, %s, %s, %s) ON CONFLICT (idempotency_key) DO NOTHING "
        f"RETURNING {COLUMNS}",
        (task_type, Jsonb(params), max_attempts, key),
    ).fetchone()


def get_by_key(conn, key):
    return conn.execute(
        f"SELECT {COLUMNS} FROM tasks WHERE idempotency_key = %s", (key,)
    ).fetchone()


def get(conn, task_id):
    return conn.execute(
        f"SELECT {COLUMNS} FROM tasks WHERE id = %s", (task_id,)
    ).fetchone()


def search(conn, status, task_type, limit, offset):
    conditions, params = [], []
    if status:
        conditions.append("status = %s")
        params.append(status)
    if task_type:
        conditions.append("type = %s")
        params.append(task_type)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    total = conn.execute(f"SELECT count(*) AS n FROM tasks {where}", params).fetchone()["n"]
    rows = conn.execute(
        f"SELECT {COLUMNS} FROM tasks {where} ORDER BY id DESC LIMIT %s OFFSET %s",
        [*params, limit, offset],
    ).fetchall()
    return rows, total


def cancel_queued(conn, task_id):
    return conn.execute(
        "UPDATE tasks SET status = 'Cancelled', finished_at = now(), updated_at = now() "
        f"WHERE id = %s AND status = 'Queued' RETURNING {COLUMNS}",
        (task_id,),
    ).fetchone()


def recover_expired(conn):
    # Running-задачи с истёкшей арендой (исполнитель упал или остановлен):
    # возвращаем в очередь, а если попытки закончились - переводим в Failed.
    return conn.execute(
        "UPDATE tasks SET "
        "status = CASE WHEN attempts >= max_attempts THEN 'Failed' ELSE 'Queued' END, "
        "error = 'Истекла аренда: исполнитель остановился или завис', "
        "finished_at = CASE WHEN attempts >= max_attempts THEN now() END, "
        "lease_until = NULL, worker_id = NULL, run_after = now(), updated_at = now() "
        "WHERE status = 'Running' AND lease_until < now()"
    ).rowcount


def claim(conn, worker_id, lease_seconds):
    # Атомарный захват: FOR UPDATE SKIP LOCKED не даёт двум исполнителям взять одну задачу.
    return conn.execute(
        "UPDATE tasks SET status = 'Running', attempts = attempts + 1, "
        "started_at = now(), updated_at = now(), worker_id = %s, "
        "lease_until = now() + make_interval(secs => %s::double precision) "
        "WHERE id = ("
        "SELECT id FROM tasks WHERE status = 'Queued' AND run_after <= now() "
        "ORDER BY run_after, id LIMIT 1 FOR UPDATE SKIP LOCKED"
        f") RETURNING {COLUMNS}",
        (worker_id, lease_seconds),
    ).fetchone()


def mark_succeeded(conn, task_id, worker_id, attempt, result):
    return conn.execute(
        "UPDATE tasks SET status = 'Succeeded', result = %s, error = NULL, "
        f"finished_at = now(), updated_at = now(), lease_until = NULL {GUARD}",
        (Jsonb(result), task_id, worker_id, attempt),
    ).rowcount > 0


def mark_failed(conn, task_id, worker_id, attempt, error):
    return conn.execute(
        "UPDATE tasks SET status = 'Failed', error = %s, "
        f"finished_at = now(), updated_at = now(), lease_until = NULL {GUARD}",
        (error, task_id, worker_id, attempt),
    ).rowcount > 0


def mark_retry(conn, task_id, worker_id, attempt, error, delay):
    return conn.execute(
        "UPDATE tasks SET status = 'Queued', error = %s, "
        "run_after = now() + make_interval(secs => %s::double precision), "
        f"updated_at = now(), lease_until = NULL, worker_id = NULL {GUARD}",
        (error, delay, task_id, worker_id, attempt),
    ).rowcount > 0


def release_workers(conn, worker_ids):
    # Возврат задач в очередь при остановке: попытка не засчитывается.
    return conn.execute(
        "UPDATE tasks SET status = 'Queued', attempts = GREATEST(attempts - 1, 0), "
        "lease_until = NULL, worker_id = NULL, updated_at = now() "
        "WHERE status = 'Running' AND worker_id = ANY(%s)",
        (list(worker_ids),),
    ).rowcount

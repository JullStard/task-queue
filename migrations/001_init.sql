CREATE TABLE tasks (
    id              BIGSERIAL PRIMARY KEY,
    type            TEXT        NOT NULL,
    params          JSONB       NOT NULL DEFAULT '{}'::jsonb,
    status          TEXT        NOT NULL DEFAULT 'Queued'
                    CHECK (status IN ('Queued', 'Running', 'Succeeded', 'Failed', 'Cancelled')),
    attempts        INTEGER     NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts    INTEGER     NOT NULL DEFAULT 3 CHECK (max_attempts >= 1),
    result          JSONB,
    error           TEXT,
    idempotency_key TEXT,
    worker_id       TEXT,
    lease_until     TIMESTAMPTZ,
    run_after       TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ
);

CREATE UNIQUE INDEX tasks_idempotency_key_idx ON tasks (idempotency_key);
CREATE INDEX tasks_queue_idx ON tasks (run_after, id) WHERE status = 'Queued';
CREATE INDEX tasks_lease_idx ON tasks (lease_until) WHERE status = 'Running';
CREATE INDEX tasks_list_idx ON tasks (status, id DESC);

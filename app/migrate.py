from pathlib import Path

import psycopg

from . import config

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def apply_migrations(url: str | None = None) -> list[str]:
    applied: list[str] = []
    with psycopg.connect(url or config.database_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(727002)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if path.name in done:
                continue
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            applied.append(path.name)
    return applied


def main() -> None:
    applied = apply_migrations()
    if applied:
        print("Применены миграции: " + ", ".join(applied))
    else:
        print("Схема актуальна, новых миграций нет")


if __name__ == "__main__":
    main()

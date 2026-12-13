import pytest

from app import config, migrate


def test_config_defaults(monkeypatch):
    for name in ("WORKER_COUNT", "POLL_INTERVAL", "LEASE_SECONDS", "RETRY_BASE_DELAY", "SHUTDOWN_TIMEOUT"):
        monkeypatch.delenv(name, raising=False)
    assert config.worker_count() == 2
    assert config.poll_interval() == 0.5
    assert config.lease_seconds() == 60
    assert config.retry_base_delay() == 2
    assert config.shutdown_timeout() == 30


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(RuntimeError):
        config.database_url()


def test_migrations_are_repeatable(database, capsys):
    assert migrate.apply_migrations(database) == []
    migrate.main()
    assert "актуальна" in capsys.readouterr().out

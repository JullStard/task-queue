import os


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "Переменная окружения DATABASE_URL не задана. "
            "Выполните: set -a; source .env; set +a"
        )
    return url


def worker_count() -> int:
    return int(os.environ.get("WORKER_COUNT", "2"))


def poll_interval() -> float:
    return float(os.environ.get("POLL_INTERVAL", "0.5"))


def lease_seconds() -> float:
    return float(os.environ.get("LEASE_SECONDS", "60"))


def retry_base_delay() -> float:
    return float(os.environ.get("RETRY_BASE_DELAY", "2"))


def shutdown_timeout() -> float:
    return float(os.environ.get("SHUTDOWN_TIMEOUT", "30"))

import logging
import os
import signal
import socket
import threading
import time
import uuid

from . import config, db
from .repositories import tasks as repo
from .services import executor

log = logging.getLogger(__name__)


class WorkerPool:
    def __init__(self, count, poll_interval, lease_seconds, retry_base_delay):
        self.count = count
        self.poll_interval = poll_interval
        self.lease_seconds = lease_seconds
        self.retry_base_delay = retry_base_delay
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    @classmethod
    def from_config(cls, count=None):
        return cls(
            config.worker_count() if count is None else count,
            config.poll_interval(),
            config.lease_seconds(),
            config.retry_base_delay(),
        )

    def start(self):
        self._stop.clear()
        prefix = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        for index in range(self.count):
            name = f"{prefix}-{index}"
            thread = threading.Thread(target=self._loop, args=(name,), name=name, daemon=True)
            thread.start()
            self._threads.append(thread)

    def _loop(self, worker_id):
        while not self._stop.is_set():
            try:
                task = executor.claim(worker_id, self.lease_seconds)
                if task is None:
                    self._stop.wait(self.poll_interval)
                    continue
                executor.process(task, worker_id, self.retry_base_delay)
            except Exception:
                log.exception("Ошибка исполнителя %s, повтор через %s с", worker_id, self.poll_interval)
                self._stop.wait(self.poll_interval)

    def stop(self, timeout):
        # Новые задачи не берутся; текущие ждём до timeout, остальные возвращаем в очередь.
        self._stop.set()
        deadline = time.monotonic() + timeout
        for thread in self._threads:
            thread.join(max(0.0, deadline - time.monotonic()))
        stuck = [thread.name for thread in self._threads if thread.is_alive()]
        self._threads = []
        if stuck:
            try:
                with db.transaction() as conn:
                    released = repo.release_workers(conn, stuck)
                log.warning("Возвращено в очередь задач: %s", released)
            except Exception:
                log.exception("Не удалось вернуть задачи в очередь, их подберёт механизм аренды")
        return len(stuck)


def main() -> None:  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    pool = WorkerPool.from_config(config.worker_count() or 1)
    stop_event = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop_event.set())
    pool.start()
    log.info("Запущено исполнителей: %s. Остановка: Ctrl+C", pool.count)
    stop_event.wait()
    stuck = pool.stop(config.shutdown_timeout())
    log.info("Остановлено, не успели завершиться: %s", stuck)


if __name__ == "__main__":
    main()

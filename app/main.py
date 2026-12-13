from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from . import config
from .api import handlers, health, tasks
from .worker import WorkerPool


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = None
    if config.worker_count() > 0:
        pool = WorkerPool.from_config()
        pool.start()
    yield
    if pool is not None:
        await run_in_threadpool(pool.stop, config.shutdown_timeout())


def create_app() -> FastAPI:
    app = FastAPI(title="Очередь фоновых задач", version="1.0.0", lifespan=lifespan)
    handlers.register(app)
    app.include_router(health.router)
    app.include_router(tasks.router, prefix="/api")
    return app


app = create_app()

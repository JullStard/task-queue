import psycopg
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .. import db

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    try:
        with db.transaction() as conn:
            conn.execute("SELECT 1")
    except psycopg.Error:
        return JSONResponse(
            status_code=503, content={"status": "degraded", "database": "unavailable"}
        )
    return {"status": "ok", "database": "ok"}

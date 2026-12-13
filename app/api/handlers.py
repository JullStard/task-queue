import psycopg
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import errors


def _response(status_code, code, message, details=None):
    body = {"error": {"code": code, "message": message, "details": details}}
    return JSONResponse(status_code=status_code, content=body)


def register(app: FastAPI) -> None:
    @app.exception_handler(errors.AppError)
    async def app_error(request, exc):
        return _response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        details = [
            {"field": ".".join(str(part) for part in err["loc"]), "message": err["msg"]}
            for err in exc.errors()
        ]
        return _response(422, "validation_error", "Некорректные данные запроса", details)

    @app.exception_handler(psycopg.OperationalError)
    async def database_unavailable(request, exc):
        return _response(503, "database_unavailable", "База данных недоступна")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        return _response(exc.status_code, "http_error", str(exc.detail))

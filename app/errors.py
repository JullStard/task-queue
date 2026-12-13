class AppError(Exception):
    status_code = 400
    code = "error"

    def __init__(self, message: str, details=None):
        super().__init__(message)
        self.message = message
        self.details = details


class TaskNotFound(AppError):
    status_code = 404
    code = "task_not_found"

    def __init__(self, task_id: int):
        super().__init__(f"Задача {task_id} не найдена")


class UnknownTaskType(AppError):
    status_code = 422
    code = "unknown_task_type"

    def __init__(self, task_type: str, known: list[str]):
        super().__init__(f"Неизвестный тип задачи '{task_type}'", {"known_types": known})


class InvalidParams(AppError):
    status_code = 422
    code = "invalid_params"

    def __init__(self, task_type: str, details: list[dict]):
        super().__init__(f"Неверные параметры для задачи '{task_type}'", details)


class TaskNotCancellable(AppError):
    status_code = 409
    code = "task_not_cancellable"

    def __init__(self, task_id: int, status: str):
        super().__init__(
            f"Задачу {task_id} нельзя отменить: статус {status}, отмена возможна только для Queued",
            {"status": status},
        )


class IdempotencyConflict(AppError):
    status_code = 409
    code = "idempotency_key_conflict"

    def __init__(self, key: str):
        super().__init__(f"Ключ идемпотентности '{key}' уже использован для другой задачи")

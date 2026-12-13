import math
import re
import time
from collections import Counter
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TemporaryError(Exception):
    # Временная ошибка: задачу можно повторить.
    pass


class SumParams(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    numbers: list[int | float] = Field(min_length=1, max_length=10_000)

    @field_validator("numbers")
    @classmethod
    def check_numbers(cls, value):
        for number in value:
            if not math.isfinite(number) or abs(number) > 1e12:
                raise ValueError("числа должны быть конечными и по модулю не больше 1e12")
        return value


class TextParams(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    text: str = Field(min_length=1, max_length=100_000)


class SleepParams(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    seconds: float = Field(ge=0, le=30)


WORD = re.compile(r"\w+")


def run_sum(params: dict) -> dict:
    numbers = params["numbers"]
    return {"count": len(numbers), "sum": sum(numbers)}


def run_text_stats(params: dict) -> dict:
    text = params["text"]
    words = [word.lower() for word in WORD.findall(text)]
    counts = Counter(words)
    top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    return {
        "chars": len(text),
        "words": len(words),
        "lines": len(text.splitlines()),
        "unique_words": len(counts),
        "top_words": [{"word": word, "count": count} for word, count in top],
    }


def run_sleep(params: dict) -> dict:
    time.sleep(params["seconds"])
    return {"slept_seconds": params["seconds"]}


@dataclass(frozen=True)
class TaskType:
    params_model: type[BaseModel]
    run: Callable[[dict], dict]


# Реестр безопасных типов. Из входных данных исполняется только выбор записи из этого словаря.
TASK_TYPES: dict[str, TaskType] = {
    "sum": TaskType(SumParams, run_sum),
    "text_stats": TaskType(TextParams, run_text_stats),
    "sleep": TaskType(SleepParams, run_sleep),
}

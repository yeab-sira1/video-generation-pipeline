import time
from collections.abc import Callable
from typing import TypeVar


T = TypeVar("T")


def retry_with_backoff(
    operation: Callable[[int], T],
    attempts: int = 3,
    delay_s: float = 0.25,
) -> T:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return operation(attempt)
        except Exception as exc:
            last_error = exc
            if attempt == attempts:
                break
            time.sleep(delay_s * (2 ** (attempt - 1)))
    assert last_error is not None
    raise last_error

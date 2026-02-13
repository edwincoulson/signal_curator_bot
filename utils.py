from __future__ import annotations

import random
import time
from collections import deque
from functools import wraps
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class RateLimiter:
    def __init__(self, max_calls: int, period_s: float) -> None:
        self.max_calls = max_calls
        self.period_s = period_s
        self.calls: deque[float] = deque()

    def acquire(self) -> None:
        now = time.monotonic()
        while self.calls and now - self.calls[0] > self.period_s:
            self.calls.popleft()
        if len(self.calls) >= self.max_calls:
            sleep_for = self.period_s - (now - self.calls[0])
            if sleep_for > 0:
                time.sleep(sleep_for)
        self.calls.append(time.monotonic())


def retry(attempts: int = 3, base_delay: float = 0.2) -> Callable[[Callable[..., T]], Callable[..., T]]:
    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            last_exc: Exception | None = None
            for attempt in range(1, attempts + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    if attempt == attempts:
                        break
                    jitter = random.uniform(0, base_delay)
                    time.sleep(base_delay * attempt + jitter)
            assert last_exc is not None
            raise last_exc

        return wrapper

    return decorator

"""Counts of what this process has served since it started. Held in memory only."""

import math
from collections import Counter, deque
from threading import Lock

from app.core import clock

SAMPLE = 1000  # how many recent requests the timing figures are taken from


class Metrics:
    def __init__(self) -> None:
        self._lock = Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.started_at = clock.now()
            self._statuses: Counter[str] = Counter()
            self._failures: Counter[str] = Counter()
            self._durations: deque[float] = deque(maxlen=SAMPLE)

    def record(self, route: str, status: int, milliseconds: float) -> None:
        with self._lock:
            self._statuses[f"{status // 100}xx"] += 1
            if status >= 500:
                self._failures[route] += 1
            self._durations.append(milliseconds)

    def snapshot(self) -> dict:
        with self._lock:
            durations = sorted(self._durations)
            return {
                "started_at": self.started_at,
                "requests": sum(self._statuses.values()),
                "by_status": dict(sorted(self._statuses.items())),
                "median_ms": _percentile(durations, 50),
                "p95_ms": _percentile(durations, 95),
                "failing_routes": [
                    {"route": route, "failures": count}
                    for route, count in self._failures.most_common(5)
                ],
            }


def _percentile(ordered: list[float], percent: int) -> float | None:
    """The nearest-rank percentile, or None when nothing has been timed."""
    if not ordered:
        return None
    return round(ordered[max(0, math.ceil(percent / 100 * len(ordered)) - 1)], 1)


metrics = Metrics()

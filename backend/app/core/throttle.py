"""Limits password guessing. Counts are held in memory by this process only.

Attempts are counted per (account, client address) and per client address. There is
deliberately no limit on an account alone, so a stranger cannot lock its owner out.
"""

import math
import time
from collections import deque
from threading import Lock

from app.core.errors import TooManyAttemptsError

WINDOW_SECONDS = 15 * 60
PER_ACCOUNT = 5  # wrong passwords for one account from one address
PER_CLIENT = 30  # wrong passwords from one address, over all accounts
MAX_KEYS = 10_000


class AttemptLimiter:
    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._lock = Lock()
        self._attempts: dict[tuple, deque[float]] = {}

    def reset(self) -> None:
        with self._lock:
            self._attempts.clear()

    def start(self, account: str, client: str) -> None:
        """Count an attempt before the password is checked, or refuse it.

        Counting first means a burst of simultaneous guesses cannot all slip through.
        """
        now = self._clock()
        with self._lock:
            keys = ((("pair", account, client), PER_ACCOUNT), (("client", client), PER_CLIENT))
            for key, limit in keys:
                recent = self._recent(key, now)
                if len(recent) >= limit:
                    wait = math.ceil(recent[0] + WINDOW_SECONDS - now)
                    minutes = math.ceil(wait / 60)
                    raise TooManyAttemptsError(
                        f"Too many wrong passwords. Try again in {minutes} "
                        f"{'minute' if minutes == 1 else 'minutes'}",
                        retry_after=wait,
                    )
            for key, _ in keys:
                self._attempts.setdefault(key, deque()).append(now)
            while len(self._attempts) > MAX_KEYS:
                del self._attempts[next(iter(self._attempts))]

    def succeeded(self, account: str, client: str) -> None:
        """The password was right: forget this account's mistakes, and uncount this try."""
        with self._lock:
            self._attempts.pop(("pair", account, client), None)
            from_client = self._attempts.get(("client", client))
            if from_client:
                from_client.pop()

    def _recent(self, key: tuple, now: float) -> deque[float]:
        attempts = self._attempts.get(key, deque())
        while attempts and attempts[0] <= now - WINDOW_SECONDS:
            attempts.popleft()
        return attempts


limiter = AttemptLimiter()

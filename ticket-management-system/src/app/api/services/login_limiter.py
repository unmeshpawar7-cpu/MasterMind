"""Failed-login limiting (Module 15 stretch task, OWASP A07).

After too many wrong passwords for one username within the window, further attempts get 429 until the
oldest failure leaves the window. The counts live in this process's memory: enough for one server,
and they reset when it restarts. Usernames with no failure left in the window are forgotten.
"""
import math
import time
from collections import deque
from threading import Lock


class LoginLimiter:
    def __init__(self, max_failures: int = 5, window_seconds: int = 900, clock=time.monotonic):
        self.max_failures = max_failures
        self.window = window_seconds
        self.clock = clock
        self._failures: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        """The failures still inside the window (not stored when there are none)."""
        failures = self._failures.get(key, deque())
        while failures and now - failures[0] >= self.window:
            failures.popleft()
        if not failures:
            self._failures.pop(key, None)
        return failures

    def _wait(self, failures: deque[float], now: float) -> int:
        if len(failures) < self.max_failures:
            return 0
        return max(1, math.ceil(self.window - (now - failures[0])))

    def retry_after(self, username: str) -> int:
        """Seconds to wait before the next attempt is allowed; 0 when it is allowed now."""
        with self._lock:
            now = self.clock()
            return self._wait(self._prune(username.lower(), now), now)

    def record_failure(self, username: str) -> None:
        key = username.lower()
        with self._lock:
            now = self.clock()
            self._failures[key] = self._prune(key, now)
            self._failures[key].append(now)

    def claim(self, username: str) -> int:
        """Count an attempt as a failure before the password is checked; reset() undoes it on success.

        Returns the seconds to wait (and counts nothing) when the limit is reached. Checking and counting
        under one lock stops parallel guesses from all slipping past the check.
        """
        key = username.lower()
        with self._lock:
            now = self.clock()
            failures = self._prune(key, now)
            wait = self._wait(failures, now)
            if not wait:
                failures.append(now)
                self._failures[key] = failures
            return wait

    def reset(self, username: str) -> None:
        with self._lock:
            self._failures.pop(username.lower(), None)

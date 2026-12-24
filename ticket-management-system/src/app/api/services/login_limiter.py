"""Failed-login limiting (Module 15 stretch task, OWASP A07).

After too many wrong passwords for one username from one network address within the window, further attempts
from there get 429 until the oldest failure leaves the window. So a stranger's wrong guesses do not lock the
real owner out. All addresses together may fail WIDER times as often, which stops guessing from many places.
The counts live in this process's memory: enough for one server, and they reset when it restarts. Names with
no failure left in the window are forgotten.
"""
import math
import time
from collections import deque
from threading import Lock

WIDER = 10             # one username, all addresses together: this many times max_failures
MAX_KEYS = 10_000      # above this, forget every entry whose window has passed


class LoginLimiter:
    def __init__(self, max_failures: int = 5, window_seconds: int = 900, clock=time.monotonic):
        self.max_failures = max_failures
        self.window = window_seconds
        self.clock = clock
        self._failures: dict[tuple, deque[float]] = {}
        self._lock = Lock()

    def _limits(self, username: str, client: str) -> list[tuple[tuple, int]]:
        """The two counts an attempt belongs to, each with its limit: this address, and every address."""
        name = username.lower()
        return [((name, client), self.max_failures), ((name,), self.max_failures * WIDER)]

    def _prune(self, key: tuple, now: float) -> deque[float]:
        """The failures still inside the window (not stored when there are none)."""
        failures = self._failures.get(key, deque())
        while failures and now - failures[0] >= self.window:
            failures.popleft()
        if not failures:
            self._failures.pop(key, None)
        return failures

    def _wait(self, username: str, client: str, now: float) -> int:
        wait = 0
        for key, limit in self._limits(username, client):
            failures = self._prune(key, now)
            if len(failures) >= limit:
                wait = max(wait, 1, math.ceil(self.window - (now - failures[-limit])))
        return wait

    def _add(self, username: str, client: str, now: float) -> None:
        if len(self._failures) > MAX_KEYS:
            for key in list(self._failures):
                self._prune(key, now)
        for key, _ in self._limits(username, client):
            self._failures.setdefault(key, deque()).append(now)

    def retry_after(self, username: str, client: str = "") -> int:
        """Seconds to wait before the next attempt is allowed; 0 when it is allowed now."""
        with self._lock:
            return self._wait(username, client, self.clock())

    def record_failure(self, username: str, client: str = "") -> None:
        with self._lock:
            self._add(username, client, self.clock())

    def claim(self, username: str, client: str = "") -> int:
        """Count an attempt as a failure before the password is checked; reset() undoes it on success.

        Returns the seconds to wait (and counts nothing) when the limit is reached. Checking and counting
        under one lock stops parallel guesses from all slipping past the check.
        """
        with self._lock:
            now = self.clock()
            wait = self._wait(username, client, now)
            if not wait:
                self._add(username, client, now)
            return wait

    def reset(self, username: str, client: str = "") -> None:
        """The password was right: forget this address's failures, and take them back from the shared count."""
        with self._lock:
            (narrow, _), (wide, _) = self._limits(username, client)
            mine = len(self._failures.pop(narrow, ()))
            shared = self._failures.get(wide, deque())
            for _ in range(min(mine, len(shared))):
                shared.pop()
            if not shared:
                self._failures.pop(wide, None)

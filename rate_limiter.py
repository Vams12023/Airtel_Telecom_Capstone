"""Simple deterministic rolling-window rate limiter for the offline demo."""

from collections import deque
from time import monotonic


class RateLimiter:
    """Allow at most ``max_calls`` within the previous ``window_seconds``.

    The active window is (now - window_seconds, now]. Passing ``timestamp``
    makes the limiter deterministic for tests; omit it to use monotonic time.
    """

    def __init__(self, max_calls=10, window_seconds=60):
        if max_calls <= 0:
            raise ValueError("max_calls must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.max_calls = int(max_calls)
        self.window_seconds = float(window_seconds)
        self._timestamps = deque()

    def allow(self, timestamp=None):
        now = monotonic() if timestamp is None else float(timestamp)
        cutoff = now - self.window_seconds

        # Exclude calls at the exact left boundary: the window is (cutoff, now].
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()

        if len(self._timestamps) >= self.max_calls:
            return False

        self._timestamps.append(now)
        return True

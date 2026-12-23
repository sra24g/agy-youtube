"""Client-side YouTube Data API v3 quota tracker.

Adapted from pauling-ai/youtube-mcp-server (MIT License, Copyright (c) 2026 Pauling Inc.).
"""

from __future__ import annotations

from datetime import date


class QuotaExhaustedError(Exception):
    """Raised when an operation would exceed the daily quota limit."""

    def __init__(self, used: int, limit: int) -> None:
        self.used = used
        self.limit = limit
        super().__init__(
            f"YouTube API quota exhausted: {used}/{limit} units used today. "
            "Resets at midnight Pacific Time."
        )


QUOTA_COSTS = {
    "list": 1,
    "update": 50,
    "video_insert": 1600,
    "thumbnail_set": 50,
}


class QuotaTracker:
    """Tracks daily YouTube Data API v3 unit usage in memory."""

    def __init__(self, daily_limit: int = 10_000) -> None:
        self.daily_limit = daily_limit
        self._used = 0
        self._date = date.today()

    def _reset_if_new_day(self) -> None:
        today = date.today()
        if today != self._date:
            self._used = 0
            self._date = today

    def consume(self, operation: str, count: int = 1) -> int:
        """Consume quota units for an operation and return the cost."""
        self._reset_if_new_day()
        cost = QUOTA_COSTS.get(operation, 1) * count
        if self._used + cost > self.daily_limit:
            raise QuotaExhaustedError(self._used, self.daily_limit)
        self._used += cost
        return cost

    @property
    def used(self) -> int:
        self._reset_if_new_day()
        return self._used

    @property
    def remaining(self) -> int:
        self._reset_if_new_day()
        return self.daily_limit - self._used

    def status(self) -> dict:
        self._reset_if_new_day()
        return {
            "used": self._used,
            "remaining": self.remaining,
            "limit": self.daily_limit,
            "date": str(self._date),
        }

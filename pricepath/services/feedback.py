"""Anonymous, bounded structured feedback: no question, answer, location or IP stored."""
from __future__ import annotations

import time
from pricepath.db import connect

DAILY_LIMIT = 500
RETENTION_DAYS = 90


class FeedbackLimit(Exception):
    pass


def record_feedback(vote_id: str, mode: str, rating: str, now: int | None = None) -> str:
    if mode not in {"ai", "evidence", "history"} or rating not in {"helpful", "not_helpful", "unsupported_cause"}:
        raise ValueError("Unsupported feedback category")
    day = (int(time.time()) if now is None else int(now)) // 86400
    try:
        with connect() as conn:
            conn.execute("DELETE FROM feedback_votes WHERE day < ?", (day - RETENTION_DAYS + 1,))
            conn.execute("DELETE FROM feedback_daily_limits WHERE day < ?", (day - RETENTION_DAYS + 1,))
            created = conn.execute(
                """INSERT INTO feedback_votes (vote_id, day, mode, rating) VALUES (?, ?, ?, ?)
                   ON CONFLICT(vote_id) DO NOTHING RETURNING vote_id""",
                (vote_id, day, mode, rating),
            ).fetchone()
            if not created:
                return "duplicate"
            counted = conn.execute(
                """INSERT INTO feedback_daily_limits (day, vote_count) VALUES (?, 1)
                   ON CONFLICT(day) DO UPDATE SET vote_count=feedback_daily_limits.vote_count+1
                   WHERE feedback_daily_limits.vote_count < ? RETURNING vote_count""",
                (day, DAILY_LIMIT),
            ).fetchone()
            if not counted:
                raise FeedbackLimit()
        return "recorded"
    except FeedbackLimit:
        return "limited"

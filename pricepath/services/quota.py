"""Atomic fixed-window explanation quotas shared across application instances."""
from __future__ import annotations
import hashlib
import hmac
import time
from pricepath.db import connect

class QuotaExceeded(Exception):
    pass

def consume_explanation_quota(client_key: str, secret: str, per_minute: int=8,
                              daily_limit: int=200, now: int | None=None) -> bool:
    epoch = int(time.time()) if now is None else int(now)
    minute, day = epoch//60, epoch//86400
    digest = hmac.new(secret.encode(), f"{day}:{client_key}".encode(), hashlib.sha256).hexdigest()
    if per_minute < 1 or daily_limit < 1:
        return False
    def consume(conn, bucket, limit, expiry):
        result=conn.execute(
            """INSERT INTO ai_request_buckets (bucket, request_count, expires_at)
               VALUES (?, 1, ?) ON CONFLICT(bucket) DO UPDATE
               SET request_count=ai_request_buckets.request_count+1
               WHERE ai_request_buckets.request_count < ?
               RETURNING request_count""",(bucket,expiry,limit)).fetchone()
        if result is None:
            raise QuotaExceeded()
    try:
        with connect() as conn:
            conn.execute("DELETE FROM ai_request_buckets WHERE expires_at <= ?",(epoch,))
            consume(conn,f"minute:{minute}:{digest}", per_minute,(minute+1)*60)
            consume(conn,f"day:{day}",daily_limit,(day+1)*86400)
        return True
    except QuotaExceeded:
        return False

"""Opt-in integration test for an isolated, disposable PostgreSQL instance only."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from urllib.parse import urlparse

import pytest

from pricepath import db
from pricepath.services.quota import consume_explanation_quota
from pricepath.services.sync_slot import acquire_sync_slot, release_sync_slot

URL = os.getenv("PRICEPATH_TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Disposable PostgreSQL CI service not configured")


def test_postgres_schema_upserts_quota_and_refresh_lease(monkeypatch):
    import psycopg
    address = urlparse(URL)
    assert address.hostname in {"127.0.0.1", "localhost"} and address.path == "/pricepath_test"
    original = psycopg.connect
    # The fixture service is isolated on loopback and does not have TLS enabled.
    # Production database connections still require TLS; never pass a production URL.
    def fixture_connect(url, **kwargs):
        assert url == URL
        assert kwargs["sslmode"] == "require"
        kwargs["sslmode"] = "disable"
        return original(url, **kwargs)
    monkeypatch.setattr(psycopg, "connect", fixture_connect)
    monkeypatch.setattr(db, "settings", replace(db.settings, database_url=URL))
    db.init_db()
    db.init_db()
    record = {"source":"INTEGRATION_FIXTURE", "source_record_id":"test1", "observed_date":"2026-12-25",
              "commodity":"Onion", "geography":"TEST_FIXTURE", "price_type":"retail",
              "price_value":51.25, "source_unit":"1 kg", "base_unit":"kg", "market_level":"test", "is_simulated":True}
    assert db.insert_observations([record]) == (1,1)
    assert db.insert_observations([{**record, "price_value":52.5}]) == (1,1)
    rows = db.fetch_all("SELECT price_value, is_simulated FROM price_observations")
    assert rows == [{"price_value":52.5, "is_simulated":1}]
    run_id = db.start_source_run("INTEGRATION_FIXTURE", db.utc_now(), {"sync_id":"integration"})
    db.finish_source_run(run_id, "success", 1, 1)
    assert db.fetch_all("SELECT status FROM source_runs") == [{"status":"success"}]
    now = 1780000000
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: consume_explanation_quota("test", "test-only", per_minute=4, daily_limit=6, now=now), range(12)))
    assert sum(results) == 4
    assert consume_explanation_quota("other","test-only",daily_limit=6,now=now)
    assert consume_explanation_quota("other","test-only",daily_limit=6,now=now)
    assert not consume_explanation_quota("third","test-only",daily_limit=6,now=now)
    with ThreadPoolExecutor(max_workers=6) as pool:
        slots = list(pool.map(lambda n: acquire_sync_slot(f"test-{n}", now),range(12)))
    assert slots.count("acquired") == 1
    release_sync_slot(f"test-{slots.index('acquired')}")
    from pricepath.services.feedback import record_feedback
    from uuid import uuid4
    vote = str(uuid4())
    assert record_feedback(vote, "ai", "helpful", now) == "recorded"
    assert record_feedback(vote, "ai", "helpful", now) == "duplicate"

from concurrent.futures import ThreadPoolExecutor

from pricepath import db
from pricepath.services.sync_slot import acquire_sync_slot, release_sync_slot, latest_slot_id, LEASE_SECONDS


def test_shared_slot_concurrency_cooldown_and_expiry(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "database_path", lambda: tmp_path / "slot.db")
    db.init_db()
    now = 1780000000
    ids = [f"run-{n}" for n in range(12)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(lambda id: acquire_sync_slot(id, now), ids))
    assert statuses.count("acquired") == 1
    assert statuses.count("running") == 11
    first = ids[statuses.index("acquired")]
    assert latest_slot_id() == first
    release_sync_slot("wrong-worker")
    assert acquire_sync_slot("new", now+601) == "running"
    release_sync_slot(first)
    assert acquire_sync_slot("new", now+599) == "cooldown"
    assert acquire_sync_slot("new", now+601) == "acquired"
    assert acquire_sync_slot("fallback", now+601+LEASE_SECONDS) == "acquired"
    release_sync_slot("new")
    assert acquire_sync_slot("late", now+602+LEASE_SECONDS) == "running"
    assert latest_slot_id() == "fallback"

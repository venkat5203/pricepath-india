from concurrent.futures import ThreadPoolExecutor
from pricepath import db
from pricepath.services.quota import consume_explanation_quota

def test_shared_quota_atomic_global_and_minute(monkeypatch,tmp_path):
    monkeypatch.setattr(db,"database_path",lambda:tmp_path/"quota.db")
    db.init_db()
    now=1780000000
    with ThreadPoolExecutor(max_workers=6) as pool:
        attempts=list(pool.map(lambda _:consume_explanation_quota("test-client","secret",per_minute=3,daily_limit=5,now=now),range(10)))
    assert sum(attempts)==3
    assert consume_explanation_quota("different","secret",daily_limit=5,now=now)
    assert consume_explanation_quota("other","secret",daily_limit=5,now=now)
    assert not consume_explanation_quota("fresh-client","secret",daily_limit=5,now=now)
    assert consume_explanation_quota("test-client","secret",daily_limit=5,now=now+86400)
    rows=db.fetch_all("SELECT bucket FROM ai_request_buckets")
    assert all("test-client" not in row["bucket"] for row in rows)

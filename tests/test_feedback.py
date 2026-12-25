from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from pricepath import api, db
from pricepath.services import feedback


def test_feedback_dedup_and_global_limit(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "database_path", lambda: tmp_path / "feedback.db")
    monkeypatch.setattr(feedback, "DAILY_LIMIT", 3)
    db.init_db()
    now = 1780000000
    ids = [str(uuid4()) for _ in range(12)]
    with ThreadPoolExecutor(max_workers=6) as executor:
        results = list(executor.map(lambda vote_id: feedback.record_feedback(vote_id,"ai","helpful",now), ids))
    assert results.count("recorded") == 3
    assert results.count("limited") == 9
    accepted = ids[results.index("recorded")]
    assert feedback.record_feedback(accepted,"ai","not_helpful",now) == "duplicate"
    rows = db.fetch_all("SELECT * FROM feedback_votes")
    assert len(rows) == 3 and all(set(row) == {"vote_id","day","mode","rating"} for row in rows)
    assert feedback.record_feedback(str(uuid4()),"history","unsupported_cause",now+91*86400) == "recorded"
    assert len(db.fetch_all("SELECT * FROM feedback_votes")) == 1


def test_feedback_endpoint_requires_bridge_and_valid_id(monkeypatch):
    monkeypatch.setattr(api,"settings",SimpleNamespace(ai_explain_bridge_token="test"))
    request = api.FeedbackRequest(vote_id=uuid4(),mode="evidence",rating="helpful")
    with pytest.raises(HTTPException) as exc:
        api.feedback(request, None)
    assert exc.value.status_code == 401
    monkeypatch.setattr(api,"record_feedback",lambda *_: "recorded")
    assert api.feedback(request,"test") == {"status":"recorded"}

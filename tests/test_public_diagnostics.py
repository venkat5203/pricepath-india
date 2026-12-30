import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pricepath import api


def test_public_source_diagnostics_do_not_expose_credentials(monkeypatch):
    upstream = {"id":1, "source":"DOCA_RETAIL", "status":"failed",
                "error_message":"https://example.invalid?api_key=SECRET-TOKEN", "details_json":
                json.dumps({"sync_id":"run","message":"Bearer PRIVATE","duration_ms":50,"authorization":"PRIVATE"})}
    monkeypatch.setattr(api,"fetch_all",lambda *_: [upstream])
    row = api.source_runs()[0]
    payload = json.dumps(row)
    assert "SECRET-TOKEN" not in payload and "PRIVATE" not in payload
    assert json.loads(row["details_json"])["sync_id"] == "run"
    issue = {"id":1,"description":"Failed with secret URL PRIVATE","issue_type":"source_fetch_error"}
    monkeypatch.setattr(api,"fetch_all",lambda *_: [issue])
    assert "PRIVATE" not in json.dumps(api.quality_issues())


def test_admin_fails_closed_on_hosted_database(monkeypatch):
    monkeypatch.setattr(api,"settings",SimpleNamespace(api_write_token="",database_url="postgresql://example.invalid"))
    with pytest.raises(HTTPException) as exc:
        api.require_write_token(None)
    assert exc.value.status_code == 503


def test_interrupted_sync_does_not_poll_forever(monkeypatch):
    monkeypatch.setattr(api,"fetch_all",lambda *_: [])
    monkeypatch.setattr(api,"settings",SimpleNamespace(ceda_enabled=False,ceda_arrivals_enabled=False))
    monkeypatch.setattr(api,"slot_state",lambda _: "interrupted")
    assert api.sync_status("interrupted")["status"] == "complete_with_errors"

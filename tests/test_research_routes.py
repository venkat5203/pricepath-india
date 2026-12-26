from fastapi.testclient import TestClient
from pricepath import api, db
from dataclasses import replace

def test_research_routes_fail_closed_on_empty_database(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "database_path", lambda: tmp_path / "research.db")
    monkeypatch.setattr(api, "settings", replace(api.settings, seed_demo_data=False, auto_sync_on_start=False))
    with TestClient(api.app) as client:
        for endpoint in ("nardl", "recovery"):
            response = client.get(f"/analytics/{endpoint}", params={"commodity":"Onion", "geography":"Telangana"})
            assert response.status_code == 200
            assert response.json()["status"] == "insufficient_data"
            invalid = client.get(f"/analytics/{endpoint}", params={"commodity":"Onion", "geography":"Telangana", "source":"all"})
            assert invalid.status_code == 422

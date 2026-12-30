import json
from types import SimpleNamespace

from pricepath import api


def test_sync_status_explains_running_and_finished_sources(monkeypatch):
    monkeypatch.setattr(api, "slot_state", lambda sync_id: None)
    rows = [
        {
            "id": 14,
            "source": "DOCA_RETAIL",
            "status": "success",
            "started_at": "2026-12-09T10:00:00+00:00",
            "finished_at": "2026-12-09T10:00:02+00:00",
            "records_received": 16,
            "records_saved": 16,
            "error_message": "",
            "details_json": json.dumps({
                "sync_id": "run-123",
                "first_observed_date": "2026-12-01",
                "last_observed_date": "2026-12-08",
                "duration_ms": 2000,
            }),
        },
        {
            "id": 15,
            "source": "DOCA_WHOLESALE",
            "status": "running",
            "started_at": "2026-12-09T10:00:02+00:00",
            "finished_at": None,
            "records_received": 0,
            "records_saved": 0,
            "error_message": "",
            "details_json": json.dumps({"sync_id": "run-123"}),
        },
    ]
    monkeypatch.setattr(api, "fetch_all", lambda query: rows)
    monkeypatch.setattr(api, "settings", SimpleNamespace(
        ceda_enabled=True,
        ceda_arrivals_enabled=True,
    ))

    result = api.sync_status("run-123")

    assert result["status"] == "running"
    assert result["expected_sources"] == [
        "DOCA_RETAIL",
        "DOCA_WHOLESALE",
        "CEDA_AGMARKNET_PRICES",
        "CEDA_AGMARKNET_ARRIVALS",
    ]
    assert result["completed_sources"] == 1
    assert result["total_sources"] == 4
    assert result["progress_percent"] == 25
    assert result["sources"][0]["last_observed_date"] == "2026-12-08"
    assert result["sources"][1]["status"] == "running"


def test_sync_status_reports_complete_with_source_errors(monkeypatch):
    names = ["DOCA_RETAIL", "DOCA_WHOLESALE", "CEDA_AGMARKNET_PRICES", "CEDA_AGMARKNET_ARRIVALS"]
    rows = [{
        "id": i + 1,
        "source": name,
        "status": "failed" if name == "CEDA_AGMARKNET_PRICES" else "success",
        "started_at": "2026-12-09T10:00:00+00:00",
        "finished_at": "2026-12-09T10:00:02+00:00",
        "records_received": 0,
        "records_saved": 0,
        "error_message": "Upstream timeout" if name == "CEDA_AGMARKNET_PRICES" else "",
        "details_json": json.dumps({"sync_id": "run-456"}),
    } for i, name in enumerate(names)]
    monkeypatch.setattr(api, "fetch_all", lambda query: rows)
    monkeypatch.setattr(api, "settings", SimpleNamespace(
        ceda_enabled=True,
        ceda_arrivals_enabled=True,
    ))

    result = api.sync_status("run-456")

    assert result["status"] == "complete_with_errors"
    assert result["completed_sources"] == 4
    assert result["progress_percent"] == 100
    failed = next(item for item in result["sources"] if item["status"] == "failed")
    assert failed["error_message"] == "Upstream timeout"


def test_latest_sync_status_returns_the_most_recent_group(monkeypatch):
    monkeypatch.setattr(api, "latest_slot_id", lambda: None)
    rows = [
        {"details_json": json.dumps({"sync_id": "latest-run"})},
        {"details_json": json.dumps({"sync_id": "older-run"})},
    ]
    monkeypatch.setattr(api, "fetch_all", lambda query: rows)
    monkeypatch.setattr(api, "sync_status", lambda sync_id: {"sync_id": sync_id, "status": "running"})

    result = api.latest_sync_status()

    assert result == {"sync_id": "latest-run", "status": "running"}


def test_latest_sync_status_is_idle_without_prior_runs(monkeypatch):
    monkeypatch.setattr(api, "latest_slot_id", lambda: None)
    monkeypatch.setattr(api, "fetch_all", lambda query: [])
    monkeypatch.setattr(api, "settings", SimpleNamespace(
        ceda_enabled=False,
        ceda_arrivals_enabled=False,
    ))

    result = api.latest_sync_status()

    assert result["sync_id"] is None
    assert result["status"] == "idle"


def test_sync_endpoint_returns_immediately_and_schedules_worker(monkeypatch):
    import asyncio
    from fastapi import BackgroundTasks

    calls = []
    monkeypatch.setattr(api, "settings", SimpleNamespace(
        ceda_enabled=False,
        ceda_arrivals_enabled=False,
    ))
    monkeypatch.setattr(api, "run_sync", lambda sync_id=None: calls.append(sync_id))
    background_tasks = BackgroundTasks()
    monkeypatch.setattr(api, "acquire_sync_slot", lambda sync_id: "acquired")
    monkeypatch.setattr(api, "release_sync_slot", lambda sync_id: None)

    result = api.sync(background_tasks)

    assert result["status"] == "queued"
    assert result["sync_id"]
    assert result["expected_sources"] == ["DOCA_RETAIL", "DOCA_WHOLESALE"]
    assert calls == []

    asyncio.run(background_tasks())

    assert calls == [result["sync_id"]]
    assert api._sync_lock.acquire(blocking=False)
    api._sync_lock.release()

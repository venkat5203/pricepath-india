import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from pricepath import api
from pricepath.config import settings


def test_write_token_is_required_when_configured():
    previous = settings.api_write_token
    object.__setattr__(settings, "api_write_token", "test-secret-token")
    try:
        with pytest.raises(HTTPException) as exc:
            api.require_write_token(None)
        assert exc.value.status_code == 401
        assert api.require_write_token("test-secret-token") is None
    finally:
        object.__setattr__(settings, "api_write_token", previous)


def test_cors_preflight_allows_local_frontend_origin():
    client = TestClient(api.app)
    response = client.options(
        "/sync",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-pricepath-write-token",
        },
    )
    client.close()
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"

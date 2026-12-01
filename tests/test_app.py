"""Automated API, authentication, and logging tests for Hay or Neigh."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_hay_or_neigh.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    with TestClient(app) as c:
        yield c


def test_health_and_static_horse_photos(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["horses_loaded"] == 12
    assert body["users_registered"] >= 1

    photo = client.get("/static/images/horses/1_clydesdale.jpg")
    assert photo.status_code == 200
    assert photo.headers["content-type"].startswith("image/")


def test_auth_required_for_protected_routes(client: TestClient):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/horses").status_code == 401
    assert client.post("/api/swipe", json={"horse_id": 1, "direction": "hay"}).status_code == 401


def test_register_login_logout_flow(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "rider_jane",
            "password": "secretpassword",
            "display_name": "Jane Rider",
            "favorite_breed": "Arabian",
        },
    )
    assert reg.status_code == 201
    assert client.get("/api/auth/me").json()["user"]["username"] == "rider_jane"

    # Duplicate username rejected
    dup = client.post(
        "/api/auth/register",
        json={"username": "rider_jane", "password": "otherpassword", "display_name": "Clone"},
    )
    assert dup.status_code == 409

    # Logout and bad password rejected
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"username": "rider_jane", "password": "wrong"}).status_code == 401

    # Valid login succeeds
    assert client.post("/api/auth/login", json={"username": "rider_jane", "password": "secretpassword"}).status_code == 200


def test_swipe_match_reset_and_structured_logging(client: TestClient):
    assert client.post("/api/auth/login", json={"username": "demo", "password": "hay12345"}).status_code == 200

    horses = client.get("/api/horses").json()["horses"]
    assert len(horses) == 12

    captured: list[str] = []

    class CaptureHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(record.getMessage())

    app_logger = logging.getLogger("hay_or_neigh")
    handler = CaptureHandler()
    app_logger.addHandler(handler)
    try:
        res = client.post("/api/swipe", json={"horse_id": 1, "direction": "hay"})
        assert res.status_code == 200
        assert res.json()["matched"] is True
    finally:
        app_logger.removeHandler(handler)

    # Structured JSON swipe event was logged
    events = [json.loads(line) for line in captured]
    assert any(e.get("event") == "swipe" and e.get("horse_id") == 1 for e in events)

    # Matches and reset work per user
    assert len(client.get("/api/matches").json()["matches"]) == 1
    assert client.post("/api/reset").json()["swipes_cleared"] == 1
    assert len(client.get("/api/horses").json()["horses"]) == 12

"""Automated API, authentication, profile photo, and matching tests for Hay or Neigh."""

from __future__ import annotations

import base64
import json
import logging

import pytest
from fastapi.testclient import TestClient

import app.main as app_main
from app.main import app

# Minimal valid 1x1 PNG encoded as a base64 data URL for test uploads
SAMPLE_PNG_DATA_URL = (
    "data:image/png;base64,"
    + base64.b64encode(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    ).decode()
)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_hay_or_neigh.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    with TestClient(app) as c:
        yield c


def _register_user(client: TestClient, username: str, display_name: str, breed: str = "Arabian"):
    return client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "secretpassword",
            "display_name": display_name,
            "age": 5,
            "breed": breed,
            "location": "Fairmount Park",
            "bio": f"Hi from {display_name}!",
            "avatar_data": SAMPLE_PNG_DATA_URL,
        },
    )


def test_health_stats_include_defaults_and_no_demo_login(client: TestClient):
    health = client.get("/health").json()
    assert health["status"] == "healthy"
    assert health["total_members"] == 12
    assert health["signed_up_users"] == 0

    stats = client.get("/api/stats").json()
    assert stats["total_users"] == 12

    index_html = client.get("/").text
    assert "Quick Demo Login" not in index_html

    photo = client.get("/static/images/horses/1_clydesdale.jpg")
    assert photo.status_code == 200
    assert photo.headers["content-type"].startswith("image/")


def test_auth_required_for_protected_routes(client: TestClient):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/horses").status_code == 401
    assert client.post("/api/swipe", json={"horse_id": 1, "direction": "hay"}).status_code == 401


def test_signup_with_photo_visible_to_other_users_and_increments_members(client: TestClient):
    # User 1 signs up with a profile picture
    reg1 = _register_user(client, "alice_horse", "Alice Stallion", "Friesian")
    assert reg1.status_code == 201
    avatar_url = reg1.json()["user"]["avatar_url"]
    assert avatar_url.startswith("/uploads/")

    # Uploaded profile picture is served
    img_resp = client.get(avatar_url)
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"].startswith("image/")

    # Member count now includes the 12 defaults + Alice = 13
    assert client.get("/api/stats").json()["total_users"] == 13

    # Alice does NOT see herself in her own deck (only the 12 default horses)
    alice_deck = client.get("/api/horses").json()["horses"]
    assert len(alice_deck) == 12
    assert all(h["name"] != "Alice Stallion" for h in alice_deck)

    # Logout and register User 2 (Bob)
    assert client.post("/api/auth/logout").status_code == 200
    reg2 = _register_user(client, "bob_pony", "Bob Pony", "Mustang")
    assert reg2.status_code == 201

    # Member count is now 12 defaults + Alice + Bob = 14
    assert client.get("/api/stats").json()["total_users"] == 14

    # Bob DOES see Alice (with her uploaded photo) at the top of his deck, and not himself
    bob_deck = client.get("/api/horses").json()["horses"]
    assert len(bob_deck) == 13
    assert bob_deck[0]["name"] == "Alice Stallion"
    assert bob_deck[0]["image_url"] == avatar_url
    assert all(h["name"] != "Bob Pony" for h in bob_deck)


def test_random_swipe_back_matching_and_logging(client: TestClient, monkeypatch):
    assert _register_user(client, "rider_sam", "Sam").status_code == 201

    captured: list[str] = []

    class CaptureHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(record.getMessage())

    app_logger = logging.getLogger("hay_or_neigh")
    handler = CaptureHandler()
    app_logger.addHandler(handler)
    try:
        # Force random swipe-back -> match
        monkeypatch.setattr(app_main.random, "random", lambda: 0.1)
        res_match = client.post("/api/swipe", json={"horse_id": 1, "direction": "hay"})
        assert res_match.status_code == 200
        assert res_match.json()["matched"] is True

        # Force random no swipe-back -> no match even on "hay"
        monkeypatch.setattr(app_main.random, "random", lambda: 0.99)
        res_no_match = client.post("/api/swipe", json={"horse_id": 2, "direction": "hay"})
        assert res_no_match.status_code == 200
        assert res_no_match.json()["matched"] is False
    finally:
        app_logger.removeHandler(handler)

    events = [json.loads(line) for line in captured]
    assert any(e.get("event") == "swipe" and e.get("matched") is True for e in events)
    assert any(e.get("event") == "swipe" and e.get("matched") is False for e in events)

    assert len(client.get("/api/matches").json()["matches"]) == 1
    assert client.post("/api/reset").json()["swipes_cleared"] == 2

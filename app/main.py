"""Hay or Neigh — FastAPI backend with user accounts, real horse photos, and JSON logging."""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import sqlite3
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.db import get_conn, hash_password, run_migrations_and_seed, verify_password

APP_VERSION = os.environ.get("APP_VERSION", "1.0.0")
ENV_NAME = os.environ.get("ENVIRONMENT", "local")
STATIC_DIR = Path(__file__).parent / "static"
SESSION_COOKIE_NAME = "hay_or_neigh_session"
USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")

# Structured JSON logger to stdout (shipped centrally to CloudWatch Logs by ECS)
logger = logging.getLogger("hay_or_neigh")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.propagate = False


def log_json(event: str, **fields: object) -> None:
    payload = {
        "event": event,
        "env": ENV_NAME,
        "version": APP_VERSION,
        "timestamp_ms": int(time.time() * 1000),
        **fields,
    }
    logger.info(json.dumps(payload))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    horse_count = run_migrations_and_seed()
    log_json("startup", horses_seeded=horse_count)
    yield
    log_json("shutdown")


app = FastAPI(title="Hay or Neigh", version=APP_VERSION, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    path = request.url.path
    if path != "/health" and not path.startswith("/static/"):
        log_json(
            "http_request",
            method=request.method,
            path=path,
            status=response.status_code,
            duration_ms=duration_ms,
        )
    return response


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=6, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=64)
    favorite_breed: str = Field(default="Any Breed", max_length=64)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=32)
    password: str = Field(..., min_length=1, max_length=128)


class SwipeRequest(BaseModel):
    horse_id: int = Field(..., ge=1)
    direction: Literal["hay", "neigh"]


def _extract_token(request: Request) -> str | None:
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip() or None
    return None


def _create_session(conn: sqlite3.Connection, user_id: int, response: Response) -> str:
    token = secrets.token_hex(32)
    conn.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user_id))
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
        path="/",
    )
    return token


def _serialize_user(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "favorite_breed": row["favorite_breed"],
        "created_at": row["created_at"],
    }


def get_current_user(request: Request) -> dict[str, object]:
    token = _extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username, u.display_name, u.favorite_breed, u.created_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return _serialize_user(row)


@app.get("/", response_class=HTMLResponse)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health():
    with get_conn() as conn:
        horse_count = conn.execute("SELECT COUNT(*) AS c FROM horses").fetchone()["c"]
        user_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    return {
        "status": "healthy",
        "db": "ok",
        "horses_loaded": horse_count,
        "users_registered": user_count,
        "version": APP_VERSION,
        "environment": ENV_NAME,
    }


@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterRequest, response: Response):
    username = payload.username.strip().lower()
    if not USERNAME_PATTERN.match(username):
        raise HTTPException(
            status_code=400,
            detail="Username must be 3-32 characters (letters, numbers, _, ., -)",
        )
    pw_hash, pw_salt = hash_password(payload.password)

    with get_conn() as conn:
        if conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone():
            raise HTTPException(status_code=409, detail="Username is already taken")

        cur = conn.execute(
            """
            INSERT INTO users (username, display_name, favorite_breed, password_hash, password_salt)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                username,
                payload.display_name.strip(),
                payload.favorite_breed.strip() or "Any Breed",
                pw_hash,
                pw_salt,
            ),
        )
        user_id = int(cur.lastrowid)
        user_row = conn.execute(
            "SELECT id, username, display_name, favorite_breed, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        token = _create_session(conn, user_id, response)

    log_json("user_registered", username=username, user_id=user_id)
    return {"user": _serialize_user(user_row), "token": token}


@app.post("/api/auth/login")
def login(payload: LoginRequest, response: Response):
    username = payload.username.strip().lower()
    with get_conn() as conn:
        user_row = conn.execute(
            """
            SELECT id, username, display_name, favorite_breed, password_hash, password_salt, created_at
            FROM users
            WHERE username = ?
            """,
            (username,),
        ).fetchone()
        if user_row is None or not verify_password(
            payload.password, user_row["password_hash"], user_row["password_salt"]
        ):
            raise HTTPException(status_code=401, detail="Invalid username or password")

        token = _create_session(conn, int(user_row["id"]), response)

    log_json("user_login", username=username, user_id=user_row["id"])
    return {"user": _serialize_user(user_row), "token": token}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    token = _extract_token(request)
    if token:
        with get_conn() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@app.get("/api/auth/me")
def me(user: dict[str, object] = Depends(get_current_user)):
    return {"user": user}


@app.get("/api/horses")
def list_horses(
    include_swiped: bool = Query(default=False),
    user: dict[str, object] = Depends(get_current_user),
):
    with get_conn() as conn:
        if include_swiped:
            rows = conn.execute(
                "SELECT id, name, age, breed, hands, location, bio, image_url FROM horses ORDER BY id"
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT h.id, h.name, h.age, h.breed, h.hands, h.location, h.bio, h.image_url
                FROM horses h
                WHERE h.id NOT IN (
                    SELECT horse_id FROM swipes WHERE user_id = ?
                )
                ORDER BY h.id
                """,
                (user["id"],),
            ).fetchall()

    return {"horses": [dict(r) for r in rows]}


@app.post("/api/swipe")
def record_swipe(
    payload: SwipeRequest,
    user: dict[str, object] = Depends(get_current_user),
):
    with get_conn() as conn:
        horse = conn.execute(
            "SELECT id, name, breed, match_line, likes_you, image_url FROM horses WHERE id = ?",
            (payload.horse_id,),
        ).fetchone()
        if horse is None:
            raise HTTPException(status_code=404, detail="Horse not found in the stable")

        matched = payload.direction == "hay" and bool(horse["likes_you"])
        conn.execute(
            """
            INSERT INTO swipes (user_id, horse_id, direction, matched)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, horse_id) DO UPDATE SET
                direction=excluded.direction,
                matched=excluded.matched,
                created_at=CURRENT_TIMESTAMP
            """,
            (user["id"], payload.horse_id, payload.direction, 1 if matched else 0),
        )

    log_json(
        "swipe",
        username=user["username"],
        horse_id=horse["id"],
        horse_name=horse["name"],
        breed=horse["breed"],
        direction=payload.direction,
        matched=matched,
    )

    return {
        "horse_id": horse["id"],
        "horse_name": horse["name"],
        "direction": payload.direction,
        "matched": matched,
        "match_line": horse["match_line"] if matched else None,
        "image_url": horse["image_url"] if matched else None,
    }


@app.get("/api/matches")
def get_matches(user: dict[str, object] = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT h.id, h.name, h.age, h.breed, h.hands, h.location, h.match_line, h.image_url, s.created_at
            FROM swipes s
            JOIN horses h ON h.id = s.horse_id
            WHERE s.user_id = ? AND s.matched = 1
            ORDER BY s.created_at DESC, s.id DESC
            """,
            (user["id"],),
        ).fetchall()
    return {"matches": [dict(r) for r in rows]}


@app.post("/api/reset")
def reset_deck(user: dict[str, object] = Depends(get_current_user)):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM swipes WHERE user_id = ?", (user["id"],))
        deleted = cur.rowcount
    log_json("deck_reset", username=user["username"], swipes_cleared=deleted)
    return {"status": "reset", "swipes_cleared": deleted}


@app.get("/api/stats")
def get_stats():
    with get_conn() as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_swipes,
                COALESCE(SUM(CASE WHEN direction = 'hay' THEN 1 ELSE 0 END), 0) AS hay_swipes,
                COALESCE(SUM(CASE WHEN direction = 'neigh' THEN 1 ELSE 0 END), 0) AS neigh_swipes,
                COALESCE(SUM(matched), 0) AS total_matches
            FROM swipes
            """
        ).fetchone()
        total_users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        top_horse = conn.execute(
            """
            SELECT h.name, h.breed, COUNT(*) AS hay_count
            FROM swipes s
            JOIN horses h ON h.id = s.horse_id
            WHERE s.direction = 'hay'
            GROUP BY h.id
            ORDER BY hay_count DESC, h.id ASC
            LIMIT 1
            """
        ).fetchone()

    hay = int(totals["hay_swipes"])
    matches = int(totals["total_matches"])
    match_rate = round((matches / hay) * 100, 1) if hay > 0 else 0.0

    return {
        "total_swipes": int(totals["total_swipes"]),
        "hay_swipes": hay,
        "neigh_swipes": int(totals["neigh_swipes"]),
        "total_matches": matches,
        "total_users": int(total_users),
        "match_rate_pct": match_rate,
        "top_horse": dict(top_horse) if top_horse else None,
        "version": APP_VERSION,
        "environment": ENV_NAME,
    }

"""SQLite database layer with versioned migrations, user accounts, and profile seeding."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.horses_data import SEED_HORSES

DEFAULT_DB_PATH = os.environ.get("DB_PATH", "/tmp/hay_or_neigh.db")
PBKDF2_ITERATIONS = 120_000


def get_db_path() -> str:
    return os.environ.get("DB_PATH", DEFAULT_DB_PATH)


def get_upload_dir() -> Path:
    upload_dir = Path(get_db_path()).parent / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        PBKDF2_ITERATIONS,
    )
    return dk.hex(), salt_hex


def verify_password(password: str, password_hash: str, salt_hex: str) -> bool:
    computed, _ = hash_password(password, salt=salt_hex)
    return hmac.compare_digest(computed, password_hash)


@contextmanager
def get_conn(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or get_db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


MIGRATIONS: list[tuple[int, str, str]] = [
    (
        1,
        "create_users_sessions_horses_and_swipes",
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            display_name TEXT NOT NULL,
            favorite_breed TEXT NOT NULL DEFAULT 'Any Breed',
            avatar_url TEXT NOT NULL DEFAULT '',
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS horses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            is_default INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            age INTEGER NOT NULL,
            breed TEXT NOT NULL,
            hands REAL NOT NULL,
            location TEXT NOT NULL,
            bio TEXT NOT NULL,
            match_line TEXT NOT NULL,
            image_url TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS swipes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            horse_id INTEGER NOT NULL REFERENCES horses(id) ON DELETE CASCADE,
            direction TEXT NOT NULL CHECK(direction IN ('hay', 'neigh')),
            matched INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, horse_id)
        );

        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
        CREATE INDEX IF NOT EXISTS idx_swipes_user ON swipes(user_id);
        CREATE INDEX IF NOT EXISTS idx_swipes_horse ON swipes(horse_id);
        """,
    ),
]


def run_migrations_and_seed(db_path: str | None = None) -> int:
    """Apply pending SQL migrations idempotently and seed the 12 default horse profiles."""
    with get_conn(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        applied = {
            row["version"]
            for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }

        for version, name, sql in MIGRATIONS:
            if version not in applied:
                conn.executescript(sql)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
                    (version, name),
                )

        # Deterministic idempotent upsert of the 12 default horses
        for h in SEED_HORSES:
            conn.execute(
                """
                INSERT INTO horses (id, owner_user_id, is_default, name, age, breed, hands, location, bio, match_line, image_url)
                VALUES (?, NULL, 1, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    age=excluded.age,
                    breed=excluded.breed,
                    hands=excluded.hands,
                    location=excluded.location,
                    bio=excluded.bio,
                    match_line=excluded.match_line,
                    image_url=excluded.image_url
                """,
                (
                    h["id"],
                    h["name"],
                    h["age"],
                    h["breed"],
                    h["hands"],
                    h["location"],
                    h["bio"],
                    h["match_line"],
                    h["image_url"],
                ),
            )

        count = conn.execute("SELECT COUNT(*) AS c FROM horses").fetchone()["c"]
        return int(count)

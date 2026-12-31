"""TTL-based SQLite response cache (default zero-dependency backend)."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class SQLiteCache:
    """Thread-safe key-value cache backed by SQLite with per-entry TTL."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        default_ttl: int | None = None,
    ) -> None:
        self.db_path = Path(
            db_path or os.getenv("PHONE_OSINT_CACHE_DB", ".phone_osint_cache.sqlite3")
        )
        self.default_ttl = (
            default_ttl
            if default_ttl is not None
            else int(os.getenv("PHONE_OSINT_CACHE_TTL", "86400"))
        )
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS engine_cache (
                    cache_key TEXT PRIMARY KEY,
                    engine TEXT NOT NULL,
                    e164 TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    @staticmethod
    def make_key(engine: str, e164: str) -> str:
        return f"{engine}:{e164}"

    def get(self, engine: str, e164: str) -> dict[str, Any] | None:
        key = self.make_key(engine, e164)
        now = time.time()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload, expires_at FROM engine_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
            if not row:
                return None
            payload, expires_at = row
            if expires_at < now:
                conn.execute("DELETE FROM engine_cache WHERE cache_key = ?", (key,))
                conn.commit()
                return None
            return json.loads(payload)

    def set(
        self,
        engine: str,
        e164: str,
        payload: dict[str, Any],
        ttl: int | None = None,
    ) -> None:
        key = self.make_key(engine, e164)
        expires_at = time.time() + (self.default_ttl if ttl is None else ttl)
        encoded = json.dumps(payload, ensure_ascii=True)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO engine_cache (cache_key, engine, e164, payload, expires_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload = excluded.payload,
                    expires_at = excluded.expires_at
                """,
                (key, engine, e164, encoded, expires_at),
            )
            conn.commit()

    def clear_expired(self) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM engine_cache WHERE expires_at < ?",
                (time.time(),),
            )
            conn.commit()
            return cur.rowcount

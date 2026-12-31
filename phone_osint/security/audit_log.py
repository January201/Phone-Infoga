"""Append-only JSONL audit log recording engine-to-datum provenance."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any


class AuditLogger:
    """Thread-safe provenance logger.

    Hashes the queried phone number by default so PII isn't stored in plain text
    in audit logs unless explicitly disabled.
    """

    def __init__(self, path: str | Path | None = None, hash_target: bool = True) -> None:
        default_path = os.getenv("PHONE_OSINT_AUDIT_LOG", ".phone_osint_audit.jsonl")
        self.path = Path(path or default_path)
        self.hash_target = hash_target
        self._lock = threading.Lock()

    def _target_id(self, e164: str) -> str:
        if not self.hash_target:
            return e164
        return "sha256:" + hashlib.sha256(e164.encode("utf-8")).hexdigest()[:16]

    def record(
        self,
        e164: str,
        engine: str,
        status: str,
        fields: list[str] | None = None,
        cached: bool = False,
        detail: str | None = None,
    ) -> None:
        entry: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "target": self._target_id(e164),
            "engine": engine,
            "status": status,
            "cached": cached,
            "fields": sorted(fields or []),
        }
        if detail:
            entry["detail"] = detail

        line = json.dumps(entry, ensure_ascii=True)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

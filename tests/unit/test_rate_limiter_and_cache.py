import json
import time

from phone_osint.core.cache.sqlite_cache import SQLiteCache
from phone_osint.core.rate_limiter import RateLimiter
from phone_osint.security.audit_log import AuditLogger


def test_rate_limiter_enforces_cap():
    rl = RateLimiter(window_seconds=60.0)
    assert rl.allow("numverify", 2)[0] is True
    assert rl.allow("numverify", 2)[0] is True
    allowed, retry = rl.allow("numverify", 2)
    assert allowed is False
    assert retry > 0


def test_sqlite_cache_set_get_and_expiry(tmp_path):
    cache = SQLiteCache(db_path=tmp_path / "cache.sqlite3", default_ttl=60)
    cache.set("mcc_mnc", "+6281234567890", {"carrier": "Telkomsel"})
    assert cache.get("mcc_mnc", "+6281234567890") == {"carrier": "Telkomsel"}

    cache.set("mcc_mnc", "+6281111111111", {"carrier": "Telkomsel"}, ttl=-1)
    time.sleep(0.01)
    assert cache.get("mcc_mnc", "+6281111111111") is None


def test_audit_logger_hashes_target_by_default(tmp_path):
    log_path = tmp_path / "audit.jsonl"
    logger = AuditLogger(path=log_path, hash_target=True)
    logger.record("+6281234567890", "mcc_mnc", "ok", fields=["carrier", "mcc"])

    entry = json.loads(log_path.read_text(encoding="utf-8").strip())
    assert entry["target"].startswith("sha256:")
    assert "+6281234567890" not in entry["target"]
    assert entry["fields"] == ["carrier", "mcc"]

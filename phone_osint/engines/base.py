"""Typed engine contract: every engine returns EngineResult | EngineUnavailable."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any

from phone_osint.security.input_validation import NormalizedPhone


@dataclass
class EngineResult:
    """Normalized output from a single real OSINT engine."""

    engine: str
    category: str
    e164: str
    valid: bool | None = None
    country_iso: str | None = None
    country_name: str | None = None
    location: str | None = None
    carrier: str | None = None
    line_type: str | None = None
    caller_name: str | None = None
    mcc: str | None = None
    mnc: str | None = None
    is_voip: bool | None = None
    is_spam: bool | None = None
    is_prepaid: bool | None = None
    is_dnd: bool | None = None
    active: bool | None = None
    risk_score: int | None = None
    pivots: dict[str, str] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def populated_fields(self) -> list[str]:
        skip = {"engine", "category", "e164", "raw", "notes"}
        return [
            k
            for k, v in asdict(self).items()
            if k not in skip and v not in (None, {}, [])
        ]


@dataclass
class EngineUnavailable:
    """Returned whenever an engine cannot run (missing API key, binary, quota, error)."""

    engine: str
    category: str
    reason: str
    setup_hint: str | None = None
    retryable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


EngineOutput = EngineResult | EngineUnavailable


class PhoneEngine(ABC):
    """Base contract for all phone OSINT engines."""

    name: str
    category: str = "phone"
    regions: tuple[str, ...] = ("*",)  # "*" for global, or ISO codes like ("ID",)
    requires_network: bool = True
    requests_per_minute: int = 30

    def supports_region(self, country_iso: str | None) -> bool:
        if "*" in self.regions or not country_iso:
            return True
        return country_iso.upper() in self.regions

    @abstractmethod
    def is_available(self) -> tuple[bool, str | None]:
        """Return (True, None) if ready to run, else (False, reason)."""

    @abstractmethod
    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        """Execute a real lookup for the validated phone number."""


def http_get_json(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int | None = None,
) -> dict[str, Any]:
    """Perform an HTTPS GET and decode JSON using Python stdlib."""
    req_timeout = timeout or int(os.getenv("PHONE_OSINT_TIMEOUT", "15"))
    req_headers = {"Accept": "application/json", "User-Agent": "phone-osint/0.1"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=req_timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return json.loads(body)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from exc


def http_post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: int | None = None,
) -> dict[str, Any]:
    """Perform an HTTPS POST with a JSON body using Python stdlib."""
    req_timeout = timeout or int(os.getenv("PHONE_OSINT_TIMEOUT", "15"))
    req_headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "phone-osint/0.1",
    }
    if headers:
        req_headers.update(headers)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=req_timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return json.loads(body)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from exc

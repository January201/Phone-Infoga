"""Stdlib DNS & RDAP domain/IP pivot helper."""

from __future__ import annotations

import socket
from typing import Any

from phone_osint.engines.base import http_get_json
from phone_osint.security.input_validation import validate_domain


def resolve_domain(domain: str) -> dict[str, Any]:
    """Resolve A/AAAA records for a validated domain using stdlib socket."""
    clean = validate_domain(domain)
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(clean, None):
            sockaddr = info[4]
            if sockaddr:
                ips.add(str(sockaddr[0]))
        return {"domain": clean, "ips": sorted(ips), "error": None}
    except socket.gaierror as exc:
        return {"domain": clean, "ips": [], "error": str(exc)}


def rdap_lookup(domain: str) -> dict[str, Any]:
    """Query public RDAP registration metadata for a validated domain."""
    clean = validate_domain(domain)
    url = f"https://rdap.org/domain/{clean}"
    try:
        data = http_get_json(url)
        return {
            "domain": clean,
            "handle": data.get("handle"),
            "status": data.get("status", []),
            "ldh_name": data.get("ldhName"),
            "error": None,
        }
    except RuntimeError as exc:
        return {"domain": clean, "error": str(exc)}

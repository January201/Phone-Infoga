"""Strict E.164 phone number validation and safe input sanitization."""

from __future__ import annotations

import re
from dataclasses import dataclass

# E.164 allows optional '+' followed by 7 to 15 digits, first digit non-zero.
_E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")
_STRIP_SEPARATORS_RE = re.compile(r"[\s\-\(\)\.]")
_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}$"
)

COUNTRY_CODES: dict[str, tuple[str, str]] = {
    "62": ("ID", "Indonesia"),
    "91": ("IN", "India"),
    "1": ("US", "United States/Canada"),
    "44": ("GB", "United Kingdom"),
    "65": ("SG", "Singapore"),
    "60": ("MY", "Malaysia"),
    "63": ("PH", "Philippines"),
    "61": ("AU", "Australia"),
    "33": ("FR", "France"),
    "49": ("DE", "Germany"),
    "81": ("JP", "Japan"),
}


@dataclass(frozen=True)
class NormalizedPhone:
    """Validated E.164 phone number with extracted country metadata."""

    e164: str
    digits: str
    country_dial_code: str | None
    country_iso: str | None
    country_name: str | None
    national_number: str


def normalize_phone(raw: str, default_region: str | None = None) -> NormalizedPhone:
    """Normalize and strictly validate a phone number to E.164.

    Raises ValueError on invalid characters or length so untrusted input
    never reaches subprocess calls or API URLs.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Phone number must be a non-empty string.")

    cleaned = _STRIP_SEPARATORS_RE.sub("", raw.strip())

    # Reject anything that could inject flags, shell metacharacters, or path traversal.
    if not re.fullmatch(r"\+?\d+", cleaned):
        raise ValueError(f"Phone number contains invalid characters: {raw!r}")

    if not cleaned.startswith("+"):
        if cleaned.startswith("00"):
            cleaned = "+" + cleaned[2:]
        elif default_region and default_region.upper() == "ID" and cleaned.startswith("0"):
            cleaned = "+62" + cleaned[1:]
        elif default_region and default_region.upper() == "IN" and len(cleaned) == 10:
            cleaned = "+91" + cleaned
        elif cleaned.startswith("08") and 10 <= len(cleaned) <= 14:
            # Common Indonesian local mobile format (08xx...)
            cleaned = "+62" + cleaned[1:]
        else:
            cleaned = "+" + cleaned

    if not _E164_RE.fullmatch(cleaned):
        raise ValueError(
            f"Phone number {raw!r} (normalized {cleaned!r}) is not valid E.164 "
            "(expected + followed by 7-15 digits)."
        )

    digits = cleaned[1:]
    dial_code, iso, name = _detect_country(digits)
    national = digits[len(dial_code):] if dial_code else digits

    return NormalizedPhone(
        e164=cleaned,
        digits=digits,
        country_dial_code=dial_code,
        country_iso=iso,
        country_name=name,
        national_number=national,
    )


def _detect_country(digits: str) -> tuple[str | None, str | None, str | None]:
    # Check longest dial codes first.
    for code in sorted(COUNTRY_CODES, key=len, reverse=True):
        if digits.startswith(code):
            iso, name = COUNTRY_CODES[code]
            return code, iso, name
    return None, None, None


def validate_domain(domain: str) -> str:
    """Validate a hostname for safe DNS/WHOIS pivots."""
    if not isinstance(domain, str):
        raise ValueError("Domain must be a string.")
    d = domain.strip().lower().rstrip(".")
    if not _DOMAIN_RE.fullmatch(d):
        raise ValueError(f"Invalid domain: {domain!r}")
    return d

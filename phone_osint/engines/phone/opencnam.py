"""OpenCNAM v3 Caller ID Name API engine (primarily US/CA numbers)."""

from __future__ import annotations

import os
import urllib.parse

from phone_osint.engines.base import (
    EngineOutput,
    EngineResult,
    EngineUnavailable,
    PhoneEngine,
    http_get_json,
)
from phone_osint.security.input_validation import NormalizedPhone


class OpenCNAMEngine(PhoneEngine):
    name = "opencnam"
    regions = ("US", "CA", "*")
    requests_per_minute = 20

    def _creds(self) -> tuple[str, str]:
        return (
            os.getenv("OPENCNAM_ACCOUNT_SID", "").strip(),
            os.getenv("OPENCNAM_AUTH_TOKEN", "").strip(),
        )

    def is_available(self) -> tuple[bool, str | None]:
        sid, token = self._creds()
        if not sid or not token:
            return False, "OPENCNAM_ACCOUNT_SID / OPENCNAM_AUTH_TOKEN not set."
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        sid, token = self._creds()
        if not sid or not token:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="OPENCNAM_ACCOUNT_SID / OPENCNAM_AUTH_TOKEN not set.",
                setup_hint="Register at opencnam.com and set OPENCNAM_ACCOUNT_SID / OPENCNAM_AUTH_TOKEN.",
            )

        encoded_num = urllib.parse.quote(phone.e164, safe="")
        query = urllib.parse.urlencode(
            {"format": "json", "account_sid": sid, "auth_token": token}
        )
        url = f"https://api.opencnam.com/v3/phone/{encoded_num}?{query}"
        try:
            data = http_get_json(url)
        except RuntimeError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=str(exc),
                retryable=True,
            )

        notes: list[str] = []
        if phone.country_iso not in ("US", "CA"):
            notes.append("OpenCNAM coverage is primarily US/Canada.")

        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            caller_name=data.get("name") or None,
            notes=notes,
            raw=data,
        )

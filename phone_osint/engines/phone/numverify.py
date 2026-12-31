"""NumVerify REST API engine (250 free requests/month on free tier)."""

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


class NumVerifyEngine(PhoneEngine):
    name = "numverify"
    regions = ("*",)
    requests_per_minute = 10

    def _api_key(self) -> str:
        return os.getenv("NUMVERIFY_API_KEY", "").strip()

    def is_available(self) -> tuple[bool, str | None]:
        if not self._api_key():
            return False, "NUMVERIFY_API_KEY is not set."
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        api_key = self._api_key()
        if not api_key:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="NUMVERIFY_API_KEY is not set.",
                setup_hint="Register at numverify.com and set NUMVERIFY_API_KEY in .env.",
            )

        query = urllib.parse.urlencode({"access_key": api_key, "number": phone.digits})
        url = f"https://apilayer.net/api/validate?{query}"
        try:
            data = http_get_json(url)
        except RuntimeError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=str(exc),
                retryable=True,
            )

        if data.get("success") is False:
            err = data.get("error", {})
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"NumVerify error {err.get('code')}: {err.get('info', 'unknown')}",
            )

        line_type = data.get("line_type") or None
        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            valid=data.get("valid"),
            country_iso=data.get("country_code") or phone.country_iso,
            country_name=data.get("country_name") or phone.country_name,
            location=data.get("location") or None,
            carrier=data.get("carrier") or None,
            line_type=line_type,
            is_voip=(line_type.lower() == "voip") if line_type else None,
            raw=data,
        )

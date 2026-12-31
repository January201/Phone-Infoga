"""AbstractAPI Phone Validation REST engine."""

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


class AbstractAPIEngine(PhoneEngine):
    name = "abstractapi"
    regions = ("*",)
    requests_per_minute = 15

    def _api_key(self) -> str:
        return os.getenv("ABSTRACTAPI_API_KEY", "").strip()

    def is_available(self) -> tuple[bool, str | None]:
        if not self._api_key():
            return False, "ABSTRACTAPI_API_KEY is not set."
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        api_key = self._api_key()
        if not api_key:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="ABSTRACTAPI_API_KEY is not set.",
                setup_hint="Register at abstractapi.com and set ABSTRACTAPI_API_KEY in .env.",
            )

        query = urllib.parse.urlencode({"api_key": api_key, "phone": phone.digits})
        url = f"https://phonevalidation.abstractapi.com/v1/?{query}"
        try:
            data = http_get_json(url)
        except RuntimeError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=str(exc),
                retryable=True,
            )

        country = data.get("country") or {}
        line_type = data.get("type") or None
        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            valid=data.get("valid"),
            country_iso=country.get("code") or phone.country_iso,
            country_name=country.get("name") or phone.country_name,
            location=data.get("location") or None,
            carrier=data.get("carrier") or None,
            line_type=line_type,
            is_voip=(line_type.lower() == "voip") if line_type else None,
            raw=data,
        )

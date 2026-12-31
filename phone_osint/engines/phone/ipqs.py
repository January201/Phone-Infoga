"""IPQualityScore (IPQS) Phone Validation & Fraud Scoring engine."""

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


class IPQualityScoreEngine(PhoneEngine):
    name = "ipqs"
    regions = ("*",)
    requests_per_minute = 20

    def _api_key(self) -> str:
        return os.getenv("IPQS_API_KEY", "").strip()

    def is_available(self) -> tuple[bool, str | None]:
        if not self._api_key():
            return False, "IPQS_API_KEY is not set."
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        api_key = self._api_key()
        if not api_key:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="IPQS_API_KEY is not set.",
                setup_hint="Register at ipqualityscore.com and set IPQS_API_KEY in .env.",
            )

        encoded_num = urllib.parse.quote(phone.e164, safe="")
        url = f"https://www.ipqualityscore.com/api/json/phone/{urllib.parse.quote(api_key, safe='')}/{encoded_num}"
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
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"IPQS error: {data.get('message', 'unknown')}",
            )

        fraud_score = data.get("fraud_score")
        risk = int(fraud_score) if isinstance(fraud_score, (int, float)) else None
        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            valid=data.get("valid"),
            country_iso=data.get("country") or phone.country_iso,
            location=data.get("city") or data.get("region") or None,
            carrier=data.get("carrier") or None,
            line_type=data.get("line_type") or None,
            caller_name=data.get("name") or None,
            is_voip=data.get("VOIP"),
            is_spam=data.get("spammer") or data.get("recent_abuse"),
            is_prepaid=data.get("prepaid"),
            is_dnd=data.get("do_not_call"),
            active=data.get("active"),
            risk_score=risk,
            raw=data,
        )

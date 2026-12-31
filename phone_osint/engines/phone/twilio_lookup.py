"""Twilio Lookup v2 REST API engine."""

from __future__ import annotations

import base64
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


class TwilioLookupEngine(PhoneEngine):
    name = "twilio_lookup"
    regions = ("*",)
    requests_per_minute = 30

    def _creds(self) -> tuple[str, str]:
        return (
            os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
            os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        )

    def is_available(self) -> tuple[bool, str | None]:
        sid, token = self._creds()
        if not sid or not token:
            return False, "TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN not set."
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        sid, token = self._creds()
        if not sid or not token:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN not set.",
                setup_hint="Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN in .env.",
            )

        encoded_num = urllib.parse.quote(phone.e164, safe="")
        url = f"https://lookups.twilio.com/v2/PhoneNumbers/{encoded_num}?Fields=line_type_intelligence"
        auth = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
        try:
            data = http_get_json(url, headers={"Authorization": f"Basic {auth}"})
        except RuntimeError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=str(exc),
                retryable=True,
            )

        lti = data.get("line_type_intelligence") or {}
        line_type = lti.get("type") or None
        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            valid=data.get("valid"),
            country_iso=data.get("country_code") or phone.country_iso,
            carrier=lti.get("carrier_name") or None,
            line_type=line_type,
            mcc=lti.get("mobile_country_code") or None,
            mnc=lti.get("mobile_network_code") or None,
            is_voip=(line_type.lower() in ("voip", "nonfixedvoip", "fixedvoip")) if line_type else None,
            raw=data,
        )

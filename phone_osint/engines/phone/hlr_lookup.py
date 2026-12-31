"""HLR-Lookups / HLR-Check REST API engine (live carrier & connectivity check)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time

from phone_osint.engines.base import (
    EngineOutput,
    EngineResult,
    EngineUnavailable,
    PhoneEngine,
    http_post_json,
)
from phone_osint.security.input_validation import NormalizedPhone


class HLRLookupEngine(PhoneEngine):
    name = "hlr_lookup"
    regions = ("*",)
    requests_per_minute = 15

    def _creds(self) -> tuple[str, str, str]:
        return (
            os.getenv("HLR_API_KEY", "").strip(),
            os.getenv("HLR_API_SECRET", "").strip(),
            os.getenv("HLR_API_URL", "https://api.hlr-lookups.com/v2/auth/hlr-lookup").strip(),
        )

    def is_available(self) -> tuple[bool, str | None]:
        key, secret, _ = self._creds()
        if not key or not secret:
            return False, "HLR_API_KEY / HLR_API_SECRET not set."
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        key, secret, url = self._creds()
        if not key or not secret:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="HLR_API_KEY / HLR_API_SECRET not set.",
                setup_hint="Register at hlr-lookups.com (or set HLR_API_URL) and add HLR_API_KEY / HLR_API_SECRET.",
            )

        payload = {"msisdn": phone.digits}
        ts = str(int(time.time()))
        body = json.dumps(payload)
        sig_msg = f"/hlr-lookup{ts}POST{body}".encode("utf-8")
        signature = hmac.new(secret.encode("utf-8"), sig_msg, hashlib.sha256).hexdigest()

        try:
            data = http_post_json(
                url,
                payload=payload,
                headers={
                    "X-Digest-Key": key,
                    "X-Digest-Signature": signature,
                    "X-Digest-Timestamp": ts,
                },
            )
        except RuntimeError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=str(exc),
                retryable=True,
            )

        status = str(data.get("connectivity_status", "")).upper()
        active = True if status == "CONNECTED" else (False if status in ("ABSENT_SUBSCRIBER", "UNKNOWN_SUBSCRIBER") else None)
        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            valid=data.get("is_valid_msisdn"),
            country_iso=data.get("original_country_code") or phone.country_iso,
            country_name=data.get("original_country_name") or phone.country_name,
            carrier=data.get("current_network_name") or data.get("original_network_name") or None,
            mcc=data.get("mcc") or None,
            mnc=data.get("mnc") or None,
            active=active,
            raw=data,
        )

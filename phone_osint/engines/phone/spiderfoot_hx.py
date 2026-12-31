"""SpiderFoot HX REST API integration engine."""

from __future__ import annotations

import os

from phone_osint.engines.base import (
    EngineOutput,
    EngineResult,
    EngineUnavailable,
    PhoneEngine,
    http_post_json,
)
from phone_osint.security.input_validation import NormalizedPhone


class SpiderFootHXEngine(PhoneEngine):
    name = "spiderfoot_hx"
    regions = ("*",)
    requests_per_minute = 10

    def _config(self) -> tuple[str, str]:
        return (
            os.getenv("SPIDERFOOT_URL", "").strip().rstrip("/"),
            os.getenv("SPIDERFOOT_API_KEY", "").strip(),
        )

    def is_available(self) -> tuple[bool, str | None]:
        url, key = self._config()
        if not url or not key:
            return False, "SPIDERFOOT_URL / SPIDERFOOT_API_KEY not set."
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        url, key = self._config()
        if not url or not key:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="SPIDERFOOT_URL / SPIDERFOOT_API_KEY not set.",
                setup_hint="Set SPIDERFOOT_URL and SPIDERFOOT_API_KEY to connect your SpiderFoot HX instance.",
            )

        endpoint = f"{url}/api/v2/scan"
        payload = {
            "name": f"phone-osint-{phone.digits}",
            "target": phone.e164,
            "usecase": "all",
        }
        try:
            data = http_post_json(endpoint, payload=payload, headers={"X-Api-Key": key})
        except RuntimeError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=str(exc),
                retryable=True,
            )

        scan_id = data.get("id") or data.get("scan_id")
        notes = [f"SpiderFoot HX scan queued: {scan_id}"] if scan_id else ["SpiderFoot HX request submitted."]
        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            country_iso=phone.country_iso,
            country_name=phone.country_name,
            pivots={"spiderfoot_scan": f"{url}/scaninfo?id={scan_id}"} if scan_id else {},
            notes=notes,
            raw=data,
        )

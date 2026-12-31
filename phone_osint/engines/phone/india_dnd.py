"""India (+91) TRAI DND (Do Not Disturb / NCPR) status checker engine.

Supports an optional user-configured REST endpoint (DND_API_URL + DND_API_KEY).
When not configured, returns the official TRAI NCPR portal pivot and SMS method
without attempting to bypass web forms or CAPTCHAs.
"""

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

_TRAI_NCPR_PORTAL = "https://www.nccptrai.gov.in/nccpregistry/search.misc"


class IndiaDNDEngine(PhoneEngine):
    name = "india_dnd"
    regions = ("IN",)
    requires_network = True
    requests_per_minute = 15

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        if phone.country_iso != "IN":
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="DND status check applies to India (+91) numbers only.",
            )

        api_url = os.getenv("DND_API_URL", "").strip()
        api_key = os.getenv("DND_API_KEY", "").strip()

        if not api_url:
            return EngineResult(
                engine=self.name,
                category=self.category,
                e164=phone.e164,
                country_iso="IN",
                country_name="India",
                pivots={"trai_ncpr_portal": _TRAI_NCPR_PORTAL},
                notes=[
                    "DND_API_URL not configured; live automated DND status unavailable.",
                    "Manual check: visit the TRAI NCPR portal pivot or SMS 'START 0' / status query to 1909.",
                ],
            )

        sep = "&" if "?" in api_url else "?"
        query = urllib.parse.urlencode({"number": phone.national_number})
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
        try:
            data = http_get_json(f"{api_url}{sep}{query}", headers=headers)
        except RuntimeError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"DND API request failed: {exc}",
                retryable=True,
            )

        is_dnd = data.get("dnd")
        if is_dnd is None:
            is_dnd = data.get("is_dnd")

        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            country_iso="IN",
            country_name="India",
            is_dnd=bool(is_dnd) if isinstance(is_dnd, bool) else None,
            pivots={"trai_ncpr_portal": _TRAI_NCPR_PORTAL},
            raw=data,
        )

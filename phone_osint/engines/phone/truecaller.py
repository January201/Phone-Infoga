"""Truecaller engine: optional token-based lookup + direct web pivot link.

Note: Truecaller does not offer an unauthenticated public API. Without
TRUECALLER_INSTALLATION_ID, this engine returns direct pivot links cleanly
instead of attempting unauthorized scraping or bypassing verification.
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


class TruecallerEngine(PhoneEngine):
    name = "truecaller"
    regions = ("IN", "ID", "*")
    requires_network = True
    requests_per_minute = 10

    def _token(self) -> str:
        return os.getenv("TRUECALLER_INSTALLATION_ID", "").strip()

    def is_available(self) -> tuple[bool, str | None]:
        # Pivot links are always available for IN/ID/global numbers.
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        country_path = (phone.country_iso or "in").lower()
        pivot_url = f"https://www.truecaller.com/search/{country_path}/{phone.national_number}"
        token = self._token()

        if not token:
            return EngineResult(
                engine=self.name,
                category=self.category,
                e164=phone.e164,
                country_iso=phone.country_iso,
                country_name=phone.country_name,
                pivots={"truecaller_web": pivot_url},
                notes=[
                    "TRUECALLER_INSTALLATION_ID not set; returning direct web pivot link only (no scraping)."
                ],
            )

        query = urllib.parse.urlencode(
            {
                "q": phone.national_number,
                "countryCode": (phone.country_iso or "").upper(),
                "type": "4",
                "locAddr": "",
                "placement": "SEARCHRESULTS,HISTORY,DETAILS",
                "encoding": "json",
            }
        )
        url = f"https://search5-noneu.truecaller.com/v2/search?{query}"
        try:
            data = http_get_json(url, headers={"Authorization": f"Bearer {token}"})
        except RuntimeError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"Truecaller API request failed: {exc}",
                setup_hint="Verify TRUECALLER_INSTALLATION_ID or use the web pivot link.",
                retryable=True,
            )

        entries = data.get("data") or []
        first = entries[0] if entries else {}
        name = first.get("name") or None
        phones = first.get("phones") or []
        carrier = phones[0].get("carrier") if phones else None
        spam_score = first.get("spamScore")
        is_spam = bool(first.get("spamType")) or (isinstance(spam_score, (int, float)) and spam_score > 0)

        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            caller_name=name,
            carrier=carrier,
            country_iso=phone.country_iso,
            country_name=phone.country_name,
            is_spam=is_spam if entries else None,
            risk_score=int(min(100, spam_score)) if isinstance(spam_score, (int, float)) else None,
            pivots={"truecaller_web": pivot_url},
            raw=data,
        )

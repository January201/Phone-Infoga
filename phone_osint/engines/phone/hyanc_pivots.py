"""Indonesia (+62) hyanc/osint-style pivot generator.

Inspired by https://github.com/hyanc/osint (WhatsApp, SMS/iMessage, Truecaller,
and Google search pivots) without scraping or requiring API keys.
"""

from __future__ import annotations

import urllib.parse

from phone_osint.engines.base import EngineOutput, EngineResult, PhoneEngine
from phone_osint.security.input_validation import NormalizedPhone


class HyancPivotsEngine(PhoneEngine):
    name = "hyanc_osint"
    regions = ("ID", "*")
    requires_network = False
    requests_per_minute = 0

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        country_path = (phone.country_iso or "id").lower()
        local_id = f"0{phone.national_number}" if phone.country_iso == "ID" else phone.e164
        dork = f'"{phone.e164}" OR "{phone.digits}" OR "{local_id}"'

        pivots = {
            "whatsapp": f"https://wa.me/{phone.digits}",
            "sms_uri": f"sms:{phone.e164}",
            "truecaller_web": f"https://www.truecaller.com/search/{country_path}/{phone.national_number}",
            "google_dork": f"https://www.google.com/search?q={urllib.parse.quote_plus(dork)}",
        }
        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            country_iso=phone.country_iso,
            country_name=phone.country_name,
            pivots=pivots,
            notes=["Generated hyanc/osint pivot links (WhatsApp, SMS, Truecaller, Google)."],
        )

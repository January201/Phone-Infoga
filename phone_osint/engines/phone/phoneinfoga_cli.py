"""PhoneInfoga CLI wrapper (uses local binary installed by phoneinfoga.sh)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Any

from phone_osint.engines.base import EngineOutput, EngineResult, EngineUnavailable, PhoneEngine
from phone_osint.security.input_validation import NormalizedPhone


class PhoneInfogaCLIEngine(PhoneEngine):
    name = "phoneinfoga"
    regions = ("*",)
    requires_network = True
    requests_per_minute = 20

    def _binary(self) -> str | None:
        configured = os.getenv("PHONEINFOGA_BIN", "phoneinfoga")
        if os.path.isfile(configured) and os.access(configured, os.X_OK):
            return configured
        return shutil.which(configured)

    def is_available(self) -> tuple[bool, str | None]:
        binary = self._binary()
        if not binary:
            return False, "phoneinfoga binary not found on PATH (run ./phoneinfoga.sh to install)."
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        binary = self._binary()
        if not binary:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="phoneinfoga binary not found on PATH.",
                setup_hint="Run `bash phoneinfoga.sh` or set PHONEINFOGA_BIN.",
            )

        timeout = int(os.getenv("PHONEINFOGA_TIMEOUT", "30"))
        try:
            proc = subprocess.run(
                [binary, "scan", "-n", phone.e164],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"phoneinfoga timed out after {timeout}s.",
                retryable=True,
            )
        except OSError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"Failed to execute phoneinfoga: {exc}",
            )

        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout).strip()[:300]
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"phoneinfoga exited with {proc.returncode}: {err}",
                retryable=True,
            )

        parsed = _parse_phoneinfoga_output(proc.stdout)
        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            valid=parsed.get("valid"),
            country_iso=parsed.get("country_iso") or phone.country_iso,
            country_name=parsed.get("country_name") or phone.country_name,
            location=parsed.get("location"),
            carrier=parsed.get("carrier"),
            raw={"stdout": proc.stdout[:4000], "parsed": parsed},
        )


def _parse_phoneinfoga_output(stdout: str) -> dict[str, Any]:
    """Parse PhoneInfoga text or JSON output defensively."""
    text = stdout.strip()
    if text.startswith("{"):
        try:
            data = json.loads(text)
            return {
                "valid": data.get("valid"),
                "country_iso": data.get("country"),
                "location": data.get("local") or data.get("location"),
                "carrier": data.get("carrier"),
            }
        except json.JSONDecodeError:
            pass

    result: dict[str, Any] = {}
    for line in text.splitlines():
        lower = line.lower().strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        val = value.strip()
        if not val:
            continue
        key_l = key.lower().strip()
        if key_l == "valid":
            result["valid"] = val.lower() in ("true", "yes", "valid")
        elif key_l in ("country", "country code"):
            if len(val) == 2 and val.isalpha():
                result["country_iso"] = val.upper()
            else:
                result["country_name"] = val
        elif key_l == "carrier":
            result["carrier"] = val
        elif key_l in ("location", "area", "region"):
            result["location"] = val
    return result

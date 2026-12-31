"""Indonesia GhostIntel CLI wrapper (https://github.com/ruyynn/GhostIntel)."""

from __future__ import annotations

import os
import shutil
import subprocess

from phone_osint.engines.base import EngineOutput, EngineResult, EngineUnavailable, PhoneEngine
from phone_osint.security.input_validation import NormalizedPhone


class GhostIntelCLIEngine(PhoneEngine):
    name = "ghostintel"
    regions = ("ID", "*")
    requires_network = True
    requests_per_minute = 15

    def _resolve_command(self) -> list[str] | None:
        custom = os.getenv("GHOSTINTEL_PATH", "").strip()
        if custom and os.path.isfile(custom):
            if custom.endswith(".py"):
                return ["python3", custom]
            if os.access(custom, os.X_OK):
                return [custom]
        binary = shutil.which("ghostintel")
        if binary:
            return [binary]
        return None

    def is_available(self) -> tuple[bool, str | None]:
        if not self._resolve_command():
            return (
                False,
                "GhostIntel is not installed (set GHOSTINTEL_PATH or install `ghostintel`).",
            )
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        cmd = self._resolve_command()
        if not cmd:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason="GhostIntel is not installed locally.",
                setup_hint="git clone https://github.com/ruyynn/GhostIntel and set GHOSTINTEL_PATH in .env.",
            )

        timeout = int(os.getenv("GHOSTINTEL_TIMEOUT", "30"))
        try:
            proc = subprocess.run(
                [*cmd, "--phone", phone.e164],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"GhostIntel timed out after {timeout}s.",
                retryable=True,
            )
        except OSError as exc:
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"Failed to execute GhostIntel: {exc}",
            )

        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout).strip()[:300]
            return EngineUnavailable(
                engine=self.name,
                category=self.category,
                reason=f"GhostIntel exited with {proc.returncode}: {err}",
                retryable=True,
            )

        return EngineResult(
            engine=self.name,
            category=self.category,
            e164=phone.e164,
            country_iso=phone.country_iso,
            country_name=phone.country_name,
            notes=["GhostIntel CLI output captured in raw.stdout."],
            raw={"stdout": proc.stdout[:4000]},
        )

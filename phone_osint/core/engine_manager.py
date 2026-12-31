"""Engine manager: intelligent region-aware orchestration of all phone OSINT engines."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterable

from phone_osint.core.cache.sqlite_cache import SQLiteCache
from phone_osint.core.rate_limiter import RateLimiter
from phone_osint.core.result_correlator import CorrelatedReport, correlate_results
from phone_osint.core.risk_scorer import score_report
from phone_osint.engines.base import EngineOutput, EngineResult, EngineUnavailable, PhoneEngine
from phone_osint.engines.phone.abstractapi import AbstractAPIEngine
from phone_osint.engines.phone.ghostintel_cli import GhostIntelCLIEngine
from phone_osint.engines.phone.hlr_lookup import HLRLookupEngine
from phone_osint.engines.phone.hyanc_pivots import HyancPivotsEngine
from phone_osint.engines.phone.india_dnd import IndiaDNDEngine
from phone_osint.engines.phone.ipqs import IPQualityScoreEngine
from phone_osint.engines.phone.mcc_mnc import MCCMNCLookupEngine
from phone_osint.engines.phone.numverify import NumVerifyEngine
from phone_osint.engines.phone.opencnam import OpenCNAMEngine
from phone_osint.engines.phone.phoneinfoga_cli import PhoneInfogaCLIEngine
from phone_osint.engines.phone.spiderfoot_hx import SpiderFootHXEngine
from phone_osint.engines.phone.truecaller import TruecallerEngine
from phone_osint.engines.phone.twilio_lookup import TwilioLookupEngine
from phone_osint.security.audit_log import AuditLogger
from phone_osint.security.input_validation import NormalizedPhone, normalize_phone


def default_engines() -> list[PhoneEngine]:
    """Return all registered real phone OSINT engines."""
    return [
        PhoneInfogaCLIEngine(),
        MCCMNCLookupEngine(),
        HyancPivotsEngine(),
        GhostIntelCLIEngine(),
        TruecallerEngine(),
        IndiaDNDEngine(),
        NumVerifyEngine(),
        TwilioLookupEngine(),
        AbstractAPIEngine(),
        IPQualityScoreEngine(),
        OpenCNAMEngine(),
        HLRLookupEngine(),
        SpiderFootHXEngine(),
    ]


class EngineManager:
    """Runs enabled phone OSINT engines in parallel with caching, rate limiting, and audit logs."""

    def __init__(
        self,
        engines: Iterable[PhoneEngine] | None = None,
        cache: SQLiteCache | None = None,
        rate_limiter: RateLimiter | None = None,
        audit_logger: AuditLogger | None = None,
        max_workers: int = 8,
    ) -> None:
        self.engines: list[PhoneEngine] = list(engines) if engines is not None else default_engines()
        self.cache = cache
        self.rate_limiter = rate_limiter or RateLimiter()
        self.audit_logger = audit_logger
        self.max_workers = max_workers

    def list_status(self) -> list[dict[str, object]]:
        """Return availability status for every registered engine."""
        rows: list[dict[str, object]] = []
        for eng in self.engines:
            ok, reason = eng.is_available()
            rows.append(
                {
                    "name": eng.name,
                    "regions": list(eng.regions),
                    "requires_network": eng.requires_network,
                    "available": ok,
                    "reason": reason,
                    "rate_limit_rpm": eng.requests_per_minute,
                }
            )
        return rows

    def _run_one(
        self,
        engine: PhoneEngine,
        phone: NormalizedPhone,
        use_cache: bool,
    ) -> EngineOutput:
        if not engine.supports_region(phone.country_iso):
            return EngineUnavailable(
                engine=engine.name,
                category=engine.category,
                reason=f"Skipped: engine targets {engine.regions}, number is {phone.country_iso or 'unknown'}.",
            )

        if use_cache and self.cache is not None and engine.requires_network:
            cached = self.cache.get(engine.name, phone.e164)
            if cached is not None:
                res = EngineResult(**cached)
                if self.audit_logger:
                    self.audit_logger.record(
                        phone.e164,
                        engine.name,
                        "ok",
                        fields=res.populated_fields(),
                        cached=True,
                    )
                return res

        ok, reason = engine.is_available()
        if not ok:
            if self.audit_logger:
                self.audit_logger.record(phone.e164, engine.name, "unavailable", detail=reason)
            return EngineUnavailable(
                engine=engine.name,
                category=engine.category,
                reason=reason or "Engine unavailable.",
            )

        allowed, retry_after = self.rate_limiter.allow(engine.name, engine.requests_per_minute)
        if not allowed:
            msg = f"Rate limit reached; retry after {retry_after:.1f}s."
            if self.audit_logger:
                self.audit_logger.record(phone.e164, engine.name, "rate_limited", detail=msg)
            return EngineUnavailable(
                engine=engine.name,
                category=engine.category,
                reason=msg,
                retryable=True,
            )

        output = engine.lookup(phone)
        if isinstance(output, EngineResult):
            if use_cache and self.cache is not None and engine.requires_network:
                self.cache.set(engine.name, phone.e164, output.to_dict())
            if self.audit_logger:
                self.audit_logger.record(
                    phone.e164,
                    engine.name,
                    "ok",
                    fields=output.populated_fields(),
                    cached=False,
                )
        else:
            if self.audit_logger:
                self.audit_logger.record(
                    phone.e164,
                    engine.name,
                    "unavailable",
                    detail=output.reason,
                )
        return output

    def scan(
        self,
        raw_phone: str,
        *,
        default_region: str | None = None,
        only_engines: set[str] | None = None,
        use_cache: bool = True,
        offline_only: bool = False,
    ) -> tuple[CorrelatedReport, list[EngineOutput]]:
        """Validate, scan across selected engines, correlate, and score."""
        phone = normalize_phone(raw_phone, default_region=default_region)
        selected = [
            eng
            for eng in self.engines
            if (only_engines is None or eng.name in only_engines)
            and (not offline_only or not eng.requires_network)
        ]

        outputs: list[EngineOutput] = []
        if selected:
            workers = min(self.max_workers, len(selected))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                future_map = {
                    pool.submit(self._run_one, eng, phone, use_cache): eng.name
                    for eng in selected
                }
                for fut in as_completed(future_map):
                    outputs.append(fut.result())

        # Keep output order deterministic by engine name.
        outputs.sort(key=lambda o: o.engine)
        report = correlate_results(phone, outputs)
        report = score_report(report, outputs)
        return report, outputs

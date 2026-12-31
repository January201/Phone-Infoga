"""Lightweight local AI analyst (Ollama + deterministic fallback).

All intelligence stays on the user's machine. Uses local Ollama when available
(sharing PHONEINFOGA_AI_HOST / PHONEINFOGA_AI_MODEL defaults with phoneinfoga.sh),
and gracefully falls back to deterministic rule-based synthesis if offline.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import Any

from phone_osint.core.result_correlator import CorrelatedReport
from phone_osint.engines.base import http_post_json


@dataclass
class AIAnalysis:
    """Structured AI assessment attached to a correlated OSINT report."""

    mode: str  # "ollama" or "deterministic"
    model: str
    summary: str
    next_steps: list[str]
    caveats: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _deterministic_analysis(report: CorrelatedReport, reason: str | None = None) -> AIAnalysis:
    parts: list[str] = []
    country = report.country_name or report.country_iso or "Unknown country"
    carrier = report.carrier or "unconfirmed carrier"
    line_type = report.line_type or "unknown line type"

    parts.append(
        f"{report.e164} resolves to {country} ({carrier}, {line_type}) with a "
        f"{report.risk_level} risk profile ({report.risk_score}/100) across "
        f"{len(report.engines_succeeded)} active engine(s)."
    )

    if report.is_spam:
        parts.append("At least one engine flagged spam or recent abuse.")
    if report.is_voip:
        parts.append("VoIP/virtual routing increases impersonation or burner risk.")
    if report.conflicts:
        conflict_keys = ", ".join(sorted(report.conflicts))
        parts.append(f"Conflicting values detected for: {conflict_keys}.")

    next_steps: list[str] = []
    if report.country_iso == "ID":
        next_steps.append("Check WhatsApp & Truecaller pivots to confirm active identity.")
        if not any(e in report.engines_succeeded for e in ("hlr_lookup", "twilio_lookup")):
            next_steps.append("Run HLR or Twilio Lookup to confirm whether MNP ported the number.")
    elif report.country_iso == "IN":
        next_steps.append("Verify DND/NCPR status via the TRAI portal or configured DND API.")
        next_steps.append("Cross-check Truecaller caller ID and HLR/Twilio due to nationwide MNP.")
    else:
        next_steps.append("Enable NumVerify, Twilio Lookup, or IPQS keys for carrier/fraud depth.")

    if "phoneinfoga" not in report.engines_succeeded:
        next_steps.append("Install the local `phoneinfoga` binary (`bash phoneinfoga.sh`) for footprint dorks.")

    caveats = [
        "Offline prefix/MCC-MNC matches reflect original block allocation, not MNP portability.",
    ]
    if reason:
        caveats.append(f"Local Ollama unavailable ({reason}); used deterministic analyzer.")

    return AIAnalysis(
        mode="deterministic",
        model="rule-based-v1",
        summary=" ".join(parts),
        next_steps=next_steps,
        caveats=caveats,
    )


def analyze_report(report: CorrelatedReport, use_ollama: bool = True) -> AIAnalysis:
    """Summarize a CorrelatedReport using local Ollama, with deterministic fallback."""
    if not use_ollama:
        return _deterministic_analysis(report)

    host = (
        os.getenv("PHONE_OSINT_AI_HOST")
        or os.getenv("PHONEINFOGA_AI_HOST")
        or "http://localhost:11434"
    ).rstrip("/")
    model = (
        os.getenv("PHONE_OSINT_AI_MODEL")
        or os.getenv("PHONEINFOGA_AI_MODEL")
        or "hermes3"
    ).strip()
    timeout = int(
        os.getenv("PHONE_OSINT_AI_TIMEOUT")
        or os.getenv("PHONEINFOGA_AI_TIMEOUT")
        or "30"
    )

    compact_facts = {
        "e164": report.e164,
        "country": report.country_name or report.country_iso,
        "valid": report.valid,
        "carrier": report.carrier,
        "line_type": report.line_type,
        "mcc": report.mcc,
        "mnc": report.mnc,
        "caller_name": report.caller_name,
        "is_voip": report.is_voip,
        "is_spam": report.is_spam,
        "is_prepaid": report.is_prepaid,
        "is_dnd": report.is_dnd,
        "risk_score": report.risk_score,
        "risk_level": report.risk_level,
        "risk_factors": report.risk_factors,
        "conflicts": report.conflicts,
        "engines_succeeded": report.engines_succeeded,
    }

    prompt = (
        "You are a concise defensive cybersecurity OSINT analyst. "
        "Analyze ONLY the verified JSON facts below—never invent names, locations, or claims not present in the JSON. "
        "Return strict JSON with keys: "
        '"summary" (2-3 sentences), '
        '"next_steps" (array of 2-3 short actionable verification steps), '
        '"caveats" (array of 1-2 short data-confidence caveats).\n\n'
        f"FACTS:\n{json.dumps(compact_facts, ensure_ascii=True)}"
    )

    try:
        resp = http_post_json(
            f"{host}/api/generate",
            payload={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
            },
            timeout=timeout,
        )
        raw_text = str(resp.get("response", "")).strip()
        parsed = json.loads(raw_text)
        summary = str(parsed.get("summary", "")).strip()
        next_steps = [str(x).strip() for x in parsed.get("next_steps", []) if str(x).strip()]
        caveats = [str(x).strip() for x in parsed.get("caveats", []) if str(x).strip()]
        if not summary:
            return _deterministic_analysis(report, reason="empty Ollama summary")
        return AIAnalysis(
            mode="ollama",
            model=model,
            summary=summary,
            next_steps=next_steps[:4],
            caveats=caveats[:3],
        )
    except Exception as exc:
        return _deterministic_analysis(report, reason=str(exc))

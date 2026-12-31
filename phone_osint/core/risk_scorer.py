"""Transparent risk scoring derived strictly from real engine signals."""

from __future__ import annotations

from phone_osint.core.result_correlator import CorrelatedReport
from phone_osint.engines.base import EngineOutput, EngineResult


def score_report(report: CorrelatedReport, outputs: list[EngineOutput]) -> CorrelatedReport:
    """Compute a 0-100 risk score with human-readable contributing factors."""
    score = 0
    factors: list[str] = []

    if report.valid is False:
        score += 30
        factors.append("Number reported invalid by engine (+30)")

    if report.is_spam is True:
        score += 40
        factors.append("Flagged as spam/fraud (+40)")

    if report.is_voip is True:
        score += 20
        factors.append("VoIP / virtual line detected (+20)")

    if report.is_prepaid is True:
        score += 10
        factors.append("Prepaid line detected (+10)")

    if report.active is False:
        score += 15
        factors.append("Line reported inactive/disconnected (+15)")

    if report.conflicts:
        conflict_names = ", ".join(sorted(report.conflicts.keys()))
        score += 10
        factors.append(f"Cross-engine conflict on: {conflict_names} (+10)")

    # Blend in any explicit provider risk score (e.g., IPQualityScore fraud_score).
    provider_scores = [
        out.risk_score
        for out in outputs
        if isinstance(out, EngineResult) and out.risk_score is not None
    ]
    if provider_scores:
        max_provider = max(provider_scores)
        if max_provider > score:
            factors.append(f"Provider fraud score {max_provider}/100 applied")
            score = max_provider

    score = max(0, min(100, score))
    report.risk_score = score
    report.risk_factors = factors

    if not report.engines_succeeded:
        report.risk_level = "unknown"
    elif score >= 70:
        report.risk_level = "high"
    elif score >= 35:
        report.risk_level = "medium"
    else:
        report.risk_level = "low"

    return report

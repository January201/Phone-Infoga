from phone_osint.core.result_correlator import correlate_results
from phone_osint.core.risk_scorer import score_report
from phone_osint.engines.base import EngineResult, EngineUnavailable
from phone_osint.security.input_validation import normalize_phone


def test_correlator_consensus_and_conflict():
    phone = normalize_phone("+6281234567890")
    outputs = [
        EngineResult(engine="a", category="phone", e164=phone.e164, carrier="Telkomsel", valid=True),
        EngineResult(engine="b", category="phone", e164=phone.e164, carrier="Telkomsel", valid=True),
        EngineResult(engine="c", category="phone", e164=phone.e164, carrier="XL Axiata", is_voip=True),
        EngineUnavailable(engine="d", category="phone", reason="missing key"),
    ]
    report = correlate_results(phone, outputs)
    assert report.carrier == "Telkomsel"
    assert report.provenance["carrier"] == ["a", "b"]
    assert "carrier" in report.conflicts
    assert report.engines_succeeded == ["a", "b", "c"]
    assert len(report.engines_unavailable) == 1

    scored = score_report(report, outputs)
    assert scored.risk_score >= 30  # VoIP (+20) + conflict (+10)
    assert scored.risk_level in ("low", "medium", "high")


def test_risk_scorer_applies_provider_score():
    phone = normalize_phone("+919810123456")
    outputs = [
        EngineResult(engine="ipqs", category="phone", e164=phone.e164, is_spam=True, risk_score=85),
    ]
    report = score_report(correlate_results(phone, outputs), outputs)
    assert report.risk_score == 85
    assert report.risk_level == "high"

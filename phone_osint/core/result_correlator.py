"""Cross-engine result correlation, deduplication, and conflict tracking."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from phone_osint.engines.base import EngineOutput, EngineResult, EngineUnavailable
from phone_osint.security.input_validation import NormalizedPhone


def _pick_consensus(values: list[tuple[str, Any]]) -> tuple[Any, list[str], bool]:
    """Choose the most common non-null value and flag conflicts."""
    clean = [(eng, val) for eng, val in values if val not in (None, "", [], {})]
    if not clean:
        return None, [], False

    buckets: dict[str, list[tuple[str, Any]]] = {}
    for eng, val in clean:
        key = str(val).strip().lower()
        buckets.setdefault(key, []).append((eng, val))

    winner_items = max(buckets.values(), key=len)
    winner_val = winner_items[0][1]
    sources = [eng for eng, _ in winner_items]
    conflict = len(buckets) > 1
    return winner_val, sources, conflict


@dataclass
class CorrelatedReport:
    """Merged, deduplicated phone intelligence report with full provenance."""

    e164: str
    country_iso: str | None = None
    country_name: str | None = None
    valid: bool | None = None
    location: str | None = None
    carrier: str | None = None
    line_type: str | None = None
    caller_name: str | None = None
    mcc: str | None = None
    mnc: str | None = None
    is_voip: bool | None = None
    is_spam: bool | None = None
    is_prepaid: bool | None = None
    is_dnd: bool | None = None
    active: bool | None = None
    risk_score: int = 0
    risk_level: str = "unknown"
    risk_factors: list[str] = field(default_factory=list)
    conflicts: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    provenance: dict[str, list[str]] = field(default_factory=dict)
    pivots: dict[str, str] = field(default_factory=dict)
    engines_succeeded: list[str] = field(default_factory=list)
    engines_unavailable: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_CONSENSUS_FIELDS = (
    "valid",
    "country_iso",
    "country_name",
    "location",
    "carrier",
    "line_type",
    "caller_name",
    "mcc",
    "mnc",
    "is_voip",
    "is_spam",
    "is_prepaid",
    "is_dnd",
    "active",
)


def correlate_results(
    phone: NormalizedPhone,
    outputs: list[EngineOutput],
) -> CorrelatedReport:
    """Merge outputs from multiple real engines into a single correlated report."""
    report = CorrelatedReport(
        e164=phone.e164,
        country_iso=phone.country_iso,
        country_name=phone.country_name,
    )

    results: list[EngineResult] = []
    for out in outputs:
        if isinstance(out, EngineUnavailable):
            report.engines_unavailable.append(out.to_dict())
        else:
            results.append(out)
            report.engines_succeeded.append(out.engine)

    for fld in _CONSENSUS_FIELDS:
        pairs = [(r.engine, getattr(r, fld)) for r in results]
        value, sources, conflict = _pick_consensus(pairs)
        if value is not None:
            setattr(report, fld, value)
            report.provenance[fld] = sources
        if conflict:
            report.conflicts[fld] = [
                {"engine": eng, "value": val}
                for eng, val in pairs
                if val not in (None, "", [], {})
            ]

    # Deduplicate pivot links and notes while preserving order.
    seen_notes: set[str] = set()
    for r in results:
        for label, url in r.pivots.items():
            report.pivots.setdefault(label, url)
        for note in r.notes:
            if note not in seen_notes:
                seen_notes.add(note)
                report.notes.append(f"[{r.engine}] {note}")

    return report

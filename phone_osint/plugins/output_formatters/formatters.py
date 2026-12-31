"""JSON, CSV, and Markdown report formatters."""

from __future__ import annotations

import csv
import io
import json
from typing import Iterable

from phone_osint.core.result_correlator import CorrelatedReport
from phone_osint.plugins.ai.local_analyzer import AIAnalysis


def format_json(
    report: CorrelatedReport,
    ai: AIAnalysis | None = None,
    indent: int = 2,
) -> str:
    payload: dict[str, object] = report.to_dict()
    if ai is not None:
        payload["ai_analysis"] = ai.to_dict()
    return json.dumps(payload, indent=indent, ensure_ascii=False)


def format_csv(reports: Iterable[CorrelatedReport]) -> str:
    buf = io.StringIO()
    fields = [
        "e164",
        "country_iso",
        "country_name",
        "valid",
        "carrier",
        "line_type",
        "mcc",
        "mnc",
        "caller_name",
        "is_voip",
        "is_spam",
        "is_dnd",
        "risk_score",
        "risk_level",
        "engines_succeeded",
    ]
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for rep in reports:
        row = rep.to_dict()
        row["engines_succeeded"] = ",".join(rep.engines_succeeded)
        writer.writerow({k: row.get(k) for k in fields})
    return buf.getvalue()


def format_markdown(
    report: CorrelatedReport,
    ai: AIAnalysis | None = None,
) -> str:
    lines: list[str] = [
        f"# Phone OSINT Report: `{report.e164}`",
        "",
        f"- **Risk Score:** {report.risk_score}/100 (`{report.risk_level}`)",
        f"- **Country:** {report.country_name or 'unknown'} ({report.country_iso or '?'})",
        f"- **Valid:** {report.valid if report.valid is not None else 'unknown'}",
        f"- **Carrier:** {report.carrier or 'unknown'}",
        f"- **Line Type:** {report.line_type or 'unknown'}",
        f"- **MCC / MNC:** {report.mcc or '-'} / {report.mnc or '-'}",
        f"- **Caller Name:** {report.caller_name or 'unknown'}",
        f"- **VoIP / Spam / DND:** {report.is_voip} / {report.is_spam} / {report.is_dnd}",
        "",
    ]

    if ai is not None:
        lines.append(f"## AI Analyst Briefing (`{ai.mode}` · `{ai.model}`)")
        lines.append(ai.summary)
        if ai.next_steps:
            lines.append("")
            lines.append("**Recommended Next Steps:**")
            for step in ai.next_steps:
                lines.append(f"- {step}")
        if ai.caveats:
            lines.append("")
            lines.append("**Caveats:**")
            for cav in ai.caveats:
                lines.append(f"- {cav}")
        lines.append("")

    if report.risk_factors:
        lines.append("## Risk Factors")
        for factor in report.risk_factors:
            lines.append(f"- {factor}")
        lines.append("")

    if report.pivots:
        lines.append("## Direct Pivot Links")
        for label, url in report.pivots.items():
            lines.append(f"- **{label}:** {url}")
        lines.append("")

    if report.conflicts:
        lines.append("## Cross-Engine Conflicts")
        for fld, items in report.conflicts.items():
            joined = ", ".join(f"{i['engine']}={i['value']}" for i in items)
            lines.append(f"- `{fld}`: {joined}")
        lines.append("")

    lines.append(f"## Engines Succeeded ({len(report.engines_succeeded)})")
    if report.engines_succeeded:
        lines.append(", ".join(f"`{e}`" for e in report.engines_succeeded))
    else:
        lines.append("_None_")
    lines.append("")

    if report.engines_unavailable:
        lines.append(f"## Engines Unavailable ({len(report.engines_unavailable)})")
        for item in report.engines_unavailable:
            lines.append(f"- `{item['engine']}`: {item['reason']}")
        lines.append("")

    if report.notes:
        lines.append("## Notes")
        for note in report.notes:
            lines.append(f"- {note}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"

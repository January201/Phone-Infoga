"""Zero-dependency CLI for automated Phone OSINT scanning & local Web UI.

Usage:
    python3 -m phone_osint.interfaces.cli.main engines
    python3 -m phone_osint.interfaces.cli.main scan +6281234567890 --ai
    python3 -m phone_osint.interfaces.cli.main scan 081234567890 --region ID --format json
    python3 -m phone_osint.interfaces.cli.main batch numbers.txt --format csv
    python3 -m phone_osint.interfaces.cli.main web --port 8770
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from phone_osint.core.cache.sqlite_cache import SQLiteCache
from phone_osint.core.engine_manager import EngineManager
from phone_osint.interfaces.web_ui.server import serve as serve_web_ui
from phone_osint.plugins.ai.local_analyzer import analyze_report
from phone_osint.plugins.output_formatters.formatters import (
    format_csv,
    format_json,
    format_markdown,
)
from phone_osint.security.audit_log import AuditLogger


def _load_dotenv(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        val = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def _build_manager(no_cache: bool = False) -> EngineManager:
    cache = None if no_cache else SQLiteCache()
    audit = AuditLogger()
    return EngineManager(cache=cache, audit_logger=audit)


def _cmd_engines(args: argparse.Namespace) -> int:
    manager = _build_manager(no_cache=True)
    rows = manager.list_status()
    if args.format == "json":
        print(json.dumps(rows, indent=2))
        return 0
    print(f"{'ENGINE':<16} {'STATUS':<12} {'REGIONS':<12} {'NET':<5} REASON")
    print("-" * 78)
    for r in rows:
        status = "ready" if r["available"] else "unavailable"
        regions = ",".join(r["regions"])
        net = "yes" if r["requires_network"] else "no"
        reason = r["reason"] or ""
        print(f"{r['name']:<16} {status:<12} {regions:<12} {net:<5} {reason}")
    return 0


def _cmd_scan(args: argparse.Namespace) -> int:
    manager = _build_manager(no_cache=args.no_cache)
    only = {e.strip() for e in args.engines.split(",") if e.strip()} if args.engines else None
    try:
        report, _ = manager.scan(
            args.number,
            default_region=args.region,
            only_engines=only,
            use_cache=not args.no_cache,
            offline_only=args.offline,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    ai_analysis = analyze_report(report, use_ollama=not args.offline) if args.ai else None

    if args.format == "json":
        print(format_json(report, ai=ai_analysis))
    elif args.format == "csv":
        print(format_csv([report]), end="")
    else:
        print(format_markdown(report, ai=ai_analysis), end="")
    return 0


def _cmd_batch(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return 2

    manager = _build_manager(no_cache=args.no_cache)
    only = {e.strip() for e in args.engines.split(",") if e.strip()} if args.engines else None
    reports = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            report, _ = manager.scan(
                line,
                default_region=args.region,
                only_engines=only,
                use_cache=not args.no_cache,
                offline_only=args.offline,
            )
            reports.append(report)
        except ValueError as exc:
            print(f"warning: skipping {line!r}: {exc}", file=sys.stderr)

    if args.format == "json":
        print(json.dumps([r.to_dict() for r in reports], indent=2, ensure_ascii=False))
    elif args.format == "csv":
        print(format_csv(reports), end="")
    else:
        for idx, rep in enumerate(reports):
            if idx:
                print("\n---\n")
            print(format_markdown(rep), end="")
    return 0


def _cmd_web(args: argparse.Namespace) -> int:
    serve_web_ui(host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="phone-osint",
        description="Unified Phone OSINT CLI (Indonesia, India & global engines).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_eng = sub.add_parser("engines", help="List all engines and their availability status.")
    p_eng.add_argument("--format", choices=("table", "json"), default="table")
    p_eng.set_defaults(func=_cmd_engines)

    p_scan = sub.add_parser("scan", help="Scan a single phone number.")
    p_scan.add_argument("number", help="Phone number in E.164 (or local with --region).")
    p_scan.add_argument("--region", help="Default region hint (e.g. ID, IN).")
    p_scan.add_argument("--engines", help="Comma-separated engine allowlist.")
    p_scan.add_argument("--format", choices=("markdown", "json", "csv"), default="markdown")
    p_scan.add_argument("--offline", action="store_true", help="Run offline engines only.")
    p_scan.add_argument("--no-cache", action="store_true", help="Bypass SQLite cache.")
    p_scan.add_argument("--ai", action="store_true", help="Attach AI analyst briefing (Ollama + rule fallback).")
    p_scan.set_defaults(func=_cmd_scan)

    p_batch = sub.add_parser("batch", help="Scan a file of phone numbers (one per line).")
    p_batch.add_argument("file", help="Path to text file with phone numbers.")
    p_batch.add_argument("--region", help="Default region hint (e.g. ID, IN).")
    p_batch.add_argument("--engines", help="Comma-separated engine allowlist.")
    p_batch.add_argument("--format", choices=("markdown", "json", "csv"), default="csv")
    p_batch.add_argument("--offline", action="store_true", help="Run offline engines only.")
    p_batch.add_argument("--no-cache", action="store_true", help="Bypass SQLite cache.")
    p_batch.set_defaults(func=_cmd_batch)

    p_web = sub.add_parser("web", help="Launch the lightweight dark-theme local Web UI.")
    p_web.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    p_web.add_argument("--port", type=int, default=8770, help="Bind port (default: 8770).")
    p_web.set_defaults(func=_cmd_web)

    return parser


def main(argv: list[str] | None = None) -> int:
    _load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())

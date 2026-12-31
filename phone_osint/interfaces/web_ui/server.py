"""Zero-dependency local HTTP server for the Phone OSINT Web UI."""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from phone_osint.core.cache.sqlite_cache import SQLiteCache
from phone_osint.core.engine_manager import EngineManager
from phone_osint.plugins.ai.local_analyzer import analyze_report
from phone_osint.plugins.output_formatters.formatters import format_csv, format_markdown
from phone_osint.security.audit_log import AuditLogger

_INDEX_PATH = Path(__file__).with_name("index.html")
_MAX_BODY_BYTES = 65536
_MAX_BATCH_NUMBERS = 25


class PhoneOSINTHTTPHandler(BaseHTTPRequestHandler):
    """Thread-safe HTTP handler wired to a shared EngineManager."""

    manager: EngineManager

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Suppress noisy default stderr access logs during tests/CLI use.
        return

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > _MAX_BODY_BYTES:
            raise ValueError(f"Request body must be 1..{_MAX_BODY_BYTES} bytes.")
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object.")
        return data

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/" or self.path == "/index.html":
            html = _INDEX_PATH.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if self.path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return

        if self.path == "/api/engines":
            self._send_json(HTTPStatus.OK, self.manager.list_status())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        try:
            body = self._read_json_body()
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if self.path == "/api/scan":
            number = body.get("number", "")
            region = body.get("region") or None
            offline = bool(body.get("offline", False))
            use_ai = bool(body.get("ai", True))
            no_cache = bool(body.get("no_cache", False))
            try:
                report, _ = self.manager.scan(
                    str(number),
                    default_region=str(region) if region else None,
                    offline_only=offline,
                    use_cache=not no_cache,
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            ai_out = analyze_report(report).to_dict() if use_ai else None
            self._send_json(
                HTTPStatus.OK,
                {
                    "report": report.to_dict(),
                    "ai": ai_out,
                    "markdown": format_markdown(report),
                },
            )
            return

        if self.path == "/api/batch":
            raw_numbers = body.get("numbers")
            if not isinstance(raw_numbers, list) or not raw_numbers:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "numbers must be a non-empty list."})
                return
            if len(raw_numbers) > _MAX_BATCH_NUMBERS:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"Maximum {_MAX_BATCH_NUMBERS} numbers per batch request."},
                )
                return
            region = body.get("region") or None
            offline = bool(body.get("offline", True))
            reports = []
            errors = []
            for item in raw_numbers:
                try:
                    rep, _ = self.manager.scan(
                        str(item),
                        default_region=str(region) if region else None,
                        offline_only=offline,
                    )
                    reports.append(rep)
                except ValueError as exc:
                    errors.append({"input": str(item), "error": str(exc)})

            self._send_json(
                HTTPStatus.OK,
                {
                    "reports": [r.to_dict() for r in reports],
                    "csv": format_csv(reports),
                    "errors": errors,
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8770,
    manager: EngineManager | None = None,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer without blocking."""
    mgr = manager or EngineManager(cache=SQLiteCache(), audit_logger=AuditLogger())

    class _BoundHandler(PhoneOSINTHTTPHandler):
        manager = mgr

    return ThreadingHTTPServer((host, port), _BoundHandler)


def serve(host: str = "127.0.0.1", port: int = 8770) -> None:
    """Run the local Phone OSINT Web UI until Ctrl+C."""
    server = create_server(host=host, port=port)
    actual_host, actual_port = server.server_address[:2]
    print(f"Phone OSINT Web UI listening on http://{actual_host}:{actual_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Phone OSINT Web UI.")
    finally:
        server.server_close()

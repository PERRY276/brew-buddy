"""Lightweight stdlib HTTP server for Daily Brew Support Tool (Part C)."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

MAX_BODY_BYTES = 65_536
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    ),
}

from db import (
    DEFAULT_DB_PATH,
    get_open_tickets_workspace,
    init_db_from_csv,
    query_tickets,
    resolve_ticket,
    search_customer_orders,
)
from generate_data import generate

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
SHARED_DIR = BASE_DIR.parent / "shared"


class SupportHandler(BaseHTTPRequestHandler):
    def _send_security_headers(self) -> None:
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)

    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _serve_from_dir(self, base_dir: Path, rel_path: str) -> None:
        decoded = unquote(rel_path).lstrip("/")
        clean = "index.html" if decoded in ("", "/") else decoded
        base_resolved = base_dir.resolve()
        target = (base_resolved / clean).resolve()
        if not target.is_relative_to(base_resolved) or not target.is_file():
            self.send_error(404, "Not Found")
            return
        mime, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(content)

    def _serve_static(self, rel_path: str) -> None:
        self._serve_from_dir(STATIC_DIR, rel_path)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/workspace":
            self._send_json(200, get_open_tickets_workspace())
            return
        if parsed.path == "/api/tickets":
            params = parse_qs(parsed.query)
            def _param(name: str, default: str) -> str:
                return (params.get(name) or [default])[0]

            try:
                page = int(_param("page", "1"))
                page_size = int(_param("page_size", "8"))
            except ValueError:
                self._send_json(400, {"error": "page and page_size must be integers"})
                return

            payload = query_tickets(
                status=_param("status", "open"),
                channel=_param("channel", "all"),
                order_status=_param("order_status", "all"),
                flag=_param("flag", "all"),
                q=_param("q", ""),
                page=page,
                page_size=page_size,
            )
            self._send_json(200, payload)
            return
        if parsed.path == "/api/search":
            params = parse_qs(parsed.query)
            q = (params.get("q") or [""])[0]
            self._send_json(200, search_customer_orders(q))
            return
        if parsed.path.startswith("/shared/"):
            self._serve_from_dir(SHARED_DIR, parsed.path[len("/shared/"):])
            return
        self._serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/tickets/resolve":
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length header"})
                return
            if length < 0:
                self._send_json(400, {"error": "Invalid Content-Length header"})
                return
            if length > MAX_BODY_BYTES:
                self._send_json(413, {"error": "Request payload too large"})
                return
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON body"})
                return
            if not isinstance(data, dict):
                self._send_json(400, {"error": "JSON body must be an object"})
                return
            ticket_id = str(data.get("ticket_id", "")).strip()
            reply_text = str(data.get("reply", "")).strip()
            if not ticket_id or not reply_text:
                self._send_json(400, {"error": "ticket_id and reply are required"})
                return
            updated = resolve_ticket(ticket_id, reply_text)
            if not updated:
                self._send_json(404, {"error": f"Ticket {ticket_id} not found"})
                return
            self._send_json(200, {"ok": True, "ticket_id": ticket_id})
            return
        self._send_json(404, {"error": "Unknown endpoint"})

    def log_message(self, format: str, *args) -> None:
        return


def ensure_data_ready() -> None:
    if not (BASE_DIR / "orders.csv").exists() or not (BASE_DIR / "tickets.csv").exists():
        generate()
    init_db_from_csv(DEFAULT_DB_PATH)


def run_server(port: int = 8000) -> None:
    ensure_data_ready()
    server = ThreadingHTTPServer(("127.0.0.1", port), SupportHandler)
    print(f"Daily Brew Support Tool running at http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    run_server()

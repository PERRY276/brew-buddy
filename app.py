"""Unified Daily Brew web server connecting Part A (Storefront), Part B (Brew Buddy), and Part C (Support Ops)."""

import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import sys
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

ROOT_DIR = Path(__file__).resolve().parent
PART_A_DIR = ROOT_DIR / "part_a_product_page"
PART_B_DIR = ROOT_DIR / "part_b_brew_buddy"
PART_B_WEB_DIR = PART_B_DIR / "web"
PART_C_DIR = ROOT_DIR / "part_c_support_tool"
PART_C_STATIC_DIR = PART_C_DIR / "static"
SHARED_DIR = ROOT_DIR / "shared"

# Make Part B and Part C modules cleanly importable regardless of current working directory
for mod_dir in (str(PART_B_DIR), str(PART_C_DIR)):
    if mod_dir not in sys.path:
        sys.path.insert(0, mod_dir)

import brew_buddy  # noqa: E402
from llm_client import estimate_cost_inr  # noqa: E402
import db as support_db  # noqa: E402
from generate_data import generate as generate_support_data  # noqa: E402


def ensure_runtime_data(orders_count: int = 100_000, tickets_count: int = 500) -> None:
    """Ensure Part C CSVs and SQLite database exist before serving traffic."""
    orders_csv = PART_C_DIR / "orders.csv"
    tickets_csv = PART_C_DIR / "tickets.csv"
    if not orders_csv.exists() or not tickets_csv.exists():
        generate_support_data(
            total_orders=orders_count,
            total_tickets=tickets_count,
            out_dir=PART_C_DIR,
        )
    support_db.init_db_from_csv(
        db_path=support_db.DEFAULT_DB_PATH,
        orders_csv=orders_csv,
        tickets_csv=tickets_csv,
    )


def load_eval_report() -> dict:
    """Read token_cost_report.csv into JSON rows + headline summary for the UI."""
    report_path = ROOT_DIR / "token_cost_report.csv"
    if not report_path.exists():
        return {"rows": [], "summary": None}

    with open(report_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    est_row = next((r for r in rows if r.get("question_id") == "EST_1000Q"), None)
    summary = None
    if est_row:
        summary = {
            "baseline_cost_1k": est_row["baseline_cost_inr"],
            "mine_cost_1k": est_row["mine_cost_inr"],
            "token_savings_pct": est_row["token_savings_pct"],
            "cost_savings_pct": est_row["cost_savings_pct"],
            "quality": est_row["mine_judge_pass"],
        }
    return {"rows": rows, "summary": summary}


class UnifiedHandler(BaseHTTPRequestHandler):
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

    def _redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self._send_security_headers()
        self.end_headers()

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

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        # Canonical directory redirects so relative JSON/CSS paths always resolve
        if path in ("/", "/store", "/assistant", "/support"):
            target = "/store/" if path in ("/", "/store") else f"{path}/"
            if parsed.query:
                target = f"{target}?{parsed.query}"
            self._redirect(target)
            return

        # Connected APIs
        if path == "/api/workspace":
            self._send_json(200, support_db.get_open_tickets_workspace())
            return

        if path == "/api/tickets":
            params = parse_qs(parsed.query)
            def _param(name: str, default: str) -> str:
                return (params.get(name) or [default])[0]

            try:
                page = int(_param("page", "1"))
                page_size = int(_param("page_size", "8"))
            except ValueError:
                self._send_json(400, {"error": "page and page_size must be integers"})
                return

            payload = support_db.query_tickets(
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

        if path == "/api/search":
            params = parse_qs(parsed.query)
            q = (params.get("q") or [""])[0]
            self._send_json(200, support_db.search_customer_orders(q))
            return

        if path == "/api/eval-report":
            self._send_json(200, load_eval_report())
            return

        # Static frontends
        if path.startswith("/shared/"):
            self._serve_from_dir(SHARED_DIR, path[len("/shared/"):])
            return
        if path.startswith("/store/"):
            self._serve_from_dir(PART_A_DIR, path[len("/store/"):])
            return
        if path.startswith("/assistant/"):
            self._serve_from_dir(PART_B_WEB_DIR, path[len("/assistant/"):])
            return
        if path.startswith("/support/"):
            self._serve_from_dir(PART_C_STATIC_DIR, path[len("/support/"):])
            return

        self.send_error(404, "Not Found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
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

        if parsed.path == "/api/chat":
            question = str(data.get("question", "")).strip()
            use_cache = bool(data.get("use_cache", True))
            raw_history = data.get("history")
            clean_history = []
            if isinstance(raw_history, list):
                for item in raw_history[-4:]:
                    if isinstance(item, dict) and item.get("role") in ("user", "assistant"):
                        txt = str(item.get("text", "")).strip()[:500]
                        if txt:
                            clean_history.append({"role": item["role"], "text": txt})
            if not question:
                self._send_json(400, {"error": "question is required"})
                return
            if len(question) > 500:
                self._send_json(400, {"error": "question exceeds 500 character limit"})
                return
            try:
                res = brew_buddy.answer(question, use_cache=use_cache, history=clean_history)
            except RuntimeError as exc:
                self._send_json(503, {"error": str(exc)})
                return
            except Exception as exc:
                self._send_json(502, {"error": f"LLM provider error: {exc}"})
                return

            cost_inr = (
                0.0
                if res.get("model") in ("none", "cache")
                else estimate_cost_inr(
                    res["model"], res["input_tokens"], res["output_tokens"]
                )
            )
            res["cost_inr"] = round(cost_inr, 6)
            self._send_json(200, res)
            return

        if parsed.path == "/api/tickets/resolve":
            ticket_id = str(data.get("ticket_id", "")).strip()
            reply_text = str(data.get("reply", "")).strip()
            if not ticket_id or not reply_text:
                self._send_json(400, {"error": "ticket_id and reply are required"})
                return
            updated = support_db.resolve_ticket(ticket_id, reply_text)
            if not updated:
                self._send_json(404, {"error": f"Ticket {ticket_id} not found"})
                return
            self._send_json(200, {"ok": True, "ticket_id": ticket_id})
            return

        self._send_json(404, {"error": "Unknown endpoint"})

    def log_message(self, format: str, *args) -> None:
        return


def run_unified_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    ensure_runtime_data()
    server = ThreadingHTTPServer((host, port), UnifiedHandler)
    base_url = f"http://{host}:{port}"
    print(f"\nDaily Brew Unified Platform running at {base_url}")
    print(f"  - Store (Part A):        {base_url}/store/")
    print(f"  - Brew Buddy AI (Part B):{base_url}/assistant/")
    print(f"  - Support Ops (Part C):  {base_url}/support/\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    host = os.getenv("HOST", "127.0.0.1")
    run_unified_server(host=host, port=port)

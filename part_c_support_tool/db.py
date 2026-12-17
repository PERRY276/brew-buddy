"""SQLite storage, B-tree indexes, search, and flagging logic for Part C."""

import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sqlite3

from replies import build_suggested_reply

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "support.db"
DEFAULT_REF_DATE = datetime(2026, 12, 16, 23, 30, 0)

ALLOWED_TICKET_STATUS = {"open", "resolved", "all"}
ALLOWED_CHANNELS = {"all", "whatsapp", "email", "instagram"}
ALLOWED_ORDER_STATUS = {"all", "packed", "shipped", "delivered", "returned"}
ALLOWED_FLAGS = {"all", "any", "delayed_7d", "multi_open"}


def get_connection(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db_from_csv(
    db_path: Path = DEFAULT_DB_PATH,
    orders_csv: Path = BASE_DIR / "orders.csv",
    tickets_csv: Path = BASE_DIR / "tickets.csv",
    force_reload: bool = False,
) -> None:
    """Create indexed SQLite tables and load orders.csv + tickets.csv."""
    if db_path.exists() and not force_reload:
        return

    if db_path.exists() and force_reload:
        db_path.unlink()

    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE orders (
                order_id TEXT PRIMARY KEY,
                customer_phone TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                courier TEXT,
                awb TEXT,
                pincode TEXT,
                items TEXT,
                total INTEGER NOT NULL
            );

            CREATE INDEX idx_orders_phone_created ON orders(customer_phone, created_at DESC);
            CREATE INDEX idx_orders_awb ON orders(awb);
            CREATE INDEX idx_orders_status_created ON orders(status, created_at);

            CREATE TABLE tickets (
                ticket_id TEXT PRIMARY KEY,
                customer_phone TEXT NOT NULL,
                created_at TEXT NOT NULL,
                channel TEXT NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL,
                sent_reply TEXT DEFAULT '',
                resolved_at TEXT DEFAULT ''
            );

            CREATE INDEX idx_tickets_phone_status ON tickets(customer_phone, status);
            CREATE INDEX idx_tickets_status_created ON tickets(status, created_at DESC);
            """
        )

        with open(orders_csv, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            conn.executemany(
                """
                INSERT INTO orders (
                    order_id, customer_phone, customer_name, created_at,
                    status, courier, awb, pincode, items, total
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        row["order_id"].strip(),
                        row["customer_phone"].strip(),
                        row["customer_name"].strip(),
                        row["created_at"].strip(),
                        row["status"].strip().lower(),
                        row["courier"].strip(),
                        row["awb"].strip(),
                        row["pincode"].strip(),
                        row["items"].strip(),
                        int(row["total"]),
                    )
                    for row in reader
                ],
            )

        with open(tickets_csv, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            conn.executemany(
                """
                INSERT INTO tickets (
                    ticket_id, customer_phone, created_at, channel, message, status
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        row["ticket_id"].strip(),
                        row["customer_phone"].strip(),
                        row["created_at"].strip(),
                        row["channel"].strip().lower(),
                        row["message"].strip(),
                        row["status"].strip().lower(),
                    )
                    for row in reader
                ],
            )


def is_delayed_shipment(order: dict, ref_date: datetime = DEFAULT_REF_DATE) -> bool:
    """Flag orders shipped >7 days ago and still not delivered."""
    if order["status"] != "shipped":
        return False
    created = datetime.fromisoformat(order["created_at"])
    return (ref_date - created) > timedelta(days=7)


def _decorate_order(row: sqlite3.Row, ref_date: datetime = DEFAULT_REF_DATE) -> dict:
    item = dict(row)
    item["is_delayed_7d"] = is_delayed_shipment(item, ref_date=ref_date)
    return item


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards so %, _, and \\ are matched literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_customer_orders(
    query: str,
    db_path: Path = DEFAULT_DB_PATH,
    ref_date: datetime = DEFAULT_REF_DATE,
) -> dict:
    """Look up by phone, order ID, or AWB and return all orders for matching customer(s), newest first."""
    q = (query or "").strip()[:64]
    if not q:
        return {"query": q, "matched_phones": [], "orders": [], "multi_open_ticket_phones": []}

    with get_connection(db_path) as conn:
        q_upper = q.upper()
        # Resolve matching customer_phone(s) via indexed lookup on order_id, awb, or phone
        rows = conn.execute(
            """
            SELECT DISTINCT customer_phone
            FROM orders
            WHERE order_id = ?
               OR awb = ?
               OR customer_phone = ?
            LIMIT 25
            """,
            (q_upper, q_upper, q),
        ).fetchall()

        # Fallback prefix phone search (digits only, escaped LIKE) if no exact match
        if not rows and q.isascii() and q.isdigit():
            rows = conn.execute(
                """
                SELECT DISTINCT customer_phone
                FROM orders
                WHERE customer_phone LIKE ? ESCAPE '\\'
                LIMIT 25
                """,
                (f"{_escape_like(q)}%",),
            ).fetchall()

        phones = [r["customer_phone"] for r in rows]
        if not phones:
            return {"query": q, "matched_phones": [], "orders": [], "multi_open_ticket_phones": []}

        phones_json = json.dumps(phones)
        order_rows = conn.execute(
            """
            SELECT *
            FROM orders
            WHERE customer_phone IN (SELECT value FROM json_each(?))
            ORDER BY created_at DESC
            """,
            (phones_json,),
        ).fetchall()

        multi_rows = conn.execute(
            """
            SELECT customer_phone
            FROM tickets
            WHERE customer_phone IN (SELECT value FROM json_each(?)) AND status = 'open'
            GROUP BY customer_phone
            HAVING COUNT(*) > 1
            """,
            (phones_json,),
        ).fetchall()

    return {
        "query": q,
        "matched_phones": phones,
        "orders": [_decorate_order(r, ref_date) for r in order_rows],
        "multi_open_ticket_phones": [r["customer_phone"] for r in multi_rows],
    }


def _enrich_tickets(
    conn: sqlite3.Connection,
    ticket_rows: list[sqlite3.Row],
    open_counts: dict[str, int],
    ref_date: datetime,
) -> list[dict]:
    """Attach customer's latest order, flags, and suggested reply to ticket rows."""
    tickets_out = []
    for t in ticket_rows:
        phone = t["customer_phone"]
        latest_row = conn.execute(
            """
            SELECT *
            FROM orders
            WHERE customer_phone = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (phone,),
        ).fetchone()
        latest_order = _decorate_order(latest_row, ref_date) if latest_row else None
        customer_name = latest_order["customer_name"] if latest_order else "Customer"
        open_ticket_count = open_counts.get(phone, 0)

        tickets_out.append({
            "ticket_id": t["ticket_id"],
            "customer_phone": phone,
            "customer_name": customer_name,
            "created_at": t["created_at"],
            "channel": t["channel"],
            "message": t["message"],
            "status": t["status"],
            "sent_reply": t["sent_reply"],
            "resolved_at": t["resolved_at"],
            "latest_order": latest_order,
            "open_ticket_count": open_ticket_count,
            "flag_multi_open_tickets": open_ticket_count > 1,
            "flag_delayed_7d": bool(latest_order and latest_order["is_delayed_7d"]),
            "suggested_reply": build_suggested_reply(customer_name, latest_order),
        })
    return tickets_out


def query_tickets(
    status: str = "open",
    channel: str = "all",
    order_status: str = "all",
    flag: str = "all",
    q: str = "",
    page: int = 1,
    page_size: int = 8,
    db_path: Path = DEFAULT_DB_PATH,
    ref_date: datetime = DEFAULT_REF_DATE,
) -> dict:
    """Filter and paginate tickets enriched with latest order status and flags."""
    page_size = max(1, min(50, int(page_size)))
    page = max(1, int(page))

    status_norm = (status or "open").strip().lower()
    if status_norm not in ALLOWED_TICKET_STATUS:
        status_norm = "open"

    channel_norm = (channel or "all").strip().lower()
    if channel_norm not in ALLOWED_CHANNELS:
        channel_norm = "all"

    order_status_norm = (order_status or "all").strip().lower()
    if order_status_norm not in ALLOWED_ORDER_STATUS:
        order_status_norm = "all"

    flag_norm = (flag or "all").strip().lower()
    if flag_norm not in ALLOWED_FLAGS:
        flag_norm = "all"

    q_norm = (q or "").strip()[:120].lower()

    with get_connection(db_path) as conn:
        open_counts_rows = conn.execute(
            """
            SELECT customer_phone, COUNT(*) AS cnt
            FROM tickets
            WHERE status = 'open'
            GROUP BY customer_phone
            """
        ).fetchall()
        open_counts = {r["customer_phone"]: r["cnt"] for r in open_counts_rows}

        ticket_rows = conn.execute(
            """
            SELECT *
            FROM tickets
            WHERE (? = 'all' OR status = ?)
              AND (? = 'all' OR channel = ?)
            ORDER BY created_at DESC
            """,
            (status_norm, status_norm, channel_norm, channel_norm),
        ).fetchall()
        enriched = _enrich_tickets(conn, ticket_rows, open_counts, ref_date)

    # Apply order-derived & text filters
    filtered: list[dict] = []
    for t in enriched:
        if order_status_norm and order_status_norm != "all":
            latest = t["latest_order"]
            if not latest or latest["status"] != order_status_norm:
                continue
        if flag_norm == "any" and not (t["flag_delayed_7d"] or t["flag_multi_open_tickets"]):
            continue
        if flag_norm == "delayed_7d" and not t["flag_delayed_7d"]:
            continue
        if flag_norm == "multi_open" and not t["flag_multi_open_tickets"]:
            continue
        if q_norm:
            haystack = " ".join([
                t["ticket_id"],
                t["customer_phone"],
                t["customer_name"],
                t["message"],
                t["latest_order"]["order_id"] if t["latest_order"] else "",
            ]).lower()
            if q_norm not in haystack:
                continue
        filtered.append(t)

    total_items = len(filtered)
    total_pages = max(1, (total_items + page_size - 1) // page_size)
    current_page = min(page, total_pages)
    start_idx = (current_page - 1) * page_size
    items = filtered[start_idx : start_idx + page_size]

    return {
        "items": items,
        "pagination": {
            "page": current_page,
            "page_size": page_size,
            "total_items": total_items,
            "total_pages": total_pages,
            "has_prev": current_page > 1,
            "has_next": current_page < total_pages,
        },
        "filters": {
            "status": status_norm,
            "channel": channel_norm,
            "order_status": order_status_norm,
            "flag": flag_norm,
            "q": q.strip(),
        },
    }


def get_open_tickets_workspace(
    db_path: Path = DEFAULT_DB_PATH,
    ref_date: datetime = DEFAULT_REF_DATE,
) -> dict:
    """Return open tickets enriched with customer's latest order, flags, and editable suggested reply."""
    with get_connection(db_path) as conn:
        open_counts_rows = conn.execute(
            """
            SELECT customer_phone, COUNT(*) AS cnt
            FROM tickets
            WHERE status = 'open'
            GROUP BY customer_phone
            """
        ).fetchall()
        open_counts = {r["customer_phone"]: r["cnt"] for r in open_counts_rows}

        ticket_rows = conn.execute(
            """
            SELECT *
            FROM tickets
            WHERE status = 'open'
            ORDER BY created_at DESC
            """
        ).fetchall()
        tickets_out = _enrich_tickets(conn, ticket_rows, open_counts, ref_date)

        total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        cutoff_iso = (ref_date - timedelta(days=7)).isoformat(timespec="seconds")
        delayed_total = conn.execute(
            """
            SELECT COUNT(*) FROM orders
            WHERE status = 'shipped' AND created_at < ?
            """,
            (cutoff_iso,),
        ).fetchone()[0]
        delayed_orders = conn.execute(
            """
            SELECT * FROM orders
            WHERE status = 'shipped' AND created_at < ?
            ORDER BY created_at ASC
            LIMIT 50
            """,
            (cutoff_iso,),
        ).fetchall()
        delayed_list = [_decorate_order(r, ref_date) for r in delayed_orders]

    return {
        "stats": {
            "total_orders": total_orders,
            "open_tickets": len(tickets_out),
            "delayed_shipments_7d": delayed_total,
            "multi_ticket_customers": sum(1 for c in open_counts.values() if c > 1),
        },
        "tickets": tickets_out,
        "delayed_orders": delayed_list,
    }


def resolve_ticket(
    ticket_id: str,
    reply_text: str,
    db_path: Path = DEFAULT_DB_PATH,
    ref_date: datetime = DEFAULT_REF_DATE,
) -> bool:
    """Save edited support reply and mark ticket resolved."""
    clean_id = (ticket_id or "").strip()
    clean_reply = (reply_text or "").strip()[:2000]
    if not re.fullmatch(r"T\d{1,10}", clean_id) or not clean_reply:
        return False
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE tickets
            SET status = 'resolved', sent_reply = ?, resolved_at = ?
            WHERE ticket_id = ?
            """,
            (clean_reply, ref_date.isoformat(timespec="seconds"), clean_id),
        )
        return cur.rowcount > 0

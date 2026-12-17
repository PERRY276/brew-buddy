"""Tests for Part C: data generation, SQLite indexing, search order, flags, and ticket resolution."""

import csv
from pathlib import Path
import pytest

from db import (
    get_open_tickets_workspace,
    init_db_from_csv,
    query_tickets,
    resolve_ticket,
    search_customer_orders,
)
from generate_data import generate

BASE_DIR = Path(__file__).resolve().parent


@pytest.fixture()
def temp_db(tmp_path):
    orders_p, tickets_p = generate(total_orders=1000, total_tickets=42, out_dir=tmp_path)
    db_path = tmp_path / "test_support.db"
    init_db_from_csv(db_path=db_path, orders_csv=orders_p, tickets_csv=tickets_p, force_reload=True)
    return db_path


def test_generated_orders_count_and_seed_rows(tmp_path):
    orders_p, _ = generate(total_orders=1000, total_tickets=42, out_dir=tmp_path)
    with open(orders_p, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1000
    assert rows[0]["order_id"] == "DB10231"
    assert rows[1]["order_id"] == "DB10232"
    assert rows[2]["order_id"] == "DB10233"
    assert rows[3]["order_id"] == "DB10234"


def test_search_by_order_id_and_awb_returns_all_customer_orders_newest_first(temp_db):
    # Searching DB10231 (Asha R) should return ALL of Asha R's orders newest first (DB10233 before DB10231)
    by_order = search_customer_orders("DB10231", db_path=temp_db)
    order_ids = [o["order_id"] for o in by_order["orders"]]
    assert "DB10233" in order_ids
    assert "DB10231" in order_ids
    assert order_ids.index("DB10233") < order_ids.index("DB10231")

    # Searching by AWB should return the exact same customer's orders
    by_awb = search_customer_orders("DL883201", db_path=temp_db)
    assert [o["order_id"] for o in by_awb["orders"]] == order_ids


def test_flags_and_suggested_replies(temp_db):
    ws = get_open_tickets_workspace(db_path=temp_db)
    assert ws["stats"]["total_orders"] == 1000
    assert ws["stats"]["delayed_shipments_7d"] > 0
    assert ws["stats"]["multi_ticket_customers"] >= 1

    # Verify T501 (Asha R, latest order DB10233 packed, 2 open tickets)
    t501 = next(t for t in ws["tickets"] if t["ticket_id"] == "T501")
    assert t501["latest_order"]["order_id"] == "DB10233"
    assert t501["flag_multi_open_tickets"] is True
    assert "packed" in t501["suggested_reply"].lower()

    # Verify T502 (Meera S, latest order DB10234 returned)
    t502 = next(t for t in ws["tickets"] if t["ticket_id"] == "T502")
    assert t502["latest_order"]["status"] == "returned"
    assert "returned" in t502["suggested_reply"].lower()


def test_resolve_ticket(temp_db):
    ok = resolve_ticket("T501", "Custom edited support reply sent!", db_path=temp_db)
    assert ok is True
    ws = get_open_tickets_workspace(db_path=temp_db)
    assert all(t["ticket_id"] != "T501" for t in ws["tickets"])


def test_ticket_pagination_and_filters(temp_db):
    # Page 1 and Page 2 slicing
    p1 = query_tickets(status="open", page=1, page_size=5, db_path=temp_db)
    p2 = query_tickets(status="open", page=2, page_size=5, db_path=temp_db)
    assert len(p1["items"]) == 5
    assert len(p2["items"]) == 5
    assert p1["pagination"]["has_prev"] is False
    assert p1["pagination"]["has_next"] is True
    assert p2["pagination"]["has_prev"] is True
    assert {t["ticket_id"] for t in p1["items"]}.isdisjoint(
        {t["ticket_id"] for t in p2["items"]}
    )

    # Channel + order_status + flag filters
    wa_only = query_tickets(status="open", channel="whatsapp", page_size=50, db_path=temp_db)
    assert len(wa_only["items"]) > 0
    assert all(t["channel"] == "whatsapp" for t in wa_only["items"])

    returned_only = query_tickets(
        status="open", order_status="returned", page_size=50, db_path=temp_db
    )
    assert any(t["ticket_id"] == "T502" for t in returned_only["items"])
    assert all(t["latest_order"]["status"] == "returned" for t in returned_only["items"])

    multi_flagged = query_tickets(
        status="open", flag="multi_open", page_size=50, db_path=temp_db
    )
    assert any(t["ticket_id"] == "T501" for t in multi_flagged["items"])
    assert all(t["flag_multi_open_tickets"] for t in multi_flagged["items"])

    # Text search filter
    asha_q = query_tickets(status="all", q="Asha R", page_size=50, db_path=temp_db)
    assert len(asha_q["items"]) >= 2
    assert all(t["customer_name"] == "Asha R" for t in asha_q["items"])


def test_security_against_sql_injection_and_wildcards(temp_db):
    payloads = [
        "' OR '1'='1",
        "DB10231'; DROP TABLE orders; --",
        "%' OR 1=1 --",
        "____",
        "9876500011 UNION SELECT * FROM tickets",
    ]
    for payload in payloads:
        res = search_customer_orders(payload, db_path=temp_db)
        assert res["orders"] == [], f"Unexpected match for payload: {payload!r}"

    # Verify orders table is completely intact and invalid ticket_id cannot update
    ws = get_open_tickets_workspace(db_path=temp_db)
    assert ws["stats"]["total_orders"] == 1000
    assert resolve_ticket("T501' OR '1'='1", "hacked", db_path=temp_db) is False
    # Invalid filter enums safely fall back to allowlisted defaults
    safe_t = query_tickets(
        status="open' OR '1'='1",
        channel="whatsapp' OR '1'='1",
        db_path=temp_db,
    )
    assert safe_t["filters"]["status"] == "open"
    assert safe_t["filters"]["channel"] == "all"


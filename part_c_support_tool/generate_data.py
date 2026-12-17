"""Generate 1,00,000 rows (1 lakh) of mixed-bag orders.csv and tickets.csv from the starter rows."""

import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path
import random

BASE_DIR = Path(__file__).resolve().parent

SEED_ORDERS = [
    ["DB10231", "9876500011", "Asha R", "2026-11-20T10:12:00", "shipped", "Delhivery", "DL883201", "560034", "Cold Brew 6-pack x1", "540"],
    ["DB10232", "9876500022", "Rohit K", "2026-11-21T14:40:00", "delivered", "BlueDart", "BD772110", "400050", "Beans 250g x2", "798"],
    ["DB10233", "9876500011", "Asha R", "2026-11-25T09:05:00", "packed", "", "", "560034", "Instant Coffee x3", "747"],
    ["DB10234", "9876500033", "Meera S", "2026-11-18T18:22:00", "returned", "Delhivery", "DL883355", "110017", "Cold Brew 6-pack x1", "540"],
]

SEED_TICKETS = [
    ["T501", "9876500011", "2026-11-26T11:00:00", "whatsapp", "where is my order??", "open"],
    ["T502", "9876500033", "2026-11-26T12:30:00", "email", "I never got my coffee, refund please", "open"],
]

FIRST_NAMES = [
    "Aarav", "Aditi", "Akash", "Ananya", "Arjun", "Bhavna", "Chirag", "Deepika",
    "Dev", "Diya", "Esha", "Farhan", "Gaurav", "Harsh", "Isha", "Kabir", "Karan",
    "Kavya", "Lakshmi", "Manish", "Meera", "Neha", "Nikhil", "Pooja", "Pranjal",
    "Priya", "Rahul", "Rhea", "Rohan", "Rohit", "Sanya", "Siddharth", "Sneha",
    "Tanvi", "Varun", "Vikram", "Yash", "Zoya",
]
LAST_INITIALS = list("ABCDEFGHJKLMNPRSTVYZ")

PINCODES = [
    "560034", "560001", "560102", "400050", "400001", "400076",
    "110017", "110001", "122002", "201301", "500081", "500034",
    "411001", "411014", "600028", "600006", "700019", "700091",
    "380015", "302001", "462016", "682018", "781005", "160017",
]

CATALOG = [
    ("Cold Brew 6-pack", 540),
    ("Hazelnut Cold Brew 6-pack", 599),
    ("Beans 250g", 399),
    ("Instant Coffee", 249),
]

COURIERS = [
    ("Delhivery", "DL"),
    ("BlueDart", "BD"),
    ("Xpressbees", "XB"),
    ("Shadowfax", "SF"),
]

TICKET_MESSAGES = {
    "packed": [
        "Hi, placed my order 2 days ago, has it shipped yet?",
        "where is my order?? still showing packed",
        "Need this before the weekend, please dispatch asap",
        "Can I change my delivery address before dispatch?",
    ],
    "shipped": [
        "Tracking hasn't updated in 4 days, where is my parcel?",
        "Courier says delayed, can you check my shipment?",
        "Where is my coffee order? Taking too long",
        "Order shipped over a week ago and still not delivered!",
    ],
    "delivered": [
        "App says delivered but security guard doesn't have it",
        "Got my box but one bottle leaked during transit",
        "Delivered to wrong flat, please help",
        "Missing Instant Coffee jar from my split shipment",
    ],
    "returned": [
        "Order got returned to origin without a delivery attempt!",
        "Courier never called and marked RTO, please resend or refund",
        "Refund not received yet for returned parcel",
        "Please reship my returned order to office address",
    ],
}


def generate(
    seed: int = 42,
    total_orders: int = 100_000,
    total_tickets: int = 500,
    ref_date: datetime = datetime(2026, 12, 16, 23, 30, 0),
    out_dir: Path = BASE_DIR,
) -> tuple[Path, Path]:
    """Generate mixed-bag orders.csv and tickets.csv preserving starter seed rows."""
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Seed customers kept isolated so their starter order timelines stay exact
    seed_customers = [
        ("9876500011", "Asha R", "560034"),
        ("9876500022", "Rohit K", "400050"),
        ("9876500033", "Meera S", "110017"),
    ]
    used_phones = {c[0] for c in seed_customers}

    # Build ~35,000 synthetic customers so we get both repeat buyers (2-6 orders) & single-order buyers
    num_synth_customers = max(200, min(35_000, total_orders // 3))
    synth_customers: list[tuple[str, str, str]] = []
    prefixes = ("98", "99", "97", "96", "91", "90", "88", "80", "70")
    while len(synth_customers) < num_synth_customers:
        phone = f"{rng.choice(prefixes)}{rng.randint(10000000, 99999999)}"
        if phone in used_phones:
            continue
        used_phones.add(phone)
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_INITIALS)}"
        synth_customers.append((phone, name, rng.choice(PINCODES)))

    orders = list(SEED_ORDERS)
    # Track latest (created_at, status) per synthetic phone so tickets match real latest order status
    latest_by_phone: dict[str, tuple[str, str]] = {}

    for idx in range(len(SEED_ORDERS) + 1, total_orders + 1):
        order_id = f"DB{10230 + idx}"
        phone, name, pincode = rng.choice(synth_customers)
        days_ago = rng.randint(0, 45)
        dt = ref_date - timedelta(
            days=days_ago,
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
            seconds=rng.randint(0, 59),
        )
        created_iso = dt.strftime("%Y-%m-%dT%H:%M:%S")

        # Mixed-bag status distribution across fresh, mid-transit, stuck >7d, delivered, and RTO
        if days_ago <= 1:
            status = rng.choices(["packed", "shipped"], weights=[0.72, 0.28])[0]
        elif days_ago <= 6:
            status = rng.choices(["packed", "shipped", "delivered", "returned"], weights=[0.12, 0.50, 0.35, 0.03])[0]
        else:
            # ~10% delayed >7d shipments, ~78% delivered, ~10% returned, ~2% backlog packed
            status = rng.choices(["packed", "shipped", "delivered", "returned"], weights=[0.02, 0.10, 0.78, 0.10])[0]

        if status == "packed":
            courier, awb = "", ""
        else:
            courier_name, prefix = rng.choice(COURIERS)
            courier = courier_name
            awb = f"{prefix}{rng.randint(100000, 999999)}"

        # Mixed bag: 78% single-SKU (qty 1..4), 22% multi-SKU combo orders
        if rng.random() < 0.78:
            sku, unit_price = rng.choice(CATALOG)
            qty = rng.choices([1, 2, 3, 4], weights=[0.62, 0.24, 0.10, 0.04])[0]
            items_str = f"{sku} x{qty}"
            total_amt = unit_price * qty
        else:
            (sku1, p1), (sku2, p2) = rng.sample(CATALOG, 2)
            q1 = rng.choices([1, 2], weights=[0.75, 0.25])[0]
            q2 = rng.choices([1, 2], weights=[0.80, 0.20])[0]
            items_str = f"{sku1} x{q1} + {sku2} x{q2}"
            total_amt = p1 * q1 + p2 * q2

        orders.append([
            order_id,
            phone,
            name,
            created_iso,
            status,
            courier,
            awb,
            pincode,
            items_str,
            str(total_amt),
        ])

        prev = latest_by_phone.get(phone)
        if prev is None or created_iso > prev[0]:
            latest_by_phone[phone] = (created_iso, status)

    orders_path = out_dir / "orders.csv"
    with open(orders_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "order_id", "customer_phone", "customer_name", "created_at",
            "status", "courier", "awb", "pincode", "items", "total",
        ])
        writer.writerows(orders)

    # Build mixed-bag tickets: seed rows + Asha R repeat ticket + synthetic open/resolved/no-order tickets
    tickets = list(SEED_TICKETS)
    tickets.append([
        "T503",
        "9876500011",
        "2026-12-15T09:15:00",
        "email",
        "Still waiting on my cold brew update from last week!",
        "open",
    ])

    active_phones = list(latest_by_phone.keys())
    rng.shuffle(active_phones)
    # Create repeat open tickets for ~15% of ticketed customers
    repeat_pool = active_phones[: max(2, total_tickets // 12)]
    ticket_idx = 4
    while len(tickets) < total_tickets:
        ticket_id = f"T{500 + ticket_idx}"
        ticket_idx += 1

        # Edge case (~3%): customer who messaged before placing an order / wrong phone
        if rng.random() < 0.03:
            phone = f"98{rng.randint(10000000, 99999999)}"
            while phone in used_phones:
                phone = f"98{rng.randint(10000000, 99999999)}"
            msg = "Placed an order on guest checkout with another number, can you check?"
            t_status = "open"
        else:
            if rng.random() < 0.18 and repeat_pool:
                phone = rng.choice(repeat_pool)
            else:
                phone = active_phones[(ticket_idx * 7) % len(active_phones)]
            _, latest_status = latest_by_phone[phone]
            msg = rng.choice(TICKET_MESSAGES[latest_status])
            t_status = rng.choices(["open", "resolved"], weights=[0.78, 0.22])[0]

        channel = rng.choice(["whatsapp", "email", "instagram"])
        created = ref_date - timedelta(hours=rng.randint(1, 240))
        tickets.append([
            ticket_id,
            phone,
            created.strftime("%Y-%m-%dT%H:%M:%S"),
            channel,
            msg,
            t_status,
        ])

    tickets_path = out_dir / "tickets.csv"
    with open(tickets_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["ticket_id", "customer_phone", "created_at", "channel", "message", "status"])
        writer.writerows(tickets)

    print(f"Generated {len(orders)} orders -> {orders_path}")
    print(f"Generated {len(tickets)} tickets -> {tickets_path}")
    return orders_path, tickets_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate mixed-bag Daily Brew orders & tickets CSVs")
    parser.add_argument("--orders", type=int, default=100_000, help="Total order rows to generate (default: 100000)")
    parser.add_argument("--tickets", type=int, default=500, help="Total ticket rows to generate (default: 500)")
    parser.add_argument("--rebuild-db", action="store_true", help="Also rebuild support.db from the generated CSVs")
    args = parser.parse_args()

    orders_p, tickets_p = generate(total_orders=args.orders, total_tickets=args.tickets)
    if args.rebuild_db:
        from db import DEFAULT_DB_PATH, init_db_from_csv
        init_db_from_csv(DEFAULT_DB_PATH, orders_csv=orders_p, tickets_csv=tickets_p, force_reload=True)
        print(f"Rebuilt SQLite DB -> {DEFAULT_DB_PATH}")

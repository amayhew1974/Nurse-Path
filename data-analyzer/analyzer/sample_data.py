"""Builds a sample SQLite database with realistic, deliberately messy sales data.

The mess is on purpose, so the cleaning step has real work to do:
duplicate rows, stray whitespace, inconsistent capitalisation, currency
strings, mixed date formats, blanks, impossible values and a few outliers.
"""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

REGIONS = ["North", "South", "East", "West", "Central"]
CHANNELS = ["Online", "Retail", "Partner"]
PRODUCTS = {
    "Software": [("Analytics Suite", 480.0), ("Cloud Backup", 120.0), ("Security Pack", 260.0)],
    "Hardware": [("Laptop Pro", 1350.0), ("Monitor 27in", 320.0), ("Docking Station", 210.0)],
    "Services": [("Onboarding", 900.0), ("Support Plan", 600.0), ("Training Day", 1500.0)],
    "Accessories": [("Headset", 85.0), ("Keyboard", 60.0), ("Webcam", 95.0)],
}
SEGMENTS = ["Enterprise", "Small Business", "Consumer", "Public Sector"]
REPS = ["A. Rivera", "J. Chen", "M. Okafor", "S. Patel", "L. Novak", "D. Kim", "R. Silva"]


def _messy_text(rng: random.Random, value: str) -> str:
    roll = rng.random()
    if roll < 0.06:
        return value.upper()
    if roll < 0.12:
        return value.lower()
    if roll < 0.20:
        return f"  {value} "
    return value


def _messy_date(rng: random.Random, d: date) -> str:
    roll = rng.random()
    if roll < 0.70:
        return d.isoformat()
    if roll < 0.85:
        return d.strftime("%m/%d/%Y")
    return d.strftime("%Y/%m/%d")


def _messy_money(rng: random.Random, amount: float) -> str:
    roll = rng.random()
    if roll < 0.75:
        return f"{amount:.2f}"
    if roll < 0.92:
        return f"${amount:,.2f}"
    return f"{amount:,.2f} USD"


def build_sample_database(path: str | Path, seed: int = 7, end: date | None = None) -> Path:
    """Create (or replace) the sample database and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    rng = random.Random(seed)
    end = end or date(2026, 11, 30)
    start = date(end.year - 2, end.month, 1) + timedelta(days=31)
    start = start.replace(day=1)
    days = (end - start).days

    con = sqlite3.connect(path)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE customers (
            customer_id   INTEGER PRIMARY KEY,
            customer_name TEXT,
            segment       TEXT,
            region        TEXT
        );
        CREATE TABLE products (
            product_id   INTEGER PRIMARY KEY,
            product_name TEXT,
            category     TEXT,
            list_price   REAL
        );
        CREATE TABLE orders (
            order_id     TEXT,
            order_date   TEXT,
            customer_id  INTEGER,
            product_id   INTEGER,
            sales_channel TEXT,
            sales_rep    TEXT,
            units        TEXT,
            revenue      TEXT,
            discount_pct TEXT
        );
        """
    )

    customers = []
    for cid in range(1, 401):
        region = rng.choices(REGIONS, weights=[24, 18, 22, 26, 10])[0]
        segment = rng.choices(SEGMENTS, weights=[25, 40, 25, 10])[0]
        customers.append((cid, f"Customer {cid:04d}", _messy_text(rng, segment), _messy_text(rng, region)))
    # A few customers with no region recorded
    for i in rng.sample(range(len(customers)), 8):
        cid, name, seg, _ = customers[i]
        customers[i] = (cid, name, seg, None if i % 2 else "")
    cur.executemany("INSERT INTO customers VALUES (?,?,?,?)", customers)

    products = []
    pid = 1
    for category, items in PRODUCTS.items():
        for name, price in items:
            products.append((pid, name, category, price))
            pid += 1
    cur.executemany("INSERT INTO products VALUES (?,?,?,?)", products)

    # Growth story: online grows, partner shrinks, Services climbs, a Q4 bump.
    rows = []
    n_orders = 4200
    for i in range(n_orders):
        offset = min(days, int((days + 1) * (rng.random() ** 0.85)))  # later dates slightly more common
        d = start + timedelta(days=offset)
        progress = offset / days
        channel = rng.choices(CHANNELS, weights=[30 + 30 * progress, 45, 25 - 12 * progress])[0]
        category = rng.choices(list(PRODUCTS), weights=[30, 30, 15 + 15 * progress, 25])[0]
        prod_idx = [p for p in products if p[2] == category]
        prod = rng.choice(prod_idx)
        cust = rng.choice(customers)
        units = max(1, int(rng.lognormvariate(1.0, 0.6)))
        discount = rng.choice([0, 0, 0, 5, 10, 15])
        seasonal = 1.15 if d.month in (11, 12) else 1.0
        revenue = prod[3] * units * (1 - discount / 100) * seasonal * rng.uniform(0.95, 1.05)
        rows.append(
            [
                f"ORD-{100000 + i}",
                _messy_date(rng, d),
                cust[0],
                prod[0],
                _messy_text(rng, channel),
                rng.choice(REPS),
                str(units),
                _messy_money(rng, revenue),
                f"{discount}%" if rng.random() < 0.3 else str(discount),
            ]
        )

    # Problems the cleaner should catch
    for r in rng.sample(rows, 25):  # blank revenue
        r[7] = ""
    for r in rng.sample(rows, 6):  # impossible negative units
        r[6] = str(-abs(int(r[6])))
    for r in rng.sample(rows, 4):  # data-entry outliers (extra zeros)
        r[7] = f"{float(str(r[7]).replace('$', '').replace(',', '').replace(' USD', '') or 0) * 100:.2f}"
    for r in rng.sample(rows, 5):  # unparseable dates
        r[1] = "not recorded"
    for r in rng.sample(rows, 3):  # missing order id
        r[0] = None
    duplicates = [list(r) for r in rng.sample(rows, 60)]
    rows.extend(duplicates)
    rng.shuffle(rows)

    cur.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    return path


if __name__ == "__main__":  # pragma: no cover
    out = Path(__file__).resolve().parent.parent / "sample_data" / "sample_sales.db"
    print(f"Wrote {build_sample_database(out)}")

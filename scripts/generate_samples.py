"""
Generate three deterministic sample CSVs in data/samples/ that form a
classic star schema: sales (fact) joined to customers and products (dims).

Run once:  python scripts/generate_samples.py
Outputs:   data/samples/customers.csv
           data/samples/products.csv
           data/samples/sales.csv
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

# Deterministic output so re-runs produce identical files.
random.seed(42)

OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "samples"
OUT_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Customers (500 rows)
# ---------------------------------------------------------------------------
SEGMENTS = ["Enterprise", "SMB", "Consumer"]
REGIONS = ["NA", "EMEA", "APAC", "LATAM"]
FIRST_NAMES = [
    "Aisha", "Priya", "Liam", "Noah", "Mei", "Sofia", "Diego", "Emma",
    "Chen", "Omar", "Lucas", "Maya", "Hiro", "Zara", "Ethan", "Ivy",
    "Raj", "Isla", "Oliver", "Nia",
]
LAST_NAMES = [
    "Khan", "Patel", "Smith", "Garcia", "Chen", "Nguyen", "Kim", "Silva",
    "Johnson", "Martinez", "Singh", "Brown", "Wilson", "Lopez", "Ivanov",
]


def write_customers() -> list[int]:
    path = OUT_DIR / "customers.csv"
    ids: list[int] = []
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["customer_id", "name", "email", "segment", "region", "signup_date"])
        for i in range(1, 501):
            first = random.choice(FIRST_NAMES)
            last = random.choice(LAST_NAMES)
            name = f"{first} {last}"
            email = f"{first.lower()}.{last.lower()}{i}@example.com"
            segment = random.choices(SEGMENTS, weights=[1, 3, 6])[0]
            region = random.choices(REGIONS, weights=[4, 3, 3, 1])[0]
            signup = date(2022, 1, 1) + timedelta(days=random.randint(0, 1000))
            w.writerow([i, name, email, segment, region, signup.isoformat()])
            ids.append(i)
    print(f"wrote {path} ({len(ids)} rows)")
    return ids


# ---------------------------------------------------------------------------
# Products (50 rows)
# ---------------------------------------------------------------------------
CATEGORIES = {
    "Electronics": ["Headphones", "Laptop Stand", "USB Hub", "Monitor", "Keyboard",
                    "Webcam", "SSD", "Router", "Charger", "Speaker"],
    "Apparel":    ["T-Shirt", "Hoodie", "Cap", "Socks", "Jacket",
                   "Backpack", "Belt", "Scarf", "Gloves", "Jeans"],
    "Home":       ["Lamp", "Mug", "Blanket", "Candle", "Vase",
                   "Pillow", "Clock", "Mirror", "Plant Pot", "Rug"],
    "Food":       ["Coffee Beans", "Green Tea", "Dark Chocolate", "Granola", "Pasta",
                   "Olive Oil", "Honey", "Spice Mix", "Trail Mix", "Nut Butter"],
}


def write_products() -> list[int]:
    path = OUT_DIR / "products.csv"
    ids: list[int] = []
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["product_id", "name", "category", "unit_price"])
        pid = 1
        for category, names in CATEGORIES.items():
            for name in names:
                base_price = {
                    "Electronics": random.uniform(20, 400),
                    "Apparel":    random.uniform(10, 120),
                    "Home":       random.uniform(8, 90),
                    "Food":       random.uniform(5, 40),
                }[category]
                w.writerow([pid, name, category, round(base_price, 2)])
                ids.append(pid)
                pid += 1
    print(f"wrote {path} ({len(ids)} rows)")
    return ids


# ---------------------------------------------------------------------------
# Sales (10,000 rows)
# ---------------------------------------------------------------------------
def write_sales(customer_ids: list[int], product_ids: list[int]) -> None:
    path = OUT_DIR / "sales.csv"
    today = date.today()
    start = today - timedelta(days=730)  # two years of history
    rows = 0
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "order_id", "order_date", "customer_id", "product_id",
            "quantity", "unit_price_at_sale", "revenue",
        ])
        for order_id in range(1, 10_001):
            order_date = start + timedelta(days=random.randint(0, 730))
            # 1% of rows get a customer_id that is NOT in the dim table,
            # so the Week 2 data-quality agent has something real to catch.
            if random.random() < 0.01:
                cid = max(customer_ids) + random.randint(1, 50)
            else:
                cid = random.choice(customer_ids)
            pid = random.choice(product_ids)
            qty = random.choices([1, 2, 3, 4, 5], weights=[50, 25, 15, 7, 3])[0]
            # Add small per-sale price jitter so analytics has something to show.
            unit_price = round(random.uniform(5, 400), 2)
            revenue = round(unit_price * qty, 2)
            w.writerow([
                order_id, order_date.isoformat(), cid, pid, qty, unit_price, revenue,
            ])
            rows += 1
    print(f"wrote {path} ({rows} rows)")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    customer_ids = write_customers()
    product_ids = write_products()
    write_sales(customer_ids, product_ids)
    print("Sample datasets generated.")
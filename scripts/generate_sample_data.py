"""Generate realistic (and deliberately messy) sample data for a fictional
small business: "Brightside Supply Co.", a hardware distributor with 4 stores.

Outputs to data/raw/:
  - products.csv          product catalog
  - stores.csv            store list
  - sales_2026_MM.xlsx    one Excel export per month, the way a small team
                          typically keeps them (inconsistent headers, mixed
                          date formats, duplicates, typos, blank rows)

The mess is intentional: the ETL has to clean it. Everything is fictional.

Usage:  python scripts/generate_sample_data.py [--months 11] [--seed 42]
"""
from __future__ import annotations

import argparse
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"

STORES = [
    ("ST01", "Downtown", "Austin", "Central"),
    ("ST02", "Riverside", "San Antonio", "South"),
    ("ST03", "Northgate", "Dallas", "North"),
    ("ST04", "Harbor", "Houston", "South"),
]

PRODUCTS = [
    # sku, name, category, unit_cost, list_price
    ("P1001", "Cordless Drill 18V", "Power Tools", 52.0, 89.9),
    ("P1002", "Impact Driver 20V", "Power Tools", 61.0, 109.0),
    ("P1003", "Circular Saw 7in", "Power Tools", 48.0, 79.5),
    ("P1004", "Orbital Sander", "Power Tools", 27.0, 49.9),
    ("P2001", "Claw Hammer 16oz", "Hand Tools", 6.5, 14.9),
    ("P2002", "Screwdriver Set 12pc", "Hand Tools", 8.0, 19.9),
    ("P2003", "Adjustable Wrench 10in", "Hand Tools", 7.2, 16.5),
    ("P2004", "Tape Measure 25ft", "Hand Tools", 4.1, 9.9),
    ("P3001", "Wood Screws 1lb", "Fasteners", 3.0, 7.5),
    ("P3002", "Drywall Anchors 50pc", "Fasteners", 2.4, 6.2),
    ("P3003", "Hex Bolts Kit", "Fasteners", 5.5, 12.9),
    ("P4001", "Interior Paint 1gal", "Paint", 14.0, 29.9),
    ("P4002", "Paint Roller Kit", "Paint", 5.0, 12.5),
    ("P4003", "Painter's Tape 3pk", "Paint", 3.6, 8.9),
    ("P5001", "LED Bulb 4pk", "Electrical", 4.8, 11.9),
    ("P5002", "Extension Cord 25ft", "Electrical", 7.5, 17.9),
    ("P5003", "Smart Plug 2pk", "Electrical", 9.0, 22.0),
    ("P6001", "Garden Hose 50ft", "Outdoor", 13.0, 27.5),
    ("P6002", "Pruning Shears", "Outdoor", 6.0, 15.9),
    ("P6003", "Work Gloves", "Outdoor", 2.2, 6.9),
]

# Seasonality by month (Outdoor sells more in spring/summer, Power Tools in Nov/Dec)
SEASON = {1: 0.85, 2: 0.85, 3: 1.0, 4: 1.1, 5: 1.15, 6: 1.1,
          7: 1.05, 8: 1.0, 9: 0.95, 10: 1.0, 11: 1.25, 12: 1.4}

# Header variants used by different people over the year
HEADER_VARIANTS = [
    ["Order ID", "Date", "Store", "SKU", "Qty", "Unit Price", "Discount %"],
    ["order_id", "order date", "store name", "product code", "quantity", "price", "discount"],
    [" Order #", "Fecha", "Store", "Sku ", "QTY", "Unit price ($)", "Disc"],
]


def month_rows(rng: random.Random, year: int, month: int, start_order: int) -> list[dict]:
    first = date(year, month, 1)
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    days = (nxt - first).days
    rows, order_no = [], start_order
    n_orders = int(rng.randint(260, 320) * SEASON[month])
    for _ in range(n_orders):
        order_no += 1
        d = first + timedelta(days=rng.randrange(days))
        store = rng.choices(STORES, weights=[35, 25, 25, 15])[0]
        for line in range(1, rng.choice([1, 1, 1, 2, 2, 3]) + 1):
            p = rng.choice(PRODUCTS)
            boost = 1.6 if (p[2] == "Outdoor" and month in (4, 5, 6, 7)) else 1.0
            qty = max(1, int(rng.expovariate(1 / (2.2 * boost))) + 1)
            price = round(p[4] * rng.uniform(0.97, 1.03), 2)
            disc = rng.choices([0, 0.05, 0.10, 0.15], weights=[70, 15, 10, 5])[0]
            rows.append(dict(order_id=f"SO-{order_no:06d}", line_no=line, date=d,
                             store=store[1], sku=p[0], qty=qty, price=price, disc=disc))
    return rows, order_no


def make_messy(rng: random.Random, rows: list[dict]) -> pd.DataFrame:
    """Turn clean rows into what a real spreadsheet export looks like."""
    out = []
    for r in rows:
        r = dict(r)
        # mixed date formats
        fmt = rng.choices(["iso", "us", "text"], weights=[60, 30, 10])[0]
        r["date"] = (r["date"].isoformat() if fmt == "iso"
                     else r["date"].strftime("%m/%d/%Y") if fmt == "us"
                     else r["date"].strftime("%b %d, %Y"))
        # inconsistent store names
        r["store"] = rng.choices([r["store"], r["store"].upper(), f" {r['store'].lower()} "],
                                 weights=[80, 10, 10])[0]
        # discount sometimes written as 10 instead of 0.10
        if r["disc"] and rng.random() < 0.3:
            r["disc"] = int(r["disc"] * 100)
        out.append(r)

    # ~1% exact duplicates (same row pasted twice)
    out += [dict(x) for x in rng.sample(out, k=max(1, len(out) // 100))]
    # a few bad rows the ETL must reject
    for _ in range(rng.randint(3, 6)):
        bad = dict(rng.choice(out))
        kind = rng.choice(["neg_qty", "no_sku", "bad_sku", "bad_date"])
        if kind == "neg_qty":
            bad["qty"] = -bad["qty"]
        elif kind == "no_sku":
            bad["sku"] = None
        elif kind == "bad_sku":
            bad["sku"] = "P9999"
        else:
            bad["date"] = "31/31/2026"
        bad["line_no"] = 9  # unique key so it's not merged as a duplicate
        out.append(bad)
    rng.shuffle(out)
    df = pd.DataFrame(out)[["order_id", "date", "store", "sku", "qty", "price", "disc", "line_no"]]
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=11, help="months of 2026 to generate (1-12)")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    RAW.mkdir(parents=True, exist_ok=True)

    pd.DataFrame(STORES, columns=["store_id", "store_name", "city", "region"]).to_csv(RAW / "stores.csv", index=False)
    pd.DataFrame([p[:4] for p in PRODUCTS],
                 columns=["product_id", "product_name", "category", "unit_cost"]).to_csv(RAW / "products.csv", index=False)

    order_no = 0
    for m in range(1, args.months + 1):
        rows, order_no = month_rows(rng, 2026, m, order_no)
        df = make_messy(rng, rows)
        headers = HEADER_VARIANTS[m % len(HEADER_VARIANTS)]
        df = df.rename(columns=dict(zip(["order_id", "date", "store", "sku", "qty", "price", "disc"], headers)))
        df = df.rename(columns={"line_no": "Line"})
        path = RAW / f"sales_2026_{m:02d}.xlsx"
        with pd.ExcelWriter(path, engine="openpyxl") as xw:
            df.to_excel(xw, sheet_name="Sales", index=False)
        print(f"wrote {path.name}: {len(df)} rows")


if __name__ == "__main__":
    main()

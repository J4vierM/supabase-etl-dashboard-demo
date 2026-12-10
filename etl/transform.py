"""T — Transform: clean, validate and standardise the raw sales rows.

Output: (clean, rejects, n_duplicates)
  clean    one row per (order_id, line_no), ready to load
  rejects  rows that failed a rule, with the reason, kept for review
"""
from __future__ import annotations

import pandas as pd


def _parse_dates(s: pd.Series) -> pd.Series:
    """Accept ISO (2026-03-05), US (03/05/2026), text (Mar 05, 2026) and real
    Excel dates. Anything else becomes NaT and is rejected later."""
    out = pd.to_datetime(s, format="ISO8601", errors="coerce")
    for fmt in ("%m/%d/%Y", "%b %d, %Y"):
        miss = out.isna()
        if miss.any():
            out[miss] = pd.to_datetime(s[miss], format=fmt, errors="coerce")
    return out.dt.date


def transform(sales: pd.DataFrame, stores: pd.DataFrame, products: pd.DataFrame
              ) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    df = sales.copy()

    # --- standardise text ---
    df["order_id"] = df["order_id"].astype("string").str.strip().str.upper()
    df["product_id"] = df["product_id"].astype("string").str.strip().str.upper()
    df["store_name"] = df["store_name"].astype("string").str.strip().str.title()

    # --- types ---
    df["order_date"] = _parse_dates(df["order_date"])
    for c in ("line_no", "quantity"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce").round(2)
    disc = pd.to_numeric(df["discount"], errors="coerce").fillna(0)
    df["discount"] = disc.where(disc <= 1, disc / 100).round(3)  # "10" means 10%

    # --- map store name -> id ---
    name_to_id = dict(zip(stores["store_name"].str.title(), stores["store_id"]))
    df["store_id"] = df["store_name"].map(name_to_id)

    # --- validation rules (first failing rule is the reason) ---
    rules = [
        ("missing order_id",       df["order_id"].isna()),
        ("missing product code",   df["product_id"].isna()),
        ("unknown product code",   ~df["product_id"].isin(products["product_id"])),
        ("unknown store",          df["store_id"].isna()),
        ("invalid date",           df["order_date"].isna()),
        ("quantity must be > 0",   ~(df["quantity"] > 0)),
        ("invalid unit price",     ~(df["unit_price"] >= 0)),
        ("discount out of range",  ~df["discount"].between(0, 1)),
    ]
    reason = pd.Series(pd.NA, index=df.index, dtype="string")
    for label, mask in rules:
        reason = reason.mask(reason.isna() & mask.fillna(True), label)

    bad = reason.notna()
    rejects = sales.loc[bad].copy()
    rejects["reason"] = reason[bad]

    clean = df.loc[~bad].copy()
    clean["line_no"] = clean["line_no"].astype(int)
    clean["quantity"] = clean["quantity"].astype(int)

    # --- duplicates: same order line pasted twice -> keep the first ---
    before = len(clean)
    clean = clean.drop_duplicates(subset=["order_id", "line_no"], keep="first")
    n_dup = before - len(clean)

    cols = ["order_id", "line_no", "order_date", "store_id", "product_id",
            "quantity", "unit_price", "discount", "source_file"]
    return clean[cols].reset_index(drop=True), rejects.reset_index(drop=True), n_dup

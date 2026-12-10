"""E — Extract: read every source file from data/raw into pandas."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

# Every header spelling seen in the source files -> canonical column name.
# Add new variants here when someone renames a column in the spreadsheet.
HEADER_MAP = {
    "order_id": "order_id", "order id": "order_id", "order #": "order_id",
    "line": "line_no", "line_no": "line_no",
    "date": "order_date", "order date": "order_date", "fecha": "order_date",
    "store": "store_name", "store name": "store_name",
    "sku": "product_id", "product code": "product_id",
    "qty": "quantity", "quantity": "quantity",
    "unit price": "unit_price", "price": "unit_price", "unit price ($)": "unit_price",
    "discount %": "discount", "discount": "discount", "disc": "discount",
}
REQUIRED = ["order_id", "line_no", "order_date", "store_name", "product_id",
            "quantity", "unit_price", "discount"]


def _canon(header: str) -> str:
    key = re.sub(r"\s+", " ", str(header).strip().lower())
    return HEADER_MAP.get(key, key)


def read_dimensions(raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    stores = pd.read_csv(raw_dir / "stores.csv", dtype=str)
    products = pd.read_csv(raw_dir / "products.csv", dtype={"unit_cost": float})
    return stores, products


def read_sales(raw_dir: Path) -> tuple[pd.DataFrame, list[str]]:
    """Read all monthly Excel exports, normalise headers and stack them.

    We keep the source file and the original row number so any rejected row
    can be traced back to the exact line in the spreadsheet.
    Returns the stacked data and the list of files read.
    """
    frames, files = [], []
    for path in sorted(raw_dir.glob("sales_*.xlsx")):
        df = pd.read_excel(path, sheet_name=0, dtype=object, engine="openpyxl")
        df = df.rename(columns=_canon)
        missing = [c for c in REQUIRED if c not in df.columns]
        if missing:
            raise ValueError(f"{path.name}: unknown header layout, missing {missing}. "
                             f"Add the new spelling to HEADER_MAP in etl/extract.py")
        df = df[REQUIRED].copy()
        df["source_file"] = path.name
        df["source_row"] = df.index + 2  # +1 header row, +1 because Excel is 1-based
        frames.append(df)
        files.append(path.name)
    if not frames:
        raise FileNotFoundError(f"No sales_*.xlsx files found in {raw_dir}")
    return pd.concat(frames, ignore_index=True), files

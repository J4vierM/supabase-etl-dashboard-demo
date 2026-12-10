import pandas as pd

from etl.transform import transform

STORES = pd.DataFrame({"store_id": ["ST01"], "store_name": ["Downtown"], "city": ["Austin"], "region": ["Central"]})
PRODUCTS = pd.DataFrame({"product_id": ["P1001"], "product_name": ["Drill"], "category": ["Power Tools"], "unit_cost": [50.0]})


def _row(**kw):
    base = dict(order_id="so-000001", line_no=1, order_date="2026-03-05", store_name=" downtown ",
                product_id="p1001 ", quantity=2, unit_price=89.9, discount=0,
                source_file="sales_2026_03.xlsx", source_row=2)
    base.update(kw)
    return base


def run(rows):
    return transform(pd.DataFrame(rows), STORES, PRODUCTS)


def test_cleans_text_and_maps_store():
    clean, rejects, _ = run([_row()])
    assert len(rejects) == 0
    r = clean.iloc[0]
    assert (r.order_id, r.product_id, r.store_id) == ("SO-000001", "P1001", "ST01")


def test_parses_mixed_date_formats():
    clean, rejects, _ = run([_row(line_no=1, order_date="2026-03-05"),
                             _row(line_no=2, order_date="03/05/2026"),
                             _row(line_no=3, order_date="Mar 05, 2026")])
    assert len(rejects) == 0
    assert clean["order_date"].astype(str).unique().tolist() == ["2026-03-05"]


def test_discount_written_as_percent():
    clean, _, _ = run([_row(discount=10)])
    assert clean.iloc[0].discount == 0.10


def test_rejects_bad_rows_with_reason():
    _, rejects, _ = run([_row(line_no=1, quantity=-1),
                         _row(line_no=2, product_id="P9999"),
                         _row(line_no=3, order_date="31/31/2026"),
                         _row(line_no=4, product_id=None)])
    assert sorted(rejects["reason"]) == sorted(["quantity must be > 0", "unknown product code",
                                                "invalid date", "missing product code"])


def test_removes_duplicates():
    clean, _, n_dup = run([_row(), _row()])
    assert len(clean) == 1 and n_dup == 1

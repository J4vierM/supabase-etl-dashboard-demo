"""L — Load: upsert into Supabase (PostgreSQL) and record the run.

Upsert = insert new rows, update rows that already exist (same primary key).
That makes the pipeline idempotent: running it twice over the same files
does not duplicate anything.
"""
from __future__ import annotations

import json

import pandas as pd
from sqlalchemy import Engine, MetaData, Table, text
from sqlalchemy.dialects.postgresql import insert

SCHEMA = "sales"
CHUNK = 1000


def _upsert(conn, table: Table, records: list[dict], key: list[str]) -> int:
    n = 0
    for i in range(0, len(records), CHUNK):
        batch = records[i:i + CHUNK]
        stmt = insert(table).values(batch)
        update_cols = {c.name: stmt.excluded[c.name]
                       for c in table.columns if c.name not in key and c.name in batch[0]}
        if "loaded_at" in table.columns:
            update_cols["loaded_at"] = text("now()")
        stmt = stmt.on_conflict_do_update(index_elements=key, set_=update_cols)
        conn.execute(stmt)
        n += len(batch)
    return n


def start_run(engine: Engine, trigger: str) -> int:
    with engine.begin() as conn:
        return conn.execute(
            text(f"insert into {SCHEMA}.etl_runs (trigger) values (:t) returning run_id"),
            {"t": trigger}).scalar_one()


def finish_run(engine: Engine, run_id: int, status: str, **stats) -> None:
    sets = ", ".join(f"{k} = :{k}" for k in stats)
    with engine.begin() as conn:
        conn.execute(
            text(f"update {SCHEMA}.etl_runs set status = :status, finished_at = now()"
                 f"{', ' + sets if sets else ''} where run_id = :run_id"),
            {"status": status, "run_id": run_id, **stats})


def load(engine: Engine, run_id: int, stores: pd.DataFrame, products: pd.DataFrame,
         clean: pd.DataFrame, rejects: pd.DataFrame) -> int:
    """Load everything in ONE transaction: either all of it lands, or nothing."""
    md = MetaData(schema=SCHEMA)
    t_stores = Table("stores", md, autoload_with=engine)
    t_products = Table("products", md, autoload_with=engine)
    t_lines = Table("order_lines", md, autoload_with=engine)
    t_rejects = Table("etl_rejects", md, autoload_with=engine)

    with engine.begin() as conn:
        _upsert(conn, t_stores, stores.to_dict("records"), ["store_id"])
        _upsert(conn, t_products, products.to_dict("records"), ["product_id"])
        n = _upsert(conn, t_lines, clean.to_dict("records"), ["order_id", "line_no"])
        if len(rejects):
            rows = [{"run_id": run_id,
                     "source_file": r.get("source_file"),
                     "source_row": int(r["source_row"]) if pd.notna(r.get("source_row")) else None,
                     "reason": r["reason"],
                     "raw": json.loads(pd.Series(r).drop(["reason"]).to_json(date_format="iso"))}
                    for r in rejects.to_dict("records")]
            conn.execute(t_rejects.insert(), rows)
    return n

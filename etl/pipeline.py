"""Run the whole pipeline: Extract -> Transform -> Load, with an audit log.

Usage:
    python -m etl.pipeline              # loads into DATABASE_URL
    python -m etl.pipeline --dry-run    # no database: just shows what would load

DATABASE_URL comes from the environment (GitHub Secret in CI, .env locally).
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine

from etl.extract import read_dimensions, read_sales
from etl.transform import transform

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
log = logging.getLogger("etl")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="run E and T only, print a summary")
    ap.add_argument("--trigger", default=os.getenv("ETL_TRIGGER", "local"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    # E
    stores, products = read_dimensions(RAW)
    sales, files = read_sales(RAW)
    log.info("extract: %d files, %d rows", len(files), len(sales))

    # T
    clean, rejects, n_dup = transform(sales, stores, products)
    log.info("transform: %d valid, %d rejected, %d duplicates removed",
             len(clean), len(rejects), n_dup)
    if len(rejects):
        log.info("reject reasons: %s", rejects["reason"].value_counts().to_dict())

    stats = dict(files_read=len(files), rows_read=len(sales), rows_valid=len(clean),
                 rows_rejected=len(rejects), rows_duplicate=n_dup)
    if args.dry_run:
        log.info("dry run: nothing loaded. %s", stats)
        return 0

    # L
    from dotenv import load_dotenv  # only needed when we actually connect
    from etl.load import finish_run, load, start_run
    load_dotenv()
    url = os.getenv("DATABASE_URL")
    if not url:
        log.error("DATABASE_URL is not set (see .env.example)")
        return 2
    engine = create_engine(url, pool_pre_ping=True)
    run_id = start_run(engine, args.trigger)
    try:
        n = load(engine, run_id, stores, products, clean, rejects)
    except Exception as exc:  # record the failure, then fail the job
        finish_run(engine, run_id, "failed", message=str(exc)[:500], **stats)
        log.exception("load failed (run %s)", run_id)
        return 1
    finish_run(engine, run_id, "success", rows_upserted=n, **stats)
    log.info("load: run %s upserted %d rows", run_id, n)
    return 0


if __name__ == "__main__":
    sys.exit(main())

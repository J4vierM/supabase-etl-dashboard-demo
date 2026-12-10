# Excel → Supabase → Dashboard: an automated sales pipeline

A small, production-style **ETL pipeline** for a typical small business that runs on spreadsheets.
Monthly Excel exports (with real-world mess: different headers, mixed date formats, duplicates, typos)
are cleaned, validated and loaded into a **Supabase (PostgreSQL)** database every day by **GitHub Actions**,
and a **Streamlit** dashboard shows the KPIs.

> All data is fictional ("Brightside Supply Co.", a hardware distributor with 4 stores).

**Live dashboard:** https://brightside-sales-demo.streamlit.app

## Architecture

```mermaid
flowchart LR
    A[Excel / CSV files<br/>data/raw] -->|pandas, openpyxl| B[Extract]
    B --> C[Transform<br/>clean + validate]
    C -->|SQLAlchemy upsert| D[(Supabase<br/>PostgreSQL)]
    C -. rejected rows + reason .-> D
    E[GitHub Actions<br/>daily cron] -. runs .-> B
    F[GitHub Secrets] -. DATABASE_URL .-> E
    D -->|read-only user| G[Streamlit dashboard]
```

| Step | What it does | Tools |
|---|---|---|
| **Extract** | Reads every `sales_*.xlsx` + `products.csv` + `stores.csv`. Maps each file's header spelling to one standard layout. | pandas, openpyxl |
| **Transform** | Trims and standardises text, parses 3 date formats, fixes discounts written as `10` instead of `0.10`, maps store names to IDs, removes duplicated lines and **rejects invalid rows with a reason** (unknown product, negative quantity, impossible date…). | pandas |
| **Load** | Upserts into PostgreSQL in a single transaction. Re-running never duplicates data (idempotent). Every run is logged in `etl_runs`; rejected rows go to `etl_rejects` for review. | SQLAlchemy, psycopg |
| **Schedule** | Runs tests, then the pipeline, every day at 09:00 UTC (plus a manual "Run workflow" button). | GitHub Actions |
| **Serve** | KPI views in SQL; dashboard with filters, monthly trend, category mix, top products and pipeline health. | PostgreSQL views, Streamlit |

### Design choices

- **Nothing is silently dropped.** Bad rows are kept with the file, row number and reason, so the business can fix the source.
- **Least privilege.** Tables live in a `sales` schema that is not exposed by Supabase's public API. The dashboard connects with a read-only user that can only `SELECT` the KPI views.
- **Secrets stay out of the code.** Connection strings come from GitHub Secrets / Streamlit secrets / a local `.env` (git-ignored).
- **Tested.** The cleaning rules have unit tests (`pytest`) that run before every load.

## Run it yourself

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-etl.txt streamlit

python scripts/generate_sample_data.py      # creates the messy sample files in data/raw
python -m pytest                            # tests
python -m etl.pipeline --dry-run            # extract + transform only, no database needed
```

To load into your own database:

1. Create a Supabase project and run `sql/01_schema.sql` (and `sql/02_dashboard_role.sql` with your own password) in the SQL editor.
2. Copy `.env.example` to `.env` and paste the **Session pooler** connection strings.
3. `python -m etl.pipeline`, then `streamlit run dashboard/app.py`.

For the daily schedule, add `DATABASE_URL` as a repository secret (Settings → Secrets and variables → Actions).

## Project structure

```
etl/            extract.py · transform.py · load.py · pipeline.py
sql/            01_schema.sql (tables, KPI views, audit log) · 02_dashboard_role.sql
dashboard/      app.py (Streamlit)
scripts/        generate_sample_data.py
tests/          test_transform.py
.github/workflows/etl.yml
```

## Adapting it to your business

The same pattern works for any recurring spreadsheet or export: inventory, invoices, ERP or POS exports,
Google Forms, or API data. Typically only `HEADER_MAP`, the validation rules and the KPI views change.

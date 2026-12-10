"""Streamlit dashboard: reads the KPI views from Supabase (read-only user).

Run locally:  streamlit run dashboard/app.py
Secrets:      DATABASE_URL_READONLY in .streamlit/secrets.toml or the environment
"""
from __future__ import annotations

import os

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Brightside Supply · Sales dashboard", page_icon="📊", layout="wide")


def _db_url() -> str | None:
    try:
        return st.secrets["DATABASE_URL_READONLY"]
    except Exception:
        try:  # local development: read .env if python-dotenv is installed
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        return os.getenv("DATABASE_URL_READONLY")


@st.cache_resource
def engine():
    return create_engine(_db_url(), pool_pre_ping=True)


@st.cache_data(ttl=600)
def q(sql: str) -> pd.DataFrame:
    with engine().connect() as c:
        return pd.read_sql(text(sql), c)


if not _db_url():
    st.error("No database configured. Set DATABASE_URL_READONLY (see README).")
    st.stop()

st.title("Brightside Supply Co. — Sales dashboard")
st.caption("Fictional data. Pipeline: Excel/CSV → Python (pandas) → Supabase PostgreSQL → this dashboard. "
           "Refreshed automatically every day by GitHub Actions.")

daily = q("select * from sales.v_daily")
daily["order_date"] = pd.to_datetime(daily["order_date"])
num = ["revenue", "gross_margin", "units", "orders"]
daily[num] = daily[num].astype(float)

# ---------- filters ----------
with st.sidebar:
    st.header("Filters")
    dmin, dmax = daily["order_date"].min().date(), daily["order_date"].max().date()
    rng = st.date_input("Date range", (dmin, dmax), min_value=dmin, max_value=dmax)
    stores = st.multiselect("Store", sorted(daily["store_name"].unique()))
    cats = st.multiselect("Category", sorted(daily["category"].unique()))

f = daily
if isinstance(rng, tuple) and len(rng) == 2:
    f = f[(f["order_date"].dt.date >= rng[0]) & (f["order_date"].dt.date <= rng[1])]
if stores:
    f = f[f["store_name"].isin(stores)]
if cats:
    f = f[f["category"].isin(cats)]

# ---------- KPIs ----------
rev, mar = f["revenue"].sum(), f["gross_margin"].sum()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Revenue", f"${rev:,.0f}")
c2.metric("Gross margin", f"${mar:,.0f}", f"{(mar / rev if rev else 0):.1%} of revenue", delta_color="off")
c3.metric("Units sold", f"{f['units'].sum():,.0f}")
n_days = max(f["order_date"].nunique(), 1)
c4.metric("Avg revenue per day", f"${rev / n_days:,.0f}")

# ---------- charts ----------
left, right = st.columns([3, 2])
with left:
    st.subheader("Monthly revenue by store")
    m = (f.assign(month=f["order_date"].dt.to_period("M").dt.to_timestamp())
           .pivot_table(index="month", columns="store_name", values="revenue", aggfunc="sum")
           .fillna(0))
    st.bar_chart(m, height=340)
with right:
    st.subheader("Revenue by category")
    cat = f.groupby("category")["revenue"].sum().sort_values(ascending=True)
    st.bar_chart(cat, horizontal=True, height=340)

st.subheader("Top 10 products")
prod = q("select * from sales.v_product_performance order by revenue desc limit 10")
prod[["revenue", "gross_margin"]] = prod[["revenue", "gross_margin"]].astype(float)
st.dataframe(prod, hide_index=True, width="stretch",
             column_config={"revenue": st.column_config.NumberColumn(format="$%,.0f"),
                            "gross_margin": st.column_config.NumberColumn(format="$%,.0f")})

# ---------- pipeline health ----------
st.subheader("Pipeline health")
run = q("select * from sales.v_last_run")
if len(run):
    r = run.iloc[0]
    h1, h2, h3, h4 = st.columns(4)
    h1.metric("Last run", str(r["status"]).upper())
    h2.metric("Finished (UTC)", pd.to_datetime(r["finished_at"]).strftime("%Y-%m-%d %H:%M") if pd.notna(r["finished_at"]) else "—")
    h3.metric("Rows loaded", f"{int(r['rows_upserted'] or 0):,}")
    h4.metric("Rows rejected", f"{int(r['rows_rejected'] or 0):,}",
              help="Rows that failed a validation rule (bad date, unknown product, negative quantity…). "
                   "They are logged with the reason, not silently dropped.")

"""Streamlit dashboard: reads the KPI views from Supabase (read-only user).

Run locally:  streamlit run dashboard/app.py
Secrets:      DATABASE_URL_READONLY in .streamlit/secrets.toml or the environment
"""
from __future__ import annotations

import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Brightside Supply · Sales dashboard", page_icon=str(Path(__file__).parent / "assets" / "favicon.png"), layout="wide")

# Palette: two main colors (navy, cream) + one accent used sparingly (coral)
NAVY, CREAM, CORAL = "#14213D", "#F4EDE0", "#FF6B5B"
STORE_COLORS = [NAVY, "#4A6491", "#93A6C4", "#C9D3E3"]  # navy tints
GRID = "#DACDB5"

st.markdown(f"""
<style>
  .block-container {{ padding-top: 2.2rem; }}
  .hero {{
    background: radial-gradient(120% 140% at 85% 0%, #2B3D66 0%, {NAVY} 55%);
    color: {CREAM}; border-radius: 22px; padding: 2.1rem 2.4rem 1.9rem; margin-bottom: 1.4rem;
    position: relative; overflow: hidden;
  }}
  .hero:after {{
    content: ""; position: absolute; right: -60px; top: -60px; width: 240px; height: 240px;
    border-radius: 50%; background: {CORAL}; opacity: .18; filter: blur(30px);
  }}
  .hero .tag {{
    display: inline-block; font-size: .72rem; letter-spacing: .08em; text-transform: uppercase;
    border: 1px solid rgba(244,237,224,.35); border-radius: 999px; padding: .2rem .7rem; margin-bottom: .9rem;
  }}
  .hero .tag .dot {{ display: inline-block; width: 7px; height: 7px; border-radius: 50%;
                     background: {CORAL}; margin-right: .55rem; vertical-align: middle; }}
  .hero h1 {{ font-family: Manrope, sans-serif; font-weight: 300; font-size: 2.6rem; line-height: 1.1;
             color: {CREAM}; margin: 0 0 .6rem; padding: 0; letter-spacing: -.02em; }}
  .hero p {{ color: rgba(244,237,224,.72); font-size: .92rem; margin: 0; max-width: 60rem; }}
  .hero .bar {{ width: 64px; height: 3px; background: {CORAL}; margin-top: 1.2rem; border-radius: 2px; }}
  [data-testid="stMetric"] {{
    background: #FBF7F0; border: 1px solid {GRID}; border-radius: 16px; padding: 1rem 1.2rem;
  }}
  [data-testid="stMetricLabel"] p {{ text-transform: uppercase; letter-spacing: .06em; font-size: .72rem; opacity: .7; }}
  [data-testid="stMetricValue"] {{ font-family: Manrope, sans-serif; font-weight: 400; }}
  h3 {{ letter-spacing: -.01em; }}
</style>
""", unsafe_allow_html=True)


def chart_theme(c: alt.Chart) -> alt.Chart:
    return (c.configure(font="Inter", background="transparent")
             .configure_view(stroke=None)
             .configure_axis(labelColor=NAVY, titleColor=NAVY, gridColor=GRID, domainColor=GRID,
                             tickColor=GRID, labelFontSize=11, titleFontSize=11, titleFontWeight=400)
             .configure_legend(labelColor=NAVY, titleColor=NAVY, orient="bottom", title=None,
                               symbolType="circle", labelFontSize=11))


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

st.markdown("""
<div class="hero">
  <div class="tag"><span class="dot"></span>Live · refreshed daily by GitHub Actions</div>
  <h1>Brightside Supply Co.<br>Sales dashboard</h1>
  <p>Fictional data. Pipeline: Excel/CSV → Python (pandas) → Supabase PostgreSQL → this dashboard.</p>
  <div class="bar"></div>
</div>
""", unsafe_allow_html=True)

daily = q("select * from sales.v_daily")
daily["order_date"] = pd.to_datetime(daily["order_date"])
num = ["revenue", "gross_margin", "units", "orders"]
daily[num] = daily[num].astype(float)

# ---------- filters ----------
with st.sidebar:
    st.markdown("### Filters")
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
           .groupby(["month", "store_name"], as_index=False)["revenue"].sum())
    m["label"] = m["month"].dt.strftime("%b %Y")
    month_order = m.sort_values("month")["label"].unique().tolist()
    store_order = sorted(daily["store_name"].unique())
    bars = alt.Chart(m).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=alt.X("label:O", sort=month_order, title=None,
                axis=alt.Axis(grid=False, labelAngle=0, labelExpr="slice(datum.label, 0, 3)")),
        y=alt.Y("sum(revenue):Q", title=None, axis=alt.Axis(format="$~s", tickCount=5)),
        color=alt.Color("store_name:N", sort=store_order,
                        scale=alt.Scale(domain=store_order, range=STORE_COLORS[:len(store_order)])),
        order=alt.Order("store_name:N", sort="descending"),
        tooltip=[alt.Tooltip("label:N", title="Month"),
                 alt.Tooltip("store_name:N", title="Store"),
                 alt.Tooltip("revenue:Q", title="Revenue", format="$,.0f")],
    ).properties(height=340)
    st.altair_chart(chart_theme(bars), width="stretch")
with right:
    st.subheader("Revenue by category")
    cat = f.groupby("category", as_index=False)["revenue"].sum().sort_values("revenue", ascending=False)
    cat["top"] = cat["revenue"].eq(cat["revenue"].max())
    base = alt.Chart(cat).encode(
        y=alt.Y("category:N", sort="-x", title=None, axis=alt.Axis(grid=False, ticks=False, domain=False)),
        x=alt.X("revenue:Q", title=None, axis=alt.Axis(format="$~s", tickCount=4)),
    )
    hbars = base.mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, size=22).encode(
        color=alt.condition("datum.top", alt.value(CORAL), alt.value(NAVY)),
        tooltip=[alt.Tooltip("category:N", title="Category"),
                 alt.Tooltip("revenue:Q", title="Revenue", format="$,.0f")],
    )
    labels = base.mark_text(align="left", dx=6, color=NAVY, fontSize=11).encode(
        text=alt.Text("revenue:Q", format="$,.0f"))
    st.altair_chart(chart_theme((hbars + labels).properties(height=340)), width="stretch")

st.subheader("Top 10 products")
prod = q("select * from sales.v_product_performance order by revenue desc limit 10")
prod[["revenue", "gross_margin"]] = prod[["revenue", "gross_margin"]].astype(float)
prod["margin_pct"] = 100 * prod["gross_margin"] / prod["revenue"]
st.dataframe(prod, hide_index=True, width="stretch",
             column_config={"product_id": "Product ID", "product_name": "Product",
                            "category": "Category",
                            "units": st.column_config.NumberColumn("Units", format="%,d"),
                            "revenue": st.column_config.ProgressColumn(
                                "Revenue", format="$%,.0f", min_value=0,
                                max_value=float(prod["revenue"].max() or 1), color=NAVY),
                            "gross_margin": st.column_config.NumberColumn("Gross margin", format="$%,.0f"),
                            "margin_pct": st.column_config.NumberColumn("Margin %", format="%.1f%%")})

# ---------- pipeline health ----------
st.subheader("Pipeline health")
run = q("select * from sales.v_last_run")
if len(run):
    r = run.iloc[0]
    h1, h2, h3, h4 = st.columns(4)
    h1.metric("Last run", str(r["status"]).upper())
    h2.metric("Finished (UTC)", pd.to_datetime(r["finished_at"]).strftime("%d %b") + " · " + pd.to_datetime(r["finished_at"]).strftime("%H:%M") if pd.notna(r["finished_at"]) else "—")
    h3.metric("Rows loaded", f"{int(r['rows_upserted'] or 0):,}")
    h4.metric("Rows rejected", f"{int(r['rows_rejected'] or 0):,}",
              help="Rows that failed a validation rule (bad date, unknown product, negative quantity…). "
                   "They are logged with the reason, not silently dropped.")

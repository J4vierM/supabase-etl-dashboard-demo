-- Schema for the demo pipeline. Run once in the Supabase SQL editor.
-- Everything lives in a dedicated schema ("sales"), not in "public", so it is
-- NOT exposed through Supabase's auto-generated REST API. Only the pipeline
-- and the dashboard reach it, through a direct Postgres connection.

create schema if not exists sales;

-- ---------- dimensions ----------
create table if not exists sales.stores (
    store_id    text primary key,
    store_name  text not null unique,
    city        text not null,
    region      text not null
);

create table if not exists sales.products (
    product_id    text primary key,
    product_name  text not null,
    category      text not null,
    unit_cost     numeric(10,2) not null check (unit_cost >= 0)
);

-- ---------- facts ----------
create table if not exists sales.order_lines (
    order_id     text        not null,
    line_no      int         not null,
    order_date   date        not null,
    store_id     text        not null references sales.stores(store_id),
    product_id   text        not null references sales.products(product_id),
    quantity     int         not null check (quantity > 0),
    unit_price   numeric(10,2) not null check (unit_price >= 0),
    discount     numeric(4,3)  not null default 0 check (discount between 0 and 1),
    source_file  text        not null,
    loaded_at    timestamptz not null default now(),
    primary key (order_id, line_no)
);
create index if not exists order_lines_date_idx on sales.order_lines (order_date);

-- ---------- pipeline audit ----------
create table if not exists sales.etl_runs (
    run_id         bigint generated always as identity primary key,
    started_at     timestamptz not null default now(),
    finished_at    timestamptz,
    status         text not null default 'running',   -- running | success | failed
    trigger        text,                               -- schedule | manual | local
    files_read     int,
    rows_read      int,
    rows_valid     int,
    rows_rejected  int,
    rows_duplicate int,
    rows_upserted  int,
    message        text
);

create table if not exists sales.etl_rejects (
    run_id       bigint references sales.etl_runs(run_id) on delete cascade,
    source_file  text,
    source_row   int,
    reason       text,
    raw          jsonb
);

-- ---------- KPI views (what the dashboard reads) ----------
create or replace view sales.v_order_lines as
select l.*,
       s.store_name, s.city, s.region,
       p.product_name, p.category,
       round(l.quantity * l.unit_price * (1 - l.discount), 2)               as revenue,
       round(l.quantity * l.unit_price * (1 - l.discount)
             - l.quantity * p.unit_cost, 2)                                  as gross_margin
from sales.order_lines l
join sales.stores   s using (store_id)
join sales.products p using (product_id);

create or replace view sales.v_daily as
select order_date, store_name, region, category,
       sum(revenue)       as revenue,
       sum(gross_margin)  as gross_margin,
       sum(quantity)      as units,
       count(distinct order_id) as orders
from sales.v_order_lines
group by 1,2,3,4;

create or replace view sales.v_monthly_kpis as
select date_trunc('month', order_date)::date        as month,
       sum(revenue)                                  as revenue,
       sum(gross_margin)                             as gross_margin,
       round(sum(gross_margin) / nullif(sum(revenue),0), 4) as margin_pct,
       count(distinct order_id)                      as orders,
       round(sum(revenue) / nullif(count(distinct order_id),0), 2) as avg_order_value
from sales.v_order_lines
group by 1
order by 1;

create or replace view sales.v_product_performance as
select product_id, product_name, category,
       sum(quantity)      as units,
       sum(revenue)       as revenue,
       sum(gross_margin)  as gross_margin
from sales.v_order_lines
group by 1,2,3;

create or replace view sales.v_last_run as
select * from sales.etl_runs order by run_id desc limit 1;

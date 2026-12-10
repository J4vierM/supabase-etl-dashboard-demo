-- Read-only login for the public dashboard (least privilege).
-- The dashboard can only SELECT the KPI views: it cannot see raw tables,
-- the reject log, or write anything. If its password leaked, nobody could
-- modify the data.
--
-- Replace the password below before running (use a long random one) and
-- run in the Supabase SQL editor.

create role dashboard_reader with login password 'CHANGE_ME_long_random_password';

grant usage on schema sales to dashboard_reader;
grant select on sales.v_daily,
                sales.v_monthly_kpis,
                sales.v_product_performance,
                sales.v_last_run
to dashboard_reader;

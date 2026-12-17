-- Daily revenue as finance first saw it, before any restatement arrives.
CREATE OR REPLACE TABLE workspace.lab.gold_daily_revenue_baseline AS
SELECT CAST(order_ts AS DATE) AS order_date,
       COUNT(*) AS orders,
       ROUND(SUM(amount), 2) AS revenue
FROM workspace.lab.silver_orders_uniform
WHERE status <> 'CANCELLED'
GROUP BY 1;

SELECT COUNT(*) AS days, ROUND(SUM(revenue), 2) AS total_revenue
FROM workspace.lab.gold_daily_revenue_baseline;

-- Daily revenue after seven nights of restatements, for both spreads.
CREATE OR REPLACE TABLE workspace.lab.gold_daily_revenue_current AS
SELECT 'uniform' AS spread, CAST(order_ts AS DATE) AS order_date,
       COUNT(*) AS orders, ROUND(SUM(amount), 2) AS revenue
FROM workspace.lab.silver_orders_uniform WHERE status <> 'CANCELLED' GROUP BY 1, 2
UNION ALL
SELECT 'recent', CAST(order_ts AS DATE), COUNT(*), ROUND(SUM(amount), 2)
FROM workspace.lab.silver_orders_recent  WHERE status <> 'CANCELLED' GROUP BY 1, 2;

-- The trailing day of the generated history is partial AND collects the
-- late-arriving inserts, so it moves by orders of magnitude for reasons that
-- are an artefact of the data generator, not of Delta. Excluded throughout.
--
-- Note: the Statement Execution API runs each statement in its own session,
-- so a TEMP VIEW does not survive to the next one. Inline the subquery.
SELECT c.spread,
       COUNT(*) AS closed_days,
       SUM(CASE WHEN ABS(c.revenue - b.revenue) > 0.005 THEN 1 ELSE 0 END) AS days_restated,
       ROUND(100.0 * SUM(CASE WHEN ABS(c.revenue - b.revenue) > 0.005 THEN 1 ELSE 0 END)
             / COUNT(*), 1) AS pct_restated,
       ROUND(SUM(c.revenue - b.revenue), 2) AS net_change,
       ROUND(MAX(ABS(c.revenue - b.revenue)), 2) AS largest_day_move
FROM workspace.lab.gold_daily_revenue_baseline b
JOIN workspace.lab.gold_daily_revenue_current  c USING (order_date)
WHERE b.order_date < (SELECT MAX(order_date)
                      FROM workspace.lab.gold_daily_revenue_baseline)
GROUP BY c.spread ORDER BY c.spread;

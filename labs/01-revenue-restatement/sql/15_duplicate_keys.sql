SELECT spread, batch_day, COUNT(*) AS change_rows,
       COUNT(DISTINCT order_id) AS distinct_orders,
       COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows
FROM workspace.lab.bronze_changes
WHERE batch_day = 1 GROUP BY spread, batch_day ORDER BY spread;

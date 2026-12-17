-- N2: the pre-restatement number must still be readable, or "what did we
-- report on the day" has no answer.
SELECT 'version 1 (before any MERGE)' AS reading,
       COUNT(*) AS orders, ROUND(SUM(amount), 2) AS revenue
FROM workspace.lab.silver_orders_uniform VERSION AS OF 1
WHERE status <> 'CANCELLED'
UNION ALL
SELECT 'current', COUNT(*), ROUND(SUM(amount), 2)
FROM workspace.lab.silver_orders_uniform
WHERE status <> 'CANCELLED';

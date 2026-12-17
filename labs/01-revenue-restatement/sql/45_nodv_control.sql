-- Control: the same MERGE against a table with deletion vectors disabled.
-- This is the copy-on-write behaviour Snowflake has no way to opt out of,
-- and the contrast is the point of the lab.
CREATE OR REPLACE TABLE workspace.lab.silver_orders_nodv
CLUSTER BY (order_ts)
TBLPROPERTIES (delta.enableDeletionVectors = false) AS
SELECT * FROM workspace.lab.bronze_orders;

MERGE INTO workspace.lab.silver_orders_nodv t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes
  FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 1
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

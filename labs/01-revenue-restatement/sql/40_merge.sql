-- Apply the change feed one day at a time, as a nightly job would.
-- The source is deduplicated to the latest event per order_id: a feed
-- carrying two events for one key makes Delta refuse the MERGE outright
-- (DELTA_MULTIPLE_SOURCE_ROW_MATCHING_TARGET_ROW_IN_MERGE) rather than
-- silently picking one. Measured on day 1: 138 duplicate rows in a
-- uniform batch, 2772 in a recent one.
--
-- Same statement, same row counts, two target tables. The only
-- difference is which rows the restatements touch.

MERGE INTO workspace.lab.silver_orders_uniform t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 1
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_uniform t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 2
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_uniform t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 3
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_uniform t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 4
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_uniform t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 5
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_uniform t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 6
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_uniform t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 7
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_recent t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'recent' AND batch_day = 1
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_recent t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'recent' AND batch_day = 2
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_recent t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'recent' AND batch_day = 3
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_recent t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'recent' AND batch_day = 4
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_recent t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'recent' AND batch_day = 5
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_recent t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'recent' AND batch_day = 6
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

MERGE INTO workspace.lab.silver_orders_recent t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'recent' AND batch_day = 7
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

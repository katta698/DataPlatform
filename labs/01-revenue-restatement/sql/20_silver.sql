-- Two identical silver tables so the same MERGE can be measured twice:
-- one fed restatements spread across 24 months, one fed restatements
-- confined to the last 30 days. Same row counts, different write cost.
CREATE OR REPLACE TABLE workspace.lab.silver_orders_uniform
CLUSTER BY (order_ts) AS
SELECT * FROM workspace.lab.bronze_orders;

CREATE OR REPLACE TABLE workspace.lab.silver_orders_recent
CLUSTER BY (order_ts) AS
SELECT * FROM workspace.lab.bronze_orders;

-- The change feed, with the batch day recovered from the file name.
CREATE OR REPLACE TABLE workspace.lab.bronze_changes AS
SELECT
  regexp_extract(_metadata.file_path, 'changes/(uniform|recent)/', 1) AS spread,
  try_cast(regexp_extract(_metadata.file_path, 'changes_day_([0-9]+)', 1) AS INT) AS batch_day,
  *
FROM read_files(
  '/Volumes/workspace/lab/raw/changes/',
  format => 'csv', header => true, recursiveFileLookup => true,
  schema => 'change_op STRING, change_ts TIMESTAMP, order_id BIGINT,
             customer_id BIGINT, order_ts TIMESTAMP, status STRING,
             amount DOUBLE, region STRING, channel STRING, notes STRING'
);

SELECT spread, batch_day, change_op, COUNT(*) AS rows
FROM workspace.lab.bronze_changes
GROUP BY ALL ORDER BY spread, batch_day, change_op;

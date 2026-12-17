-- Bronze: land the generated CSV as Delta, schema declared rather than inferred.
CREATE OR REPLACE TABLE workspace.lab.bronze_orders AS
SELECT * FROM read_files(
  '/Volumes/workspace/lab/raw/orders/',
  format => 'csv',
  header => true,
  schema => 'order_id BIGINT, customer_id BIGINT, order_ts TIMESTAMP,
             status STRING, amount DOUBLE, region STRING, channel STRING,
             notes STRING'
);

CREATE OR REPLACE TABLE workspace.lab.bronze_customers AS
SELECT * FROM read_files(
  '/Volumes/workspace/lab/raw/customers.csv.gz',
  format => 'csv',
  header => true,
  schema => 'customer_id BIGINT, customer_name STRING, country STRING,
             segment STRING, signup_date DATE'
);

SELECT 'bronze_orders' AS tbl, COUNT(*) AS rows,
       MIN(order_ts) AS first_ts, MAX(order_ts) AS last_ts
FROM workspace.lab.bronze_orders
UNION ALL
SELECT 'bronze_customers', COUNT(*), NULL, NULL
FROM workspace.lab.bronze_customers;

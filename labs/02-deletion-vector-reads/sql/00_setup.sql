-- A table whose deletion vectors have not yet been compacted away. The lab 01
-- tables cannot be reused: predictive optimization has already materialised
-- theirs, which is the state this lab is trying to measure before.
CREATE OR REPLACE TABLE workspace.lab.dvread_orders
CLUSTER BY (order_ts)
TBLPROPERTIES (delta.enableDeletionVectors = true) AS
SELECT * FROM workspace.lab.bronze_orders;

SELECT COUNT(*) AS rows FROM workspace.lab.dvread_orders;

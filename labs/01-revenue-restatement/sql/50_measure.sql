SELECT 'uniform' AS spread, version,
       operationMetrics['numTargetFilesAdded']   AS files_added,
       operationMetrics['numTargetFilesRemoved'] AS files_removed,
       operationMetrics['numTargetRowsUpdated']  AS rows_updated,
       operationMetrics['numTargetRowsInserted'] AS rows_inserted,
       operationMetrics['executionTimeMs']       AS ms
FROM (DESCRIBE HISTORY workspace.lab.silver_orders_uniform)
WHERE operation = 'MERGE'
UNION ALL
SELECT 'recent', version,
       operationMetrics['numTargetFilesAdded'],
       operationMetrics['numTargetFilesRemoved'],
       operationMetrics['numTargetRowsUpdated'],
       operationMetrics['numTargetRowsInserted'],
       operationMetrics['executionTimeMs']
FROM (DESCRIBE HISTORY workspace.lab.silver_orders_recent)
WHERE operation = 'MERGE'
ORDER BY spread, version;

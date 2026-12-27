-- Audit: was any measured read served from the result cache, and how much came
-- from the local IO cache rather than cloud storage? Neither was captured in
-- 10_read_metrics.sql, and read_io_cache_percent turned out to qualify the
-- latency comparison. The empty-state filter drops unrelated history rows.
SELECT regexp_extract(statement_text, 'dvread-[0-9a-f]+-(s[0-9])-r[0-9]', 1) AS state,
       regexp_extract(statement_text, 'dvread-[0-9a-f]+-s[0-9]-r([0-9])', 1) AS rep,
       from_result_cache, cache_origin_statement_id, read_io_cache_percent,
       read_bytes, read_partitions, execution_duration_ms AS exec_ms
FROM system.query.history
WHERE statement_text LIKE '%dvread-f1d6df68%'
  AND statement_text LIKE '%SELECT COUNT%'
  AND regexp_extract(statement_text, 'dvread-[0-9a-f]+-(s[0-9])-r[0-9]', 1) <> ''
ORDER BY state, rep;

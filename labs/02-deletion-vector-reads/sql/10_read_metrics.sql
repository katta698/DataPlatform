-- What each measured read actually did. rep 0 is the discarded warm-up.
SELECT regexp_extract(statement_text, 'dvread-[0-9a-f]+-(s[0-9])-r[0-9]', 1) AS state,
       regexp_extract(statement_text, 'dvread-[0-9a-f]+-s[0-9]-r([0-9])', 1) AS rep,
       read_files, read_bytes, read_rows, execution_duration_ms AS exec_ms
FROM system.query.history
WHERE statement_text LIKE '%dvread-f1d6df68%'
  AND statement_text LIKE '%SELECT COUNT%'
ORDER BY state, rep;

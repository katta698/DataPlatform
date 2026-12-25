# Lab 02 — Test results

Databricks Free Edition, serverless SQL warehouse (2X-Small),
`workspace.lab.dvread_orders`, 2026-12-24. Run tag `f1d6df68`. All numbers
read from `system.query.history` and the Delta log, not from client timing.

| # | Test case | Expected | Actual | Status |
|---|-----------|----------|--------|--------|
| T1 | Table built with deletion vectors enabled | property true, 5,000,000 rows | 5,000,000 rows, property true | Pass |
| T2 | MERGE creates a deletion vector | ≥ 1 live | 1 live | Pass |
| T3 | Bytes read, deletion vectors live | > after purge | 20,062,665 | Pass |
| T4 | Bytes read, after purge | < live | 19,150,620 | Pass |
| T5 | Execution time, live vs purged | repeatable difference | 269 ms vs 258 ms, mean of 3 | Pass |
| T6 | Both states read the same rows | identical | 4,615,120 both | Pass |
| T7 | Both states read the same file count | identical | 2 both | Pass |
| N1 | No read is served from cache | every read reports bytes | 9 of 9 read 19–20 MB | Pass |
| N2 | The purge actually purged | 0 live before S3 | 0, verified before measuring | Pass |
| N3 | Warm-up is discarded, not counted | rep 0 excluded | rep 0 slower in all three states (614 / 359 / 531 ms) | Pass |

`T` is a positive test. `N` is a negative test — the control refusing what it
should refuse, or the instrument proving it is not lying. N1 and N2 both
failed on earlier attempts and are the reason the result is trustworthy.

## Evidence

### T3 / T4 / T5 / T6 / T7 — the comparison

Reps 1–3 per state, warm-up excluded:

```
state  rep  read_files  read_bytes  read_rows  exec_ms
s2     1    2           20062665    4615120    284
s2     2    2           20062665    4615120    257
s2     3    2           20062665    4615120    266
s3     1    2           19150620    4615120    262
s3     2    2           19150620    4615120    260
s3     3    2           19150620    4615120    253
```

Difference: 912,045 bytes (4.8%), 11 ms (4.1%).

### N1 — reads are real, not cached

The first attempt, before the nonce moved into the statement:

```
s1     1    1           19447391    4600147    887
s1     2    0           0           0          75
s1     3    0           0           0          73
```

Reps 2 and 3 read nothing. A second attempt using `AND 'nonce' <> 'x'`
produced the same pattern, because constant comparisons are folded at compile
time. Only `AND order_id > -N` changed the plan.

### N2 — OPTIMIZE removed nothing

From the Delta log on the first attempt:

```
version  operation  dv_added  dv_removed  files_removed
1        MERGE      1         None        None
2        OPTIMIZE   None      None        None
```

`OPTIMIZE` completed successfully and compacted nothing, so the "after
cleanup" measurement was taken against a table that still had its deletion
vector. `REORG TABLE ... APPLY (PURGE)` was needed, and the harness now
verifies zero remain before measuring.

## What these tests could not see

**Scale.** 5,000,000 rows is roughly 19 MB read across 2 files. A 4.8%
penalty here says the mechanism is real and cheap at this size. It does not
predict a table of thousands of files, where the dead rows accumulate across
far more of them.

**Accumulation.** One correction batch, one deletion vector. A table taking
corrections nightly for a month without compaction is a different state and
is not measured here.

**Concurrency.** One reader at a time, on an otherwise idle warehouse.

**Selective reads.** The measurement query is a full aggregate. A point lookup
or a heavily pruned query touches fewer files and would carry a different
proportion of deletion-vector work.

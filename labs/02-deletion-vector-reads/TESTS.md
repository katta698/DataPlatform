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
| T5 | Execution time, live vs purged | repeatable difference | 269.0 ms vs 258.3 ms, mean of 3; ranges overlap | Inconclusive |
| T6 | Both states scan the same rows | identical | 4,615,120 both | Pass |
| T7 | Both states read the same file count | identical | 2 both | Pass |
| T8 | Both states return the same COUNT and SUM | identical | not captured | Gap |
| N1 | No read is served from the result cache | `from_result_cache` false | false, 12 of 12 | Pass |
| N2 | The purge actually purged | 0 live before S3 | 0, verified before measuring | Pass |
| N3 | Warm-up is discarded, not counted | rep 0 excluded | rep 0 slower in all three states (614 / 359 / 531 ms) | Pass |
| N4 | Reads not served from the local IO cache | `read_io_cache_percent` low | 100 on every measured read | Fail |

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

Difference: 912,045 bytes, 10.67 ms.

Percentages, all against the purged state (s3) as denominator, from the
unrounded values:

| Quantity | Live (s2) | Purged (s3) | Difference | % of purged |
|---|---|---|---|---|
| read_bytes | 20,062,665 | 19,150,620 | 912,045 | 4.7625% |
| mean exec_ms | 269.0000 | 258.3333 | 10.6667 | 4.1290% |

Against the live state as denominator the byte figure is 4.5460%. The post
quotes 4.8% and 4.1%, both against the purged state. The latency row is
reported as a preliminary observation: n = 3 per state, and the ranges overlap
(257–284 against 253–262).

### N4 — the reads came off local disk, not cloud storage

Inspected after the post was written, from the same run tag:

```
state  rep  from_result_cache  read_io_cache_percent  read_bytes  exec_ms
s1     0    false              0                      19447572    614
s1     1    false              100                    19448342    244
s1     2    false              100                    19448342    248
s1     3    false              100                    19448342    232
s2     0    false              97                     20059130    359
s2     1    false              100                    20062665    284
s2     2    false              100                    20062665    257
s2     3    false              100                    20062665    266
s3     0    false              2                      19149862    531
s3     1    false              100                    19150620    262
s3     2    false              100                    19150620    260
s3     3    false              100                    19150620    253
```

`from_result_cache` is false throughout, so N1 holds and every read did real
work. But `read_io_cache_percent` is 100 for all nine measured reads: the
warm-up pulled the files to local SSD and the measured reps read them from
there. The byte counts are unaffected — bytes read is bytes read — but the
execution times compare two warm reads and say nothing about a cold one.

Only the three warm-up reads touched cloud storage in any measure (0%, 97%,
2% cached), and those are the reads the harness discards.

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

**Cold reads.** Every measured read was 100% IO-cached. What live deletion
vectors cost a reader that has to fetch from cloud storage is not measured
here, and that is the case where the extra bytes would matter most.

**Equal answers.** `read_rows` is identical across s2 and s3, which shows the
scan touched the same rows. It is not proof that the two states returned the
same `COUNT` and `SUM`: the harness recorded metrics only, never the result
values, and `workspace.lab.dvread_orders` was dropped at cleanup. The
correctness of `REORG` is a documented guarantee, not something this lab
verified.

**Monetary cost.** Serverless warehouses bill for compute time, not for bytes
scanned. Nothing here converts 4.8% more bytes into 4.8% more of anything
billed.

**Partitioning.** The table is liquid-clustered and unpartitioned. On a
partitioned table, `MERGE` may rewrite touched files rather than write
deletion vectors, so the state this lab measures might never arise.

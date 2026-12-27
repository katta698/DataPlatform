# Lab 01 — Test results

Databricks Free Edition, serverless SQL warehouse (2X-Small), `workspace.lab`,
2026-12-17. All output below is real output, trimmed only for width. Identity
columns are masked.

| # | Test case | Expected | Actual | Status |
|---|-----------|----------|--------|--------|
| T1 | Bronze load row count | 5,000,000 orders / 200,000 customers | 5,000,000 / 200,000 | Pass |
| T2 | Order history span | ~24 months | 2024-11-21 to 2026-11-22 | Pass |
| T3 | All change batches applied | 14 statements, 0 errors | 14 of 14 OK | Pass |
| T4 | Rows copied, deletion vectors ON | ≤ rows updated | 0 copied / 34,862 updated | Pass |
| T5 | Rows copied, deletion vectors OFF | most of the table | 4,965,138 copied / 34,862 updated | Pass |
| T6 | Bytes written, ON vs OFF | order of magnitude apart | 811,998 vs 57,022,383 | Pass |
| T7 | Deletion vectors default on a new table | enabled without being set | `delta.enableDeletionVectors = true` | Pass |
| T8 | Closed days moved, 24-month spread | most of history | 730 of 731 (99.9%) | Pass |
| T9 | Closed days moved, 30-day spread | small fraction | 31 of 731 (4.2%) | Pass |
| N1 | Change feed with duplicate keys | refused, target unchanged | `DELTA_MULTIPLE_SOURCE_ROW_MATCHING_TARGET_ROW_IN_MERGE`; silver still 5,000,000 rows | Pass |
| N2 | Pre-restatement figure still readable | equals the baseline table | `VERSION AS OF 1` → $9,220,251,215.61 | Pass |
| N3 | Screenshot tool with no redaction list | refuses to capture | `REFUSING TO CAPTURE: .redact is missing` | Pass |
| N4 | Idle check reaching no platform | fails, does not report "idle" | `FAIL reached no platform` | Pass |

`T` is a positive test. `N` is a negative test: the control refuses what it
should refuse. A lab with no `N` rows has not been tested, it has been
demonstrated.

## Evidence

### T4 / T5 / T6 — the write-amplification control

Same statement, same 34,862 rows, two tables differing only in
`delta.enableDeletionVectors`.

```
$ python scripts/collect_evidence.py --render evidence/merge-dv-*.json

merge-dv-off.json        merge-dv-on.json
  Rows updated  34862      Rows updated  34862
  Rows COPIED   4965138    Rows COPIED   0
  Files removed 1          Files removed 0
  Bytes added   57022383   Bytes added   811998
  Bytes removed 54944761   Bytes removed 0
```

### T7 — deletion vectors are on without being asked for

```
$ SHOW TBLPROPERTIES workspace.lab.silver_orders_uniform
delta.enableDeletionVectors      true
delta.feature.deletionVectors    supported
clusteringColumns                [["order_ts"]]
```

The table was created by `CREATE OR REPLACE TABLE ... CLUSTER BY (order_ts) AS
SELECT`. No property was set.

### N1 — duplicate source keys are refused

```
ERROR: [DELTA_MULTIPLE_SOURCE_ROW_MATCHING_TARGET_ROW_IN_MERGE]
Cannot perform Merge as multiple source rows matched and attempted to
modify the same target row

$ SELECT COUNT(*) FROM workspace.lab.silver_orders_uniform
5000000
```

The count afterwards is the useful half: the statement failed atomically, not
part-way. Duplicates measured in batch 1 — 138 rows in a 24-month-spread batch,
2,772 in a 30-day-spread batch, where the same orders are corrected repeatedly.

### N2 — the original number survives the restatement

```
reading                       orders    revenue
version 1 (before any MERGE)  4600147   9220251215.61
current                       4704934   9429684461.37
```

$9,220,251,215.61 equals the `gold_daily_revenue_baseline` total exactly, so
"what did we report at the time" has a checkable answer.

### N3 / N4 — the tooling refuses to pass silently

```
$ python scripts/shot.py <url> out.png
REFUSING TO CAPTURE: .redact is missing.
It is gitignored. Without it every figure ships your email.

$ python scripts/verify_idle.py
note  snowflake NOT CHECKED: snowflake-connector-python is not installed
note  databricks NOT CHECKED: not set: DATABRICKS_HOST, DATABRICKS_TOKEN
FAIL  reached no platform -- this is not a pass, it is a missing measurement
```

`verify_idle.py` originally printed `idle` here and exited 0, having inspected
nothing. That is the defect the test now guards.

## What these tests could not see

**Scale.** 5,000,000 rows is 52 MiB in 2 files. Copy-on-write is punishing at
this size precisely because the file count is tiny — one file is almost the
whole table. On a production table of thousands of files the ratio changes, and
the direction of the result would not, but the magnitude is not transferable.

**Cost.** Free Edition has no billing. `system.billing.usage` exists and is
queryable but returns 0 rows, so nothing here measures money. Any cost figure
for a paid workspace would be an estimate and is not claimed.

**Bytes are not time and not money.** The 70.2x figure is `numTargetBytesAdded`
only. The same two captures give `executionTimeMs` 3,204 (copy-on-write) against
2,953 (deletion vectors) — 7.8% — and `rewriteTimeMs` 2,329 against 1,372 —
41%. Nothing here licenses restating the byte ratio as a latency or a cost
ratio.

**Time travel is bounded.** N2 read `VERSION AS OF 1` within hours of the
merge. It says the version was readable then, not that it stays readable:
`delta.logRetentionDuration` (default 30 days) and
`delta.deletedFileRetentionDuration` (default 7 days) govern that, and
Databricks Runtime 18.0 and above blocks time travel older than the latter. The
lab did not test expiry or run `VACUUM`.

**Partitioning.** The silver tables are liquid-clustered on `order_ts`, not
partitioned. Databricks documents that on a partitioned table with deletion
vectors enabled, `MERGE` may rewrite the files it touches instead of writing a
deletion vector — in which case T3 would not reproduce.

**Read-side cost.** This lab measured what the merge wrote. It did not measure
what deletion vectors cost a reader before compaction, which is the other half
of the merge-on-read trade. Databricks ran `OPTIMIZE` unprompted partway
through, which removes the window in which that could be measured cleanly.

**Concurrency.** Every statement ran alone. Nothing here says how these merges
behave against a concurrent writer.

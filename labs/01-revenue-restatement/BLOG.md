# The MERGE That Rewrote 4.9 Million Rows to Change 34,862

> One table property decided whether a nightly correction job wrote 0.8 MB or 57 MB. Nothing in the SQL changed.

## Lab Overview

Finance asks a question every data team eventually dreads: *why did last Tuesday's revenue change?*

It changes because orders get corrected after the fact. A status moves from shipped to delivered. An amount is adjusted. An order turns up late. A nightly job applies those corrections, and a number someone already reported quietly moves.

This lab builds that pipeline on Databricks and measures two things nobody looks at until it hurts:

- **What a `MERGE` actually costs.** Not how long it took — how many rows the engine copied to change the ones you asked for.
- **How much of your closed history a correction feed destabilises**, which turns out to be invisible in the engine's own metrics.

Everything runs on Databricks Free Edition, which costs nothing and needs no cloud account. The implementation is versioned SQL driven through the Statement Execution API, not notebooks, so every step is re-runnable without a human clicking cells.

## Services and Concepts

| Service | Purpose here | What it is |
|---|---|---|
| Delta Lake | Stores every table in the lab, and records what each write did | An open table format: Parquet data files plus a transaction log that makes them behave like a database table |
| Unity Catalog | Holds the schema, the tables and the landing volume, and derives lineage | Databricks' governance layer — a three-level namespace over data, with permissions and automatic lineage |
| Serverless SQL Warehouse | Runs every statement in the lab | Managed compute that starts on demand and stops itself when idle |
| Unity Catalog Volume | The landing area the CSV files are uploaded into | Governed file storage inside the catalog, for data that isn't a table yet |
| Deletion vectors | The table property this lab is about | A bitmap recording which row positions in a file are dead, so a change doesn't require rewriting the file |
| Predictive optimization | Cleaned up after the merges without being asked | Databricks running `OPTIMIZE` on its own schedule to compact small files and materialise deletion vectors away |
| Statement Execution API | How the SQL is driven from a laptop | A REST endpoint that submits SQL to a warehouse and returns results |

The concept the whole lab turns on is how an engine applies an update to immutable storage.

Delta's data files are Parquet, and Parquet files cannot be edited in place. So when you update one row inside a file, the engine has two options. It can write a new copy of the entire file with your change applied, carrying every untouched row across — **copy-on-write**. Or it can leave the file alone, write a small bitmap marking the old row positions dead, and append the new row versions elsewhere — **merge-on-read**.

Copy-on-write makes reads simple and writes expensive. Merge-on-read makes writes cheap and defers the cost: every reader now has to apply the bitmap, until something compacts it away.

If you come from Postgres or Oracle, this is the distinction between a row update that dirties one page and one that rewrites an entire segment. The difference is that here the unit is a file, and a file can hold millions of rows.

## Architecture and Workflow

![Lab pipeline: a raw volume feeding bronze, silver and gold Delta tables inside Unity Catalog, with the nightly change feed merging into silver](docs/blog/diagrams/01-pipeline.svg)

*The implemented pipeline. The volume and all four tables are Unity Catalog objects; only the warehouse sits outside that boundary.*

1. **Upload.** 96 MB of gzipped CSV — 5,000,000 orders, 200,000 customers, and fourteen nightly change batches — into a Unity Catalog volume.
2. **Load as Delta.** `read_files` with a declared schema, not an inferred one, into bronze tables.
3. **Merge nightly.** Each batch is applied to silver with a `MERGE` on `order_id`.
4. **Aggregate.** Gold is daily revenue, 732 days of it.
5. **Report.** What finance reads, and what moves underneath them.

Two design decisions matter.

**Silver is built twice, identically.** One copy receives corrections spread across all 24 months; the other receives the same number of corrections confined to the last 30 days. Same statement, same row counts, different distribution. That isolates the variable.

**A third copy disables deletion vectors.** It receives one identical merge. That is the copy-on-write arm of the experiment, measured in the same engine on the same data — no cross-vendor comparison required, and nothing asserted that wasn't measured.

## Prerequisites

- **Databricks Free Edition.** No payment method, no cloud account, serverless compute. Do not take the trial that deploys into your own AWS account — that waives Databricks' charges only, and AWS still bills the EC2 instances and NAT gateway.
- **A personal access token**, from Settings → Developer → Access tokens. Free Edition does issue these; this lab confirmed it.
- **Python 3.11**, for the data generator and the runner.
- **A real Chrome with a debugging port**, if you want screenshots. Free Edition authenticates the UI through Google, and Google refuses to sign in inside an automation-launched browser. Attach to a browser you signed in to yourself.

## Implementation

The schema, the volume and the bronze load are unremarkable. The interesting statement is the merge:

```sql
MERGE INTO workspace.lab.silver_orders_uniform t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes
  FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
             ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 1
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;
```

The `ROW_NUMBER` filter is not decoration. Without it the statement fails outright — see Troubleshooting.

The control table differs by one clause:

```sql
CREATE OR REPLACE TABLE workspace.lab.silver_orders_nodv
CLUSTER BY (order_ts)
TBLPROPERTIES (delta.enableDeletionVectors = false) AS
SELECT * FROM workspace.lab.bronze_orders;
```

![Unity Catalog showing the lab schema with its tables and the raw volume](docs/blog/screenshots/01-catalog-lab-schema.png)

*The lab schema after loading: the schema every object lives in (**1**), the bronze tables (**2**), and the volume the CSV was uploaded to (**3**). Owner fields are masked — Databricks puts the signed-in identity in several places a screenshot will catch.*

Every number below was read out of Delta's own metadata rather than transcribed from a screen:

```sql
SELECT * FROM (DESCRIBE HISTORY workspace.lab.silver_orders_uniform)
WHERE operation = 'MERGE' ORDER BY version;
```

## Validation and Evidence

![Delta transaction history showing the CREATE, seven MERGE versions and the table property change](docs/blog/screenshots/03-delta-history.png)

*Seven MERGE versions, one per nightly batch (**1**). Every write is numbered, and `VERSION AS OF` reads any of them back (**2**) — which is what makes "what did we report on the day" answerable.*

### The result

![Copy-on-write rewrote the whole file; merge-on-read wrote a bitmap and 0.8 MB](docs/blog/diagrams/02-write-modes.svg)

*The same statement against two tables differing by one property. Both numbers come from `DESCRIBE HISTORY`, not from timing the query.*

| Test | Expected | Actual | Status |
|---|---|---|---|
| T1 — Data loaded | 5,000,000 orders over 24 months | 5,000,000, 2024-11-21 to 2026-11-22 | Pass |
| T2 — MERGE applies cleanly | 7 batches per table, no errors | 14 of 14 statements succeeded | Pass |
| T3 — Rows copied, deletion vectors ON | fewer than rows updated | 0 copied, 34,862 updated | Pass |
| T4 — Rows copied, deletion vectors OFF | most of the table | 4,965,138 copied, 34,862 updated | Pass |
| T5 — Bytes written, DV on vs off | an order of magnitude apart | 811,998 vs 57,022,383 bytes | Pass |
| T6 — Closed days destabilised, spread across 24 months | most of history | 730 of 731 days (99.9%) | Pass |
| T7 — Closed days destabilised, last 30 days only | a small fraction | 31 of 731 days (4.2%) | Pass |
| N1 — Duplicate keys in the change feed | refused, table untouched | `DELTA_MULTIPLE_SOURCE_ROW_MATCHING_TARGET_ROW_IN_MERGE`; silver still 5,000,000 rows | Pass |
| N2 — Original figure still readable | matches the baseline exactly | `VERSION AS OF 1` returned $9,220,251,215.61, equal to the baseline table | Pass |

T3 and T4 are the lab. Identical statement, identical 34,862 rows changed. With deletion vectors off, the engine copied **4,965,138 untouched rows** to a new file and deleted the old one — **70.2× the bytes written** (57,022,383 against 811,998), to do the same work.

That multiplier is bytes, and only bytes. It is worth being precise about what it is not, because the same capture answers that too. The copy-on-write merge reported `executionTimeMs` 3,204 against 2,953 — **7.8% slower, not 70× slower**. Its `rewriteTimeMs` was 2,329 against 1,372, a 41% difference. Writing 70 times fewer bytes bought single-digit percentages of wall-clock on a 52 MB table, because at this size the work is dominated by scanning, planning and commit overhead rather than by the write itself. And neither figure is money: Free Edition has no billing, so nothing here was measured in currency. What a byte costs on a paid workspace depends on a billing model this lab did not verify, so it asserts none. The bytes matter where they compound — storage churn, background compaction, and the read-side cost that lab 02 measures.

N1 matters as much. Delta refused the merge rather than silently picking a winner, and the target table was still at exactly 5,000,000 rows afterwards — no partial application.

N2 needs a caveat the test itself cannot show. `VERSION AS OF 1` answered here because the lab ran within hours of the merge. Time travel is not indefinite: it depends on two retention properties — `delta.logRetentionDuration` (default 30 days), which governs how long the log keeps the version, and `delta.deletedFileRetentionDuration` (default 7 days), which governs how long `VACUUM` leaves the underlying files alone. Once `VACUUM` has removed the files a version references, that version is no longer readable, and on Databricks Runtime 18.0 and above a time-travel query older than `deletedFileRetentionDuration` is blocked outright. “What did we report on the day” has an answer for as long as those windows allow and no longer — which is a retention policy decision, not a property of Delta.

### Reading your own merges

| Metric | What it tells you | Red flag |
|---|---|---|
| `numTargetRowsUpdated` | rows you actually changed | — |
| `numTargetRowsCopied` | untouched rows carried into new files | anything much above zero |
| `numTargetFilesRemoved` | files rewritten wholesale | high, with few rows changed |
| `numTargetBytesAdded` vs `numTargetRowsUpdated` | bytes per changed row | megabytes per row |
| `numTargetDeletionVectorsAdded` | merge-on-read is engaged | zero when you expected it on |

### What the write metrics cannot see

Both tables received 350,000 corrections. Both wrote the same bytes.

| Corrections spread over | Closed days moved | Net change | Largest single day |
|---|---|---|---|
| 24 months | 730 of 731 (99.9%) | +$3,229,390.65 | $169,233.68 |
| Last 30 days | 31 of 731 (4.2%) | −$2,715,400.82 | $580,787.09 |

One of those lets you close the books. The other means any historical number may move tonight. No merge metric distinguishes them.

![Unity Catalog lineage derived automatically from the SQL](docs/blog/screenshots/04-lineage.png)

*The nightly change feed (**1**) merges into the silver table (**2**), which feeds the daily revenue finance reads (**3**). Nobody declared any of it — Unity Catalog derived the graph from the statements themselves.*

## Security and Cost

**Measured cost: $0.** Free Edition has no billing, so there is nothing to report from a bill — and an estimate is not a measurement. For scale on a paid workspace, the honest statement is that this workload is a few minutes of a 2X-Small serverless warehouse; the DBU rate is published and changes, so read it from the pricing page rather than from this post.

The cost that *is* real here is the one deletion vectors defer. Databricks ran `OPTIMIZE` afterwards without being asked, removing 7 files and 6 deletion vectors and consolidating to one. Merge-on-read does not make the work disappear; it moves it to a background job you do not schedule.

On security: the token is a workspace credential and belongs in an environment variable, never a file in the repository. Screenshots are the other leak — Databricks prints the signed-in email in table Owner columns, schema panes and lineage nodes. Every figure here went through a redaction pass that refuses to run at all if its list of strings to mask is missing, because a redactor that silently does nothing is worse than none.

## Troubleshooting and Lessons

**Problem.** Every merge failed immediately with `DELTA_MULTIPLE_SOURCE_ROW_MATCHING_TARGET_ROW_IN_MERGE`.
**Root cause.** The change feed carried more than one event for the same `order_id` in a single batch — 138 in a spread-out batch, 2,772 in a concentrated one, where the same orders get corrected repeatedly.
**Resolution.** Deduplicate to the latest event per key with `ROW_NUMBER()` before merging.
**Lesson.** Delta will not guess which of two conflicting updates you meant. Any real CDC feed needs this, and the failure is loud rather than silent — which is the right design.

**Problem.** A `TEMP VIEW` created in one statement was not found in the next.
**Root cause.** The Statement Execution API gives each statement its own session.
**Lesson.** Scripts that run through the API cannot carry session state. Inline the subquery, or write a real table.

**Problem.** The first evidence pull reported empty metrics for every field.
**Root cause.** It asked for the most recent versions, and the most recent versions were `OPTIMIZE` and `LIQUID TAGGING` — Databricks' own maintenance, not the merges.
**Resolution.** Filter history by the operation being evidenced.
**Lesson.** On a managed platform the newest version is not necessarily yours. Say which operation you mean.

## Cleanup and Key Takeaways

Free Edition's compute stops itself, and there is no bill to protect. The check worth running is that nothing is still consuming — and it must fail when it cannot reach the platform, because a check that measured nothing is not a pass.

![The bronze orders table: Delta, managed, 52 MiB across 2 files](docs/blog/screenshots/02-bronze-orders-table.png)

*5,000,000 rows in two files. File count is why copy-on-write is so punishing **at this size** — on a table of thousands of files the direction holds but the magnitude does not transfer.*

Takeaways:

1. **`numTargetRowsCopied` is the number to watch.** Duration tells you a merge was slow. This tells you why.
2. **Deletion vectors are a one-line property with a 70× effect on bytes written.** Whether they are on by default for a new table depends on the region and the workspace configuration, and they are *not* on by default for materialized views or streaming tables in the Hive metastore — so verify with `SHOW TBLPROPERTIES` rather than assume. There are version floors too: reading needs Databricks Runtime 12.2 LTS or above, and a `MERGE` writes deletion vectors from 12.2 LTS with Photon or 14.3 LTS without it. This lab ran on 19.17.x with Photon, as its `engineInfo` records.
3. **Merge-on-read defers cost, it does not remove it.** Something compacts it later. On Databricks that something runs on its own. And compaction is not deletion: `OPTIMIZE` and `REORG` rewrite files, leaving the originals in place for time travel. Only `VACUUM`, past the retention window, reclaims the storage.
4. **Where corrections land decides whether you can close the books.** Identical volume, identical bytes written, 99.9% versus 4.2% of history destabilised.
5. **Enabling deletion vectors upgrades the table protocol.** Clients without deletion-vector support can no longer read the table afterwards. From Databricks Runtime 16.4 LTS the feature can be dropped again to restore compatibility; before that it is one-way. Worth knowing before turning it on for a table something outside Databricks reads.
6. **A zero exit code is not a result.** The first merge run reported success because the exit code I read belonged to the command after it; all fourteen statements had in fact failed. Read what the job did, not what the shell returned.

**Lab code, SQL and evidence:** every figure here is reproducible from the SQL in the repository, and the collected metrics are committed as JSON alongside the statements that produced them.

### References

- [Delta Lake: deletion vectors](https://docs.databricks.com/aws/en/delta/deletion-vectors)
- [Delta Lake table history and `operationMetrics`](https://docs.databricks.com/aws/en/delta/history) — and the retention properties time travel depends on
- [VACUUM](https://docs.databricks.com/aws/en/sql/language-manual/delta-vacuum)
- [Predictive optimization](https://docs.databricks.com/aws/en/optimizations/predictive-optimization)
- [Statement Execution API](https://docs.databricks.com/api/workspace/statementexecution)
- [Databricks Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition)
- [Predictive I/O for updates](https://www.databricks.com/blog/announcing-ga-predictive-io-updates-faster-dml-queries) — Databricks' own account of copy-on-write versus merge-on-read
- Icons: official Databricks SVGs via the [community architecture icon pack](https://oieduardorabelo.github.io/databricks-architecture-icons/); provenance in `_assets/dbx-icons/SOURCE.json`

Evidence, at the commit these numbers were read from:

- [`results/merge-dv-on.json`](https://github.com/katta698/DataPlatform/blob/a02ecc735be80c0b391ce49ef7264d23543c7720/labs/01-revenue-restatement/results/merge-dv-on.json) — the merge with deletion vectors enabled
- [`results/merge-dv-off.json`](https://github.com/katta698/DataPlatform/blob/a02ecc735be80c0b391ce49ef7264d23543c7720/labs/01-revenue-restatement/results/merge-dv-off.json) — the same merge with them disabled
- [`results/restatement.json`](https://github.com/katta698/DataPlatform/blob/a02ecc735be80c0b391ce49ef7264d23543c7720/labs/01-revenue-restatement/results/restatement.json) — closed days moved, by spread
- [`results/optimize-after.json`](https://github.com/katta698/DataPlatform/blob/a02ecc735be80c0b391ce49ef7264d23543c7720/labs/01-revenue-restatement/results/optimize-after.json) — the OPTIMIZE Databricks ran unprompted
- [`results/duplicate-keys.json`](https://github.com/katta698/DataPlatform/blob/a02ecc735be80c0b391ce49ef7264d23543c7720/labs/01-revenue-restatement/results/duplicate-keys.json) — duplicate order ids per nightly batch
- [`results/timetravel.json`](https://github.com/katta698/DataPlatform/blob/a02ecc735be80c0b391ce49ef7264d23543c7720/labs/01-revenue-restatement/results/timetravel.json) — the pre-restatement reading at version 1

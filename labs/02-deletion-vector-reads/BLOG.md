# Cheap Writes, Billed Later: What Deletion Vectors Cost a Reader

> Lab 01 made a correction job write 70 times fewer bytes. This one measures who pays for that, on one table, and finds the reader reads 4.8% more.

## Lab Overview

The previous lab ended with an unpaid debt. Turning on deletion vectors made a
nightly correction job write 0.8 MB instead of 57 MB, because Delta stopped
rewriting whole files to change a few rows. It marked the old rows dead in a
bitmap and appended the new ones.

The dead rows do not leave. They sit in the data file until something compacts
them, and until then every single query reads them and throws them away. That
is the other half of the trade, and lab 01 said in as many words that it had
not measured it.

**The question here is narrow: does a table carrying live deletion vectors
make a reader read more, and by how much?** Not an opinion about the
trade-off — a number, from the same engine, on the same data, with everything
else held still.

Three different things get called "read cost" and this lab can only speak to
one of them. **Read volume** — bytes the engine pulled — is measured here, and
it is the solid result. **Execution latency** is also recorded, but the
measured reads were served almost entirely from the warehouse's local IO
cache, so the times below compare two warm reads and are preliminary.
**Monetary cost** is not measured at all: Free Edition has no billing.

The answer turned out to be small. Getting an answer I could trust took three
attempts, and the two failures are more instructive than the result.

## Services and Concepts

| Service | Purpose here | What it is |
|---|---|---|
| Delta Lake | The table under test, and the log that says what each write did | An open table format: Parquet data files plus a transaction log that makes them behave like a database table |
| Deletion vectors | The property being measured | A bitmap stored beside a data file listing which row positions are dead, so a change does not require rewriting the file |
| `REORG ... APPLY (PURGE)` | Forces the cleanup this lab needs | Rewrites files without their dead rows and drops the bitmaps |
| Predictive optimization | Ran the cleanup unprompted, twice | Databricks deciding on its own schedule that a table needs compacting |
| `system.query.history` | Where every number here comes from | A system table recording bytes read, files read and execution time per statement |
| Serverless SQL Warehouse | Ran all of it | Managed compute that starts on demand and stops itself |
| `VACUUM` | Not run here, and that matters | The command that physically deletes files REORG left behind |

A deletion vector is not an annotation on a row and it does not hold new
values. It is a list of positions: *in this file, rows 12, 4,981 and 220,840
are no longer part of the table*. An update is therefore a delete plus an
insert — the bitmap marks the old version dead, and a small new file carries
the new version.

That makes the write cheap and gives the reader two jobs instead of one: read
the original file, skip the dead positions, then read the new file as well.
The cost of those extra jobs is what this lab measures.

Two conditions had to hold for there to be anything to measure, and they are
worth stating because they do not hold everywhere. The table is **not
partitioned** — it is liquid-clustered on `order_ts`. Databricks documents that
on a *partitioned* table with deletion vectors enabled, `MERGE` may rewrite the
files it touches rather than write a deletion vector, which would collapse this
experiment into the copy-on-write case. And the warehouse runs a current
runtime with Photon: `MERGE` writes deletion vectors from Databricks Runtime
12.2 LTS with Photon, or 14.3 LTS without it.

## Architecture and Workflow

1. **Build a clean table** — 5,000,000 orders from the bronze table, deletion
   vectors enabled. Lab 01's tables cannot be reused; Databricks had already
   compacted theirs.
2. **Read it three times** and record what each read did.
3. **Apply one nightly correction batch** with `MERGE`. This creates the
   deletion vector.
4. **Read it three more times, immediately.** This is the state that stops
   existing if you wait.
5. **Force the cleanup** with `REORG ... APPLY (PURGE)`, confirm no deletion
   vectors remain, and read three more times. This *materialises* the deletions
   into rewritten files; it does not delete anything from storage. The old
   files are still there, and `VACUUM` — not run in this lab — is what removes
   them once their retention window passes.

Each state runs a warm-up read that is discarded. Without it the first read of
a state pays compile and cold-cache costs that have nothing to do with
deletion vectors — enough, in the first attempt, to make the baseline look
slower than the state it was the baseline for.

## Prerequisites

- **Databricks Free Edition**, a serverless SQL warehouse, and the
  `workspace.lab` schema built in lab 01.
- **`bronze_orders` and `bronze_changes`** from lab 01, still loaded.
- **Python 3.11** and a personal access token in the environment.
- **A real Chrome with a debugging port** for the screenshot, because Free
  Edition signs in through Google and Google refuses an automated browser.

## Implementation

The whole experiment is one harness that runs the three states back to back,
because waiting between them loses the middle one.

```python
measure(wid, "s1")                      # baseline
dbx.execute(MERGE, wid)                 # creates the deletion vector
measure(wid, "s2")                      # live, measured immediately
dbx.execute("REORG TABLE %s APPLY (PURGE)" % TABLE, wid)
measure(wid, "s3")                      # after cleanup
```

The read itself is deliberately dull — a full aggregate that has to touch
every surviving row:

```sql
SELECT COUNT(*) AS orders, ROUND(SUM(amount), 2) AS revenue
FROM workspace.lab.dvread_orders
WHERE status <> 'CANCELLED' AND order_id > -17
```

That trailing predicate is the interesting part. It is always true and it
exists only to defeat the result cache. Two earlier versions did not work, and
why they failed is in Troubleshooting.

Metrics come from the platform, not from timing the client:

```sql
SELECT read_files, read_bytes, read_rows, execution_duration_ms,
       from_result_cache, cache_origin_statement_id, read_io_cache_percent
FROM system.query.history
WHERE statement_text LIKE '%dvread-f1d6df68%'
```

The last three columns were added during the audit of this post, and they
changed what the timings mean. See *Validation and Evidence*.

## Validation and Evidence

![Bytes and execution time for the same read with deletion vectors live and after purge](docs/blog/diagrams/01-read-cost.svg)

*The two states compared. Bytes read is the measured result; the times beside it are three warm, IO-cached executions per state and are preliminary. The pre-correction read is a footnote rather than a column, because the MERGE added rows and it is no longer the same question.*

| Test | Expected | Actual | Status |
|---|---|---|---|
| T1 — Table built with deletion vectors on | property set, 5,000,000 rows | 5,000,000 rows, `delta.enableDeletionVectors = true` | Pass |
| T2 — MERGE creates a deletion vector | at least one live | 1 live after the merge | Pass |
| T3 — Bytes read, deletion vectors live | more than after cleanup | 20,062,665 | Pass |
| T4 — Bytes read, after purge | lower | 19,150,620 | Pass |
| T5 — Execution time, live vs purged | measurable difference | 269.0 ms vs 258.3 ms, mean of 3; ranges overlap | Inconclusive |
| T6 — Each state scans the same rows | identical scan row counts | 4,615,120 both | Pass |
| T7 — Each state returns the same COUNT and SUM | identical | **not captured** — the harness recorded metrics only | Gap |
| N1 — No read served from the result cache | `from_result_cache` false | false for all 12 reads | Pass |
| N2 — The purge actually purged | zero deletion vectors before S3 | 0 live, confirmed before measuring | Pass |
| N3 — The warm-up is discarded, not counted | rep 0 excluded | rep 0 slowest in all three states | Pass |
| N4 — Reads were not served from the local disk cache | `read_io_cache_percent` low | **100 on every measured read** | Fail |

### The result

**The result, as read volume: 912,045 extra bytes — 4.8% more than the
purged table read.** Both states scanned the same 4,615,120 rows from the same
2 files. The only difference is whether the dead row versions were still in
them. Stated the other way round, the purged table read 4.5% less than the
live one; the two percentages differ because the denominator does, and every
percentage in this post is expressed against the purged state.

**The latency result is weaker and should be read as a preliminary
observation.** Three measured executions per state gave a mean of 269.0 ms
live against 258.3 ms purged — a difference of 10.7 ms, or 4.1%. But the
ranges overlap (257–284 ms against 253–262 ms), three executions establish no
distribution, and the audit of this post found the decisive qualifier:
`read_io_cache_percent` was **100 on every measured read in all three
states**. The warehouse served them from its local disk cache, not from cloud
storage. So the timings compare two warm reads of a 20 MB table. They do not
show what the same comparison would cost on a cold read, which is the case
that matters for a table too large to cache.

What the cache columns do confirm is that the reads were real. `from_result_cache`
is false for all twelve, and each reports its own bytes — the instrument
failure described in Troubleshooting is genuinely fixed. The result cache and
the IO cache are different mechanisms: the first returns a stored answer
without reading anything, the second reads the real files from local SSD
instead of object storage.

![Delta history showing the MERGE, an OPTIMIZE that removed nothing, and the REORG that did](docs/blog/screenshots/02-delta-history.png)

*One table's history across the whole experiment: the MERGE that created the deletion vector (**1**), the OPTIMIZE that ran and removed nothing (**2**), and the REORG that actually materialised it away (**3**). Versions 7 and 8 are Databricks running its own cleanup, hours later, marked `Auto`.*

### Reading your own

| Metric | What it tells you | Red flag |
|---|---|---|
| `read_bytes` | what the query physically pulled | rising with no data change |
| `read_rows` vs rows returned | how much was read then discarded | a wide gap after many updates |
| `numDeletionVectorsRemoved` on OPTIMIZE | whether cleanup did anything | absent or zero when you expected work |
| `execution_duration_ms` | the part you control | compare like with like, after a warm-up |
| `from_result_cache` | whether anything was read at all | true, in a benchmark |
| `read_io_cache_percent` | whether it came from local SSD or cloud storage | 100, when you meant to measure a cold read |

## Security and Cost

**Measured cost: $0.** Free Edition has no billing and `system.billing.usage`
returns zero rows, confirmed in lab 01. Nothing here is an estimate of a paid
workspace.

What the result implies about cost elsewhere is modest and worth stating
carefully, and it is easy to overstate. What was measured is **read volume on
one table, in one state, with one live deletion vector**: 4.8% more bytes.
That figure is a property of this table's file layout and this one correction
batch. It is not a constant, it does not generalise to other tables, and a
table taking corrections nightly without compaction would accumulate a
different and larger penalty that this lab did not measure.

Bytes are also not dollars, and this lab cannot give you the exchange rate.
Free Edition has no billing, and the documentation does not state a single
billing basis to quote: `system.billing.usage` records a `usage_type` that may
be `COMPUTE_TIME`, `STORAGE_SPACE`, `NETWORK_BYTE` or others depending on the
workload. So a 4.8% rise in bytes read implies nothing about a bill, in either
direction, and this post claims nothing about one. And the latency figure that would be the nearer proxy is the
one weakened by the IO cache. The honest summary: the mechanism is real and
cheap at this size; the magnitude is one observation, not a rate card.

On security: the token lives in an environment variable. Every figure goes
through a redaction pass that refuses to run without its list. That list
needed three additions during this lab, which is the weakness in it — see
Troubleshooting.

## Troubleshooting and Lessons

**Problem.** Reads two and three of every state reported 0 bytes read.
**Root cause.** The result cache. The nonce meant to defeat it was in a SQL
comment, and comments are normalised away before the cache keys on the text.
**Resolution.** Move the nonce into the statement.
**Lesson.** A cache that answers correctly and instantly looks exactly like a
query that got faster.

**Problem.** Moving the nonce to `AND 'abc123' <> 'x'` did not help either.
**Root cause.** A comparison between two constants is folded away at compile
time, so the plan was identical again.
**Resolution.** `AND order_id > -17` — always true, references a column, and
survives into the plan.
**Lesson.** To defeat a cache you have to change the plan, not the text.

**Problem.** The "after cleanup" state was identical to the "before" state.
**Root cause.** `OPTIMIZE` ran and did nothing. Its `operationMetrics` came
back empty: no files removed, no deletion vectors removed. At 52 MB in two
files it had nothing worth compacting, and it is not obliged to tell you so.
**Resolution.** `REORG TABLE ... APPLY (PURGE)`, then verify zero deletion
vectors remain before measuring.
**Lesson.** This is the one worth carrying. If you are waiting for `OPTIMIZE`
to clear deletion vectors from a reporting table, it may simply decline, and
it reports success either way.

**Problem.** The redaction pass let an identifier through three times running.
**Root cause.** The Predictive Optimization service principal appears in
history rows. Its user id, its GUID username, and then the tail of that GUID
each got past a list of literal strings.
**Lesson.** A redactor built from literals only removes what someone already
knew to list.

## Cleanup and Key Takeaways

The table built for this lab is dropped; the lab 01 schema stays. There is no
bill to protect, so the check that matters is that nothing is still running.

Takeaways:

1. **On this table, the trade was strongly favourable.** 70 times fewer bytes
   written, 4.8% more bytes read, and only until compaction. Both halves were
   measured on an unpartitioned, liquid-clustered table of 5,000,000 rows in
   two files; neither number is a property of deletion vectors in general.
2. **`OPTIMIZE` is not a promise.** It can run, report success, and remove
   nothing. If deletion vectors must go, `REORG ... APPLY (PURGE)` is the
   command that says so.
3. **Databricks will do the cleanup itself**, marked `Auto` in the history —
   on its schedule, not yours.
4. **Measure reads with a warm-up and repeats.** A single cold read made the
   baseline look slower than the state it was baselining.
5. **A benchmark that gets faster may just be cached, and there are two
   caches.** Three of the nine reads in the first attempt never touched storage
   at all, which `from_result_cache` catches. Every measured read in the final
   run came off local SSD rather than cloud storage, which only
   `read_io_cache_percent` catches — and that one was not checked until after
   the post was written.
6. **`REORG` materialises; `VACUUM` deletes.** After `APPLY (PURGE)` the dead
   rows are gone from the current version's files and still present in the old
   ones. Storage does not drop until `VACUUM` runs, and that is also what ends
   time travel to the versions before it.

### References

- [Delta Lake: deletion vectors](https://docs.databricks.com/aws/en/delta/deletion-vectors)
- [REORG TABLE](https://docs.databricks.com/aws/en/sql/language-manual/delta-reorg-table)
- [Predictive optimization](https://docs.databricks.com/aws/en/optimizations/predictive-optimization)
- [Query history system table](https://docs.databricks.com/aws/en/admin/system-tables/query-history)
- [Delta Lake table history](https://docs.databricks.com/aws/en/delta/history) — and the retention properties time travel depends on
- [VACUUM](https://docs.databricks.com/aws/en/sql/language-manual/delta-vacuum)
- [Billing system table](https://docs.databricks.com/aws/en/admin/system-tables/billing) — what `usage_type` actually records
- [MERGE INTO](https://docs.databricks.com/aws/en/sql/language-manual/delta-merge-into) — including when a partitioned table rewrites files instead

Evidence, at the commits these numbers were read from:

- [`results/read-metrics.json`](https://github.com/katta698/DataPlatform/blob/480282bfe2623574b6e489cd16bd997f64c02ddb/labs/02-deletion-vector-reads/results/read-metrics.json) — the twelve measured reads
- [`results/cache-audit.json`](https://github.com/katta698/DataPlatform/blob/b74d15a8b3295978c317e2d635b9567bcd2a7da8/labs/02-deletion-vector-reads/results/cache-audit.json) — the cache columns the audit added
- [`results/merge-dv-on.json`](https://github.com/katta698/DataPlatform/blob/b74d15a8b3295978c317e2d635b9567bcd2a7da8/labs/01-revenue-restatement/results/merge-dv-on.json) — lab 01's write metrics
- [`results/merge-dv-off.json`](https://github.com/katta698/DataPlatform/blob/b74d15a8b3295978c317e2d635b9567bcd2a7da8/labs/01-revenue-restatement/results/merge-dv-off.json) — the same merge with deletion vectors off

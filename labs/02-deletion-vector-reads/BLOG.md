# Cheap Writes, Billed Later: What Deletion Vectors Cost a Reader

> Lab 01 made a correction job 70 times cheaper to write. This one measures who pays for that, and finds the bill is 4.8%.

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
cost more to query, and by how much?** Not an opinion about the trade-off — a
number, from the same engine, on the same data, with everything else held
still.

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

A deletion vector is not an annotation on a row and it does not hold new
values. It is a list of positions: *in this file, rows 12, 4,981 and 220,840
are no longer part of the table*. An update is therefore a delete plus an
insert — the bitmap marks the old version dead, and a small new file carries
the new version.

That makes the write cheap and gives the reader two jobs instead of one: read
the original file, skip the dead positions, then read the new file as well.
The cost of those extra jobs is what this lab measures.

## Architecture and Workflow

![Bytes and execution time for the same read with deletion vectors live and after purge](docs/blog/diagrams/01-read-cost.svg)

*The two states compared. The pre-correction read is a footnote rather than a column, because the MERGE added rows and it is no longer the same question.*

1. **Build a clean table** — 5,000,000 orders from the bronze table, deletion
   vectors enabled. Lab 01's tables cannot be reused; Databricks had already
   compacted theirs.
2. **Read it three times** and record what each read did.
3. **Apply one nightly correction batch** with `MERGE`. This creates the
   deletion vector.
4. **Read it three more times, immediately.** This is the state that stops
   existing if you wait.
5. **Force the cleanup** with `REORG ... APPLY (PURGE)`, confirm no deletion
   vectors remain, and read three more times.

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
SELECT read_files, read_bytes, read_rows, execution_duration_ms
FROM system.query.history
WHERE statement_text LIKE '%dvread-f1d6df68%'
```

## Validation and Evidence

![Delta history showing the MERGE, an OPTIMIZE that removed nothing, and the REORG that did](docs/blog/screenshots/02-delta-history.png)

*One table's history across the whole experiment: the MERGE that created the deletion vector (**1**), the OPTIMIZE that ran and removed nothing (**2**), and the REORG that actually materialised it away (**3**). Versions 7 and 8 are Databricks running its own cleanup, hours later, marked `Auto`.*

| Test | Expected | Actual | Status |
|---|---|---|---|
| T1 — Table built with deletion vectors on | property set, 5,000,000 rows | 5,000,000 rows, `delta.enableDeletionVectors = true` | Pass |
| T2 — MERGE creates a deletion vector | at least one live | 1 live after the merge | Pass |
| T3 — Bytes read, deletion vectors live | more than after cleanup | 20,062,665 | Pass |
| T4 — Bytes read, after purge | lower | 19,150,620 | Pass |
| T5 — Execution time, live vs purged | measurable, repeatable | 269 ms vs 258 ms, mean of 3 | Pass |
| T6 — Each state reads the same rows | identical row counts | 4,615,120 both | Pass |
| N1 — Reads are not served from cache | every read reports bytes | all nine measured reads read 19-20 MB | Pass |
| N2 — The purge actually purged | zero deletion vectors before S3 | 0 live, confirmed before measuring | Pass |

**The result: 912,045 extra bytes, 4.8% more read, 4.1% more time.** Both
states read the same 4,615,120 rows from the same 2 files. The only difference
is whether the dead row versions were still in them.

N1 and N2 are the two tests that failed first, and they are why the result is
believable now.

### Reading your own

| Metric | What it tells you | Red flag |
|---|---|---|
| `read_bytes` | what the query physically pulled | rising with no data change |
| `read_rows` vs rows returned | how much was read then discarded | a wide gap after many updates |
| `numDeletionVectorsRemoved` on OPTIMIZE | whether cleanup did anything | absent or zero when you expected work |
| `execution_duration_ms` | the part you control | compare like with like, after a warm-up |

## Security and Cost

**Measured cost: $0.** Free Edition has no billing and `system.billing.usage`
returns zero rows, confirmed in lab 01. Nothing here is an estimate of a paid
workspace.

What the result implies about cost elsewhere is modest and worth stating
carefully. A 4.8% read penalty on a 52 MB table is not a budget line. On a
table of thousands of files, read by a dashboard every minute, the same
percentage applied to a much larger base is a different conversation — and
this lab does not measure that.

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

1. **The trade is strongly favourable.** 70 times cheaper to write, roughly
   5% dearer to read, and only until compaction.
2. **`OPTIMIZE` is not a promise.** It can run, report success, and remove
   nothing. If deletion vectors must go, `REORG ... APPLY (PURGE)` is the
   command that says so.
3. **Databricks will do the cleanup itself**, marked `Auto` in the history —
   on its schedule, not yours.
4. **Measure reads with a warm-up and repeats.** A single cold read made the
   baseline look slower than the state it was baselining.
5. **A benchmark that gets faster may just be cached.** Three of the nine
   reads in the first attempt never touched storage at all.

### References

- [Delta Lake: deletion vectors](https://docs.databricks.com/aws/en/delta/deletion-vectors)
- [REORG TABLE](https://docs.databricks.com/aws/en/sql/language-manual/delta-reorg-table)
- [Predictive optimization](https://docs.databricks.com/aws/en/optimizations/predictive-optimization)
- [Query history system table](https://docs.databricks.com/aws/en/admin/system-tables/query-history)
- [Delta Lake table history](https://docs.databricks.com/aws/en/delta/history)

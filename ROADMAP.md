# Data Platform Labs — 52-week plan

Weeks 1 and 2 are published. This plans weeks 3–54: **2027-01-04 to
2027-12-27**.

## What this series is trying to achieve

Not tool familiarity. There is no shortage of people who can list Databricks
features, and that list is worthless in three years because the packaging
changes faster than the engineering does.

The goal is a **public, audited body of evidence about how data platforms
behave under change** — written from a DBA's frame of reference, where the
questions are older than the products. What does an update cost. Who pays for
deferred work. What does the optimiser skip, and when does it stop skipping.
What breaks under two writers. How much history can you actually recover.

Three things make it defensible, and they are the only things worth
protecting:

1. **Every number is measured on the platform**, from system tables and
   transaction logs, never from timing a client or quoting a vendor.
2. **Negative tests carry equal weight.** Lab 02's value came from N1 and N2
   failing first, and the audit that followed found the result cache was not
   the only cache.
3. **Claims are scoped to what was measured.** "4.8% on this table, one
   batch, warm cache" ages well. "Deletion vectors cost 5%" does not.

The measurable outcome by week 54: a reader can take any lab, re-run it, and
get the same answer — or find out why not.

## What changed under us while we were writing labs 01 and 02

Verified 2026-12-26 from current documentation, not from training data. These
three reshaped the plan:

- **Iceberg v3 went GA on Databricks on 2026-05-21** — Unity Catalog managed
  Iceberg tables, foreign Iceberg tables, and the v3 features: row lineage,
  deletion vectors and `VARIANT`. Requires a UC-enabled workspace, DBR 16.4
  LTS or above, and serverless compute. Deletion vectors are stable and
  default for v3 row-level deletes as of Iceberg 1.11.0, and row lineage is
  **mandatory** in v3 — there is no flag to turn it off.
  ([Databricks](https://www.databricks.com/blog/unity-catalog-and-next-era-apache-icebergtm),
  [Iceberg spec](https://iceberg.apache.org/spec/))
  → Labs 01 and 02 have a direct sequel: the same experiment, other format.
- **Lakebase Postgres is included in Free Edition**, one project, scale-to-zero.
  Open-source Postgres, not a fork or a new dialect.
  ([Databricks](https://docs.databricks.com/aws/en/getting-started/free-edition))
  → The Postgres control arm runs *inside* the platform. No separate account.
- **Search Optimization went GA on 2026-12-17**, DBR 19 and above, enabled by
  one `ALTER TABLE`, maintained by Predictive Optimization. The claim is "up
  to 95%" latency reduction on selective substring and word search, on a 1 TB+
  table.
  ([docs](https://docs.databricks.com/aws/en/optimizations/search-optimization))
  → A fresh, specific, size-qualified performance claim. Exactly the kind this
  series exists to test.

Also noted: Postgres 18 (2025-09-25) added a native asynchronous I/O
subsystem with the `io_method` parameter, B-tree skip scans, temporal primary
keys and `uuidv7` — all directly comparable to lakehouse equivalents.

## Free Edition limits that shape what is possible

From the current limitations page, verified 2026-12-26:

| Limit | Consequence for a lab |
|---|---|
| One SQL warehouse, 2X-Small only | No scale-up experiments. Every result is single-size. |
| **Max 5 concurrent job tasks per account** | Concurrency labs cap at 5 writers. Enough for conflict detection, not for contention curves. |
| One active pipeline per pipeline type | Pipeline labs run one at a time. |
| One Lakebase project, scale-to-zero | Cold-start latency is a variable, not noise — measure it. |
| One workspace, one metastore, no account API | No cross-workspace or account-level governance labs. |
| No R or Scala | Python and SQL only. |
| No online tables, no Lakeflow Connect CDC database connectors, no clean rooms | Four otherwise-obvious labs are off the table. |
| **Exceeding quotas suspends compute for the rest of the day** | A runaway `generate.py --scale` can cost a week's slot. Size first, then run. |
| Non-commercial use only; inactive accounts subject to deletion | Keep the account warm; do not use results commercially. |

**No billing risk on Free Edition** — there is no payment method and
`system.billing.usage` returns zero rows. The billing risk in this series is
Snowflake: the trial grants credits, and the account bills normally once they
are spent. Any Snowflake lab gets a hard credit check before and after.

## The four arcs

Each arc is thirteen weeks: twelve labs, one consolidation week. The
consolidation weeks are not padding — see *Cadence*.

### Arc 1 · The change problem (weeks 3–15)

Finishes what labs 01 and 02 started. Both labs explicitly disclaim
concurrency, accumulation and scale; this arc closes those in order.

| Wk | Lab | The measurement |
|---|---|---|
| 3 | Concurrent writers | Two `MERGE`s into one table. Does the second wait, retry, or raise `DELTA_CONCURRENT_APPEND_EXCEPTION`? `WriteSerializable` vs `Serializable`. |
| 4 | Pruning at scale | 50M rows. Files scanned vs files total, and the predicate that prunes nothing. |
| 5 | Statistics | The 32-column default. Move the filter column past position 32 and watch skipping stop. |
| 6 | Physical layout | Liquid clustering vs partitioning vs neither, one query set, three tables. |
| 7 | Compaction economics | `OPTIMIZE` cost against the read benefit it buys. Where is the payback point? |
| 8 | Retention and recovery | Storage reclaimed by `VACUUM` against time travel destroyed. Framed as RPO. |
| 9 | Small files | Ingest 1,000 small files, measure the read penalty, then measure the fix. |
| 10 | Deletion vector accumulation | 30 correction batches, no compaction. Lab 02's largest named gap. |
| 11 | Layout migration | `OPTIMIZE FULL` after redefining clustering keys — what actually gets rewritten. |
| 12 | **Consolidation** | Re-verify expiring facts, audit arc 1, republish corrections. |
| 13 | Predicate types | String vs date vs int as the filter column. Same selectivity, different skipping. |
| 14 | Schema evolution | Add, drop, rename. What the reader sees, and what column mapping costs. |
| 15 | Arc 1 synthesis | A decision table for physical layout, derived only from weeks 3–14. |

### Arc 2 · Table formats and what "open" means (weeks 16–28)

The sequel to labs 01 and 02, now that Iceberg v3 is GA.

| Wk | Lab | The measurement |
|---|---|---|
| 16 | Managed Iceberg on UC | Create one, same data as lab 01. What differs from Delta at rest? |
| 17 | **Iceberg deletion vectors** | Re-run labs 01 and 02 against Iceberg v3. Same experiment, other format, honest comparison. |
| 18 | Row lineage | CDC with no change feed. Row IDs and sequence numbers as a native property. |
| 19 | Change feed vs row lineage | Delta CDF against Iceberg lineage, same question, cost of each. |
| 20 | `VARIANT` | Semi-structured three ways: `VARIANT`, JSON string, typed struct. Read cost and query ergonomics. |
| 21 | The compatibility cliff | Protocol upgrades. Lab 01 now documents that enabling deletion vectors locks out non-supporting clients — prove it. |
| 22 | Reading from outside | DuckDB against both formats. Does "open" survive contact with another engine? |
| 23 | Catalog federation | Foreign Iceberg tables. What is read-through and what is copied? |
| 24 | **Consolidation** | Mid-year fact audit. Every 90-day TTL from Q1 has now expired. |
| 25 | Interop metadata | Writing one format, reading as the other. Where the abstraction leaks. |
| 26 | Delta Sharing | The mechanics of sharing without copying, and what the recipient can actually do. |
| 27 | Format migration | Delta to Iceberg on real data. Downtime, cost, and what breaks. |
| 28 | Arc 2 synthesis | Does "open table format" mean what it is sold as? Answered from weeks 16–27 only. |

### Arc 3 · OLTP meets OLAP (weeks 29–41)

Where the DBA background pays. Lakebase gives a real Postgres in the same
workspace, so the comparison is same-data, same-day, no second account.

| Wk | Lab | The measurement |
|---|---|---|
| 29 | What Lakebase is | A Postgres inside the lakehouse. Establish the harness and the cold-start cost. |
| 30 | **MVCC vs deletion vectors** | The identical update in Postgres and Delta. Dead tuples against dead row positions. The series' centrepiece. |
| 31 | autovacuum vs Predictive Optimization | Two answers to the same garbage problem, thirty years apart. |
| 32 | Index vs file skipping | Point lookup, range scan, full aggregate. Three queries, two engines. |
| 33 | Postgres 18 async I/O | `io_method` worker against sync on the same scan. |
| 34 | Skip scan vs clustering | PG18 multicolumn B-tree skip scan against liquid clustering on the same predicate. |
| 35 | Isolation in practice | Read committed against `WriteSerializable`. What each actually permits. |
| 36 | **Consolidation** | Audit arc 3's harness; both engines' versions will have moved. |
| 37 | Sync and consistency | Lakebase to lakehouse. Latency, and what "eventually" means in numbers. |
| 38 | Serving a feature | The same lookup from OLTP and from OLAP. Latency, cost, and staleness. |
| 39 | Temporal keys vs SCD2 | PG18 temporal primary keys against a hand-built slowly-changing dimension. |
| 40 | Scale-to-zero | Cold start measured properly, as a tail not a mean. |
| 41 | Arc 3 synthesis | When a DBA should reach for which, with the numbers behind it. |

### Arc 4 · Operations, governance, cost (weeks 42–54)

| Wk | Lab | The measurement |
|---|---|---|
| 42 | **The 95% claim** | Search Optimization. Measure what it does at the size Free Edition permits, and say plainly what that cannot tell us about 1 TB. |
| 43 | Query history as telemetry | Build a workload profile from `system.query.history` alone. |
| 44 | Monitors vs constraints | Data quality monitoring against `CHECK` constraints. Detection after, prevention before. |
| 45 | Does UC enforce a key? | Declare a primary key, insert a duplicate. Informational or enforced? |
| 46 | Lineage | What Unity Catalog actually captures, and where it loses the thread. |
| 47 | Cost attribution | The zeros on Free Edition, and what the same query would be attributed on a paid workspace. Estimate labelled as estimate. |
| 48 | **Consolidation** | Final fact audit before the capstone. |
| 49 | Masking and row filters | Governance that runs in the query path. What does it cost per row? |
| 50 | Declarative vs imperative | A Lakeflow pipeline against the hand-driven SQL this series has used throughout. |
| 51 | Real-time mode | The streaming latency claim, measured. |
| 52 | DR drill | Restore to a point in time. Measure RTO honestly, including the part spent deciding. |
| 53 | A year of vendor facts | Every TTL expired at least once. What changed under us, and what that says about building on documentation. |
| 54 | **Capstone** | The series' own retrospective: what transferred across engines, and what was packaging. |

## Cadence — the honest part

Labs 01 and 02 took eight days of concentrated work *each*, at the standard
this series now holds: nine sections, negative tests, declared figure plans,
sourced claims with TTLs, and a post-publication audit when something turns
out to be qualified. One lab a week at that standard is achievable but has no
slack in it.

Two structural reasons the consolidation weeks are load-bearing:

- **`vendor-facts.json` TTLs are 90 and 180 days.** Over 52 weeks every fact
  expires at least once, and `check_freshness.py` blocks publication on a
  stale cited fact. Weeks 12, 24, 36 and 48 exist to re-verify, not to rest.
- **Published posts need correcting.** Lab 02 needed a factual audit six days
  after going live, and found something that changed its interpretation. That
  will happen again. Budget for it rather than being surprised.

If a week slips, the rule is: **slip the lab, never the evidence standard.**
A late lab is a scheduling problem. A lab with an unsourced number is a
credibility problem, and this series has exactly one asset.

## Open questions for week 3

1. **Does Snowflake appear at all?** Currently dropped. Arc 2 has a natural
   slot — Iceberg v3 went GA there on 2026-05-07, before Databricks — but it
   bills, and it is the only billing risk in the plan.
2. **Does the 50M-row regenerate happen in week 4, or earlier?** Pruning at
   scale needs it, and so do weeks 9 and 10. Running it once in week 3 and
   keeping it would save two slots, at the cost of Free Edition storage quota.
3. **Is arc 3 too long at thirteen weeks?** It is the most differentiated
   material in the plan and the hardest to find elsewhere. It could take
   weeks from arc 4, which has the most padding.

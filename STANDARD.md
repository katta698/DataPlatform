# Lab documentation standard — Snowflake / Databricks series

**Derived from** `C:\Projects\Engineering\katta698-aws\docs\MASTER_STANDARD.md`
(issued 2026-10-25), copied here 2026-11-22 because this series is standalone.

That file warns that a copied standard is how the three cloud series drifted
apart. This copy is therefore the single source of truth for this series only,
and it records what it changed and why. If the upstream standard moves, the
divergence below is the diff to review.

> **Primary objective:** technically accurate, concise, reproducible
> documentation that teaches the architecture today and is still useful for
> troubleshooting or redeployment a year later.

## Two deliverables

| | **BLOG.md** — what, why, results | **README.md / TESTS.md** — how to reproduce |
|---|---|---|
| Problem and outcome | yes | — |
| Services and concepts | yes | referenced |
| Architecture / data flow | yes | referenced |
| Implementation | key steps only | exact, in run order |
| Prerequisites | only what is needed | exact, with versions |
| SQL / commands | essential snippets | exact and copyable |
| Validation | actual results as evidence | procedures + expected output |
| Security and cost | yes | cost detail, limitations |
| Troubleshooting | important lessons | guidance |
| Cleanup | process + verification | exact commands + verification |

Blog target: 1,500–2,500 words, 4–7 screenshots. Do not duplicate the
reproduction guide inside the blog.

## Mandatory blog structure

Nine `##` headings, this exact text, this order:

```
Lab Overview · Cloud Services and Concepts · Architecture and Workflow
Prerequisites · Implementation · Validation and Evidence · Security and Cost
Troubleshooting and Lessons · Cleanup and Key Takeaways
```

- **Cloud Services and Concepts** — table header exactly
  `Service | Purpose here | What it is`. Every row fills both columns.
  *Purpose here* is why this lab needs it; *What it is* is plain English for a
  reader who has never used it. Then 1–3 paragraphs on the concepts the
  findings depend on.
- **Validation and Evidence** — `Test | Expected | Actual | Status`.
  Real measurements only. Explain what each result proves. Separate
  *deployed* from *works*.
- **Troubleshooting and Lessons** — Problem → Root Cause → Resolution →
  Lesson. Not a diary.
- **Security and Cost** — distinguish estimates from observed billing.

No full SQL or Terraform files, no terminal dumps, no repository trees with
per-file line counts. Link to the file instead.

## What this series changes from the upstream standard

Four deliberate divergences, each because the upstream rule assumes AWS.

1. **Terraform is not the spine.** Both vendors have providers, but on these
   free tiers the objects worth managing are tables, not infrastructure, and
   Databricks Free Edition provisions its own workspace with serverless
   compute only. Versioned SQL plus a runner replaces it. Say so in the post
   rather than contriving an `apply` to screenshot.

2. **Teardown verification measures idleness, not orphans.** There is no bill
   to protect and no orphaned resource to find — the trial stops. The real
   failure is an idle Snowflake warehouse burning credits overnight.
   `scripts/verify_idle.py` replaces `verify_torn_down.py`.

3. **Evidence is collected as data, not photographed.** The facts these labs
   claim live in queryable metadata, not in a console UI:

   | Claim | Evidence source |
   |---|---|
   | Pruning worked | `QUERY_HISTORY.partitions_scanned` / `partitions_total` |
   | MERGE rewrote the table | `DESCRIBE HISTORY` → `operationMetrics` |
   | Clustering degraded | the same metrics, before and after |
   | Credits burned | `WAREHOUSE_METERING_HISTORY` |

   `scripts/collect_evidence.py` writes these to `labs/NN-*/evidence/*.json`
   and the validation table is built from that file, not typed into it.
   Screenshots remain for what only a UI shows — a query profile panel, the
   warehouse monitor.

4. **Vendor facts carry a TTL.** Credit and DBU rates, free-tier limits and
   feature GA status rot faster on these platforms than on AWS.
   `vendor-facts.json` holds each fact with a source and a fetch date;
   `scripts/check_freshness.py` fails when one goes stale or was never
   verified. A capture date next to a figure is what you write instead of
   preventing staleness.

## Accuracy

Prioritise official vendor documentation. Clearly separate documented facts /
lab decisions / observed results / estimates / unverified claims. **Never
invent results, costs, references or evidence. If it cannot be verified, say
so.** Never describe planned work as completed.

A successful run does not prove the solution works. Every lab records negative
tests — the control refusing what it should refuse — not only positive ones.

## Enforcement

`python scripts/check.py` runs every gate and blocks. Each check carries a
`--self-test` that proves it can fail; a check that cannot fail is worse than
no check.

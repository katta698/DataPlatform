# Lab 01 briefing — Why did last Tuesday's revenue change?

**Status:** written after the fact. This lab was built and measured before the
briefing existed, which is backwards — in the AWS series the briefing is signed
off while nothing is deployed. Recorded honestly rather than backdated, and
lab 02 starts here instead.
**Platform:** Databricks Free Edition · serverless SQL warehouse (2X-Small) ·
catalog `workspace`, schema `lab`

## 1. The business problem

An orders business corrects itself constantly. A status moves from shipped to
delivered. An amount is adjusted after a dispute. An order lands days after the
event it records.

Finance reports daily revenue. Someone asks why last Tuesday's number is not
the number they wrote down last Tuesday, and nobody can answer — because the
pipeline overwrites current state and keeps no account of what moved.

**The ask:** build the nightly correction pipeline, then answer two questions
the team cannot currently answer. What does applying those corrections actually
cost? And how much of the closed reporting history do they disturb?

## 2. Why Databricks, and why Delta specifically

The question is about what an engine does to immutable storage when one row
changes. Delta is the right subject because it exposes the answer: every write
records `operationMetrics` saying how many rows it copied, how many files it
removed, and how many bytes it wrote. Most engines make you infer that from
duration.

Free Edition is the right venue because the whole experiment is about write
behaviour, not scale or cost, and it removes the billing risk entirely.

## 3. The questions the lab actually answers

| Question | What it shows |
|---|---|
| How many untouched rows does a MERGE copy? | Whether the engine is doing copy-on-write or merge-on-read |
| What does one table property change? | The size of the effect, same SQL either way |
| How much of closed history moves? | Whether the books can ever be closed |
| Can the original figure still be read? | Whether "what did we report then" has an answer |
| What cleans up afterwards, and when? | Where the deferred cost of merge-on-read lands |

## 4. Workflow

1. Generate 5,000,000 orders, 200,000 customers and fourteen nightly change
   batches locally. Upload to a Unity Catalog volume.
2. Load as Delta with a declared schema. Build silver twice, identically.
3. Apply seven nightly batches to each: one receiving corrections spread over
   24 months, one receiving them only in the last 30 days.
4. Build a third table with `delta.enableDeletionVectors = false` and apply one
   identical merge. That is the control.
5. Read `DESCRIBE HISTORY` for every merge. Collect to `results/*.json`.
6. Compare daily revenue before and after, per spread.
7. Read the pre-restatement total back with `VERSION AS OF`.

## 5. How we guarantee it costs nothing

Free Edition has no billing attached and no cloud account behind it. The
customer-managed trial — which bills EC2, EBS and NAT gateway to your own AWS
account — is deliberately not used.

`system.billing.usage` exists on Free Edition and returns zero rows, so no cost
can be measured here and none is claimed. Any figure for a paid workspace would
be an estimate and is out of scope.

## 6. What this lab will not show

**Scale.** 5,000,000 rows is 52 MiB in two files. Copy-on-write looks worse at
this size than on a table of thousands of files. The direction of the result
transfers; the magnitude does not.

**Read-side cost.** The lab measures what the merge wrote, not what deletion
vectors cost a reader before compaction.

**Concurrency.** Every statement runs alone.

## 7. Risks

- Deletion vectors may already be on by default, which would make the "before"
  arm of the experiment impossible without explicitly disabling them. *Realised:
  they were. The control table exists for exactly this reason.*
- A change feed with repeated corrections to the same order may contain
  duplicate keys. *Realised: 138 per batch spread over 24 months, 2,772 per
  batch concentrated in 30 days.*
- Databricks may compact the deletion vectors away before they can be observed.
  *Realised: `OPTIMIZE` ran unprompted.*

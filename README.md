# Snowflake / Databricks comparison lab

A controlled dataset and a set of exercises run identically on both platforms,
so the differences between them are measured rather than asserted.

Both are immutable columnar files on object storage plus metadata holding each
file's min/max per column. Pruning, time travel, clustering and cloning all
follow from that. The exercises target where the two genuinely diverge: the
write path and data layout.

- `SETUP.md` — accounts, free-tier limits, and the signup routes that can bill you
- `STANDARD.md` — the documentation standard every lab follows, and what it changes from the AWS/Azure/GCP series it derives from
- `labs/_template/` — the files each lab starts from
- `labs/NN-*/docs/BRIEFING.md` — the business problem, signed off before anything is deployed
- `labs/NN-*/docs/FIGURE_PLAN.md` — figure slots declared before capture
- `vendor-facts.json` — every vendor claim this series makes, with a source and a TTL

## Dataset

Generated locally, not downloaded. Public datasets are append-only and cannot
be made to misbehave on cue; these exercises need a change stream, deliberate
skew and late-arriving rows.

```
python generate.py                    # 5M orders, ~4 min
python generate.py --scale 50000000   # realistic partition counts, ~35 min
```

Output under `data/`, which is gitignored:

| Path | Contents |
|---|---|
| `customers.csv.gz` | 200k customers. Zipf-skewed, so the top 20 take ~40% of orders. |
| `orders/orders_*.csv.gz` | Initial table, 2M rows per file, near-sorted on `order_ts` over 24 months. |
| `changes/uniform/changes_day_NN.csv.gz` | 7 daily CDC batches. Updates land across all history. |
| `changes/recent/changes_day_NN.csv.gz` | Same batches, updates confined to the last 30 days. |

Each change batch is 1% of table size: 70% updates, 30% inserts, 2% of inserts
arriving up to 30 days late. Settled orders receive an amount correction rather
than a status move, which is what real CDC feeds do to closed records.

Reproducible — every order's attributes derive from a hash of its `order_id`,
so a given `--seed` always yields the same table and the expected pruning
counts stay valid.

### Why the two change flavours

The `uniform` and `recent` batches are the same size and shape. Only which rows
they touch differs. Running the same `MERGE` with each is the
write-amplification experiment: under copy-on-write, touching one row rewrites
its whole containing file, so a batch scattered across 24 months of history
rewrites most of the table, while the same batch concentrated in the recent
tail rewrites almost none of it.

## Exercises

Each runs on both platforms, and each becomes a lab under `labs/`.

1. **Load** — how files get cut, and what the platform does with the sort order it was handed.
2. **Pruning** — query by `order_ts`, by `customer_id`, by `region`. Count files read versus files present, and explain each result before looking it up.
3. **MERGE amplification** — apply `uniform`, then `recent`. Measure files rewritten.
4. **Layout** — break the clustering deliberately, watch pruning degrade, then repair it. Clustering key on Snowflake, liquid clustering on Databricks.
5. **Time travel and clone** — read an earlier version, clone the table, confirm the clone costs nothing.

Deletion vectors have no Snowflake equivalent and are the sharpest difference
exercise 3 exposes.

## Evidence is collected, not transcribed

The claims these labs make live in queryable metadata, not in a console UI:

| Claim | Evidence source |
|---|---|
| Pruning worked | `QUERY_HISTORY.partitions_scanned` / `partitions_total` |
| MERGE rewrote the table | `DESCRIBE HISTORY` → `operationMetrics` |
| Clustering degraded | the same metrics, before and after |
| Credits burned | `WAREHOUSE_METERING_HISTORY` |

```
python scripts/collect_evidence.py sf-pruning --lab 02-pruning --tag lab02-prune
python scripts/collect_evidence.py --render labs/02-pruning/results/*.json
```

The validation table in `BLOG.md` is built from that output. Screenshots stay
for what only a UI shows — a query profile panel, the warehouse monitor.

## Gates

```
python scripts/check.py              # every gate, blocks on failure
python scripts/check.py --self-test  # prove each gate can still fail
```

| Gate | Blocks on |
|---|---|
| `check_lab_shape.py` | missing or reordered sections, wrong table headers, placeholder or empty validation rows, oversized code blocks, file trees with line counts |
| `check_freshness.py` | a vendor fact that was never verified, or whose TTL has expired |

`scripts/verify_idle.py` runs after every lab: nothing running, auto-suspend
set tightly. It fails if it reached no platform, because a check that measured
nothing is not a pass.

Credentials come from the environment, never from a file here:

```
SNOWFLAKE_ACCOUNT  SNOWFLAKE_USER  SNOWFLAKE_PASSWORD
DATABRICKS_HOST    DATABRICKS_TOKEN  DATABRICKS_WAREHOUSE_ID
```

## State

Lab 01 (Databricks, Delta MERGE write amplification) is complete: built,
measured, captured, annotated and written. `python scripts/check.py` is green.

`vendor-facts.json` holds 20 claims, all verified — 8 by measurement during
lab 01, 12 by reading the vendor documentation. Unverified facts that nothing
cites warn rather than block; a fact cited by a published artefact blocks.

`collect_evidence.py` and `verify_idle.py` have now run against a live
workspace. Both had defects that only a live run exposed, both fixed.

The Snowflake side is unstarted — the key pair was generated but never
registered, so no Snowflake lab has run.

## Lab folder shape

Mirrors `AWS-Platform-Engineering-Lab/week-NN-*`:

```
labs/NN-slug/
  docs/BRIEFING.md          business problem, declared before deploy
  docs/FIGURE_PLAN.md       figure slots, declared before capture
  docs/blog/screenshots/    NN-name.raw.png, NN-name.png, NN-name.marks.json
  docs/blog/diagrams/       built by scripts/dbx_arch.py
  results/*.json            measured evidence, with the SQL that produced it
  sql/*.sql                 the implementation, in run order
  BLOG.md / README.md / TESTS.md
```

The post HTML is built by `scripts/build_post.py` and published to
`katta698.github.io/posts/`; the lab repo keeps the code and the evidence.

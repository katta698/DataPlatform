# Lab 02 — What deletion vectors cost a reader

How to reproduce. The findings are in `BLOG.md`, the measured results in
`TESTS.md`; this file is the runbook.

## What this lab proves

That a table carrying live deletion vectors costs about 4.8% more to read than
the same table after compaction — and that `OPTIMIZE` may decline to do that
compaction while reporting success.

## Prerequisites

- Databricks Free Edition, serverless SQL warehouse
- `workspace.lab.bronze_orders` and `bronze_changes` from lab 01, still loaded
- Python 3.11

## Environment

```
DATABRICKS_HOST=https://<workspace>.cloud.databricks.com
DATABRICKS_TOKEN=<pat>
DATABRICKS_WAREHOUSE_ID=<sql warehouse id>
```

## Run

```
python ../../scripts/dbx.py sql/00_setup.sql     # fresh table, deletion vectors on
python bench.py                                  # the three states, back to back
```

`bench.py` must run uninterrupted. Predictive optimization compacts deletion
vectors on its own schedule, and the middle state stops existing when it does.

## Validate

`system.query.history` lags by several minutes. Wait, then:

```
python ../../scripts/dbx.py sql/10_read_metrics.sql
python ../../scripts/collect_evidence.py sql-result --lab 02-deletion-vector-reads \
  --sql-file sql/10_read_metrics.sql --name read-metrics
```

Edit the run tag in `10_read_metrics.sql` to match the tag `bench.py` printed.

Two things to check before believing any of it:

- **Every measured read reports bytes.** A row with `read_bytes = 0` was
  served from the result cache and is not a measurement.
- **Zero deletion vectors before the third state.** `bench.py` prints this
  after the purge. If it is not zero, `REORG` did not do its job and the third
  state is the same as the second.

## Figures

```
python ../../scripts/dbx_arch.py --lab 02-deletion-vector-reads
python ../../scripts/shot.py <url> docs/blog/screenshots/NN-name.raw.png --click-text "History"
python <aws-lab>/scripts/screenshots/annotate.py NN-name.png NN-name.marks.json
```

`shot.py` refuses to run without `.redact`. Databricks prints the Predictive
Optimization service principal in history rows, and its identifiers are not
the same as the signed-in user's.

## Clean up

```
python ../../scripts/dbx.py -c "DROP TABLE IF EXISTS workspace.lab.dvread_orders"
python ../../scripts/verify_idle.py --only databricks
```

The lab 01 schema is left in place; later labs build on it.

## Known limitations

One correction batch on a 52 MB table, one reader, one full-scan query. The
direction of the result holds; the magnitude does not transfer to a table of
thousands of files taking corrections nightly without compaction.

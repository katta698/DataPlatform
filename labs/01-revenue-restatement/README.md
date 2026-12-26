# Lab 01 — Revenue restatement on Delta

How to reproduce. The narrative and findings are in `BLOG.md`; the measured
results are in `TESTS.md`; this file is the runbook.

## What this lab proves

That `delta.enableDeletionVectors` decides whether a MERGE copies zero
untouched rows or 4,965,138 of them, and that where corrections land decides
how much of your closed reporting history moves.

## Prerequisites

- Databricks Free Edition workspace (see `../../SETUP.md`)
- A personal access token: Settings > Developer > Access tokens
- Python 3.11
- Dataset generated: `python ../../generate.py` (5M orders, ~4 min, 96 MB)

## Environment

Credentials come from the environment, never from a file in the repo.

```
DATABRICKS_HOST=https://<workspace>.cloud.databricks.com
DATABRICKS_TOKEN=<pat>
DATABRICKS_WAREHOUSE_ID=<sql warehouse id>
```

## Run

```
python ../../scripts/dbx.py sql/00_setup.sql
python ../../scripts/dbx.py --upload ../../data/customers.csv.gz /Volumes/workspace/lab/raw/customers.csv.gz
for f in ../../data/orders/orders_*.csv.gz; do
  python ../../scripts/dbx.py --upload "$f" "/Volumes/workspace/lab/raw/orders/$(basename $f)"
done
# and the same for data/changes/{uniform,recent}/ into raw/changes/<spread>/
python ../../scripts/dbx.py sql/10_bronze.sql
python ../../scripts/dbx.py sql/20_silver.sql
python ../../scripts/dbx.py sql/30_gold_baseline.sql
python ../../scripts/dbx.py sql/40_merge.sql          # 14 MERGEs, ~4 min
python ../../scripts/dbx.py sql/45_nodv_control.sql   # copy-on-write control
```

On Git Bash, export `MSYS_NO_PATHCONV=1` first or `/Volumes/...` is rewritten
into a Windows path before the script sees it.

## Validate

```
python ../../scripts/dbx.py sql/50_measure.sql       # per-merge metrics
python ../../scripts/dbx.py sql/60_restatement.sql   # which closed days moved
python ../../scripts/dbx.py sql/70_timetravel.sql    # N2
```

Collect the evidence rather than reading it off a screen:

```
python ../../scripts/collect_evidence.py delta-merge --lab 01-revenue-restatement   --table workspace.lab.silver_orders_uniform --name merge-dv-on --limit 1
python ../../scripts/collect_evidence.py delta-merge --lab 01-revenue-restatement   --table workspace.lab.silver_orders_nodv --name merge-dv-off --limit 1
python ../../scripts/collect_evidence.py --render results/*.json
```

`--operation` defaults to `MERGE`. Pass it explicitly for anything else:
Databricks runs `OPTIMIZE` and `LIQUID TAGGING` of its own accord, so the
newest version is often not yours.

## Screenshots

Free Edition authenticates through Google, and Google refuses to sign in inside
an automation-launched browser. Start a real Chrome with a debugging port, sign
in once, leave it open:

```
python ../../scripts/shot.py <url> docs/blog/screenshots/NN-name.png   --click-text "History" --wait-ms 10000
```

`shot.py` refuses to run without `.redact` (gitignored). Databricks prints the
signed-in email in Owner columns, schema panes and lineage nodes.

## Diagrams

```
python ../../scripts/dbx_arch.py --lab 01-revenue-restatement
```

Icons are official Databricks SVGs; provenance in `_assets/dbx-icons/SOURCE.json`.

## Clean up

```
python ../../scripts/dbx.py -c "DROP SCHEMA workspace.lab CASCADE"
python ../../scripts/verify_idle.py --only databricks
```

`verify_idle.py` exiting 0 is the only acceptable end state. It fails if it
reached no platform, because a check that measured nothing is not a pass.

## Known limitations

5,000,000 rows is 52 MiB in 2 files, so copy-on-write looks worse here than it
would on a table of thousands of files — the direction holds, the magnitude
does not transfer. No cost is measured: Free Edition has no billing, and
`system.billing.usage` exists but returns 0 rows. Read-side deletion-vector
cost is not measured; Databricks compacted them away before it could be — lab
02 measures it on a fresh table.

The 70x result is bytes written. The same captures show 7.8% less wall-clock
and no measured money, so it is not a latency or cost multiplier. The tables
are liquid-clustered, not partitioned; on a partitioned table `MERGE` may
rewrite touched files rather than write a deletion vector. And N2's time-travel
read proves the version was readable hours after the merge, not that it
survives `delta.logRetentionDuration` (default 30 days) or a `VACUUM` past
`delta.deletedFileRetentionDuration` (default 7 days).

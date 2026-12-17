# Lab NN — <title>

How to reproduce this lab. The narrative, the findings and the evidence are in
`BLOG.md`; this file is the runbook and should be enough on its own.

## What this lab proves

One sentence. Not what it builds — what it demonstrates.

## Prerequisites

- Snowflake trial, Enterprise edition, warehouse `LAB_WH` (X-Small, auto-suspend 60s)
- Databricks Free Edition workspace
- Python 3.11, `pip install -r ../../requirements.txt`
- Dataset generated: `python ../../generate.py --scale <N>`
- Depends on lab NN: <what it left behind, or "nothing">

## Environment

Credentials come from the environment and never from a file in the repo.

```
SNOWFLAKE_ACCOUNT  SNOWFLAKE_USER  SNOWFLAKE_PASSWORD
DATABRICKS_HOST    DATABRICKS_TOKEN    DATABRICKS_WAREHOUSE_ID
```

## Run

```
<exact commands, in order>
```

## Validate

```
<exact commands, with the expected output>
```

Then collect the evidence rather than reading it off a screen:

```
python ../../scripts/collect_evidence.py <kind> --lab NN-<slug> ...
python ../../scripts/collect_evidence.py --render evidence/*.json
```

## Clean up

```
<exact teardown commands>
python ../../scripts/verify_idle.py
```

`verify_idle.py` exiting 0 is the only acceptable end state. It fails if it
reached no platform, because a check that measured nothing is not a pass.

## Known limitations

What this lab does not cover, and what breaks at real scale.

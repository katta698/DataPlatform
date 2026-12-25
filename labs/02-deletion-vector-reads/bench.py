#!/usr/bin/env python3
"""Measure what live deletion vectors cost a reader.

    python labs/02-deletion-vector-reads/bench.py

Runs one identical aggregate at three states of the same table -- before any
correction, with deletion vectors live, and after OPTIMIZE -- and records what
each read actually did from system.query.history.

Two constraints shape it. The states must run back to back, because predictive
optimization compacts deletion vectors unprompted and the middle state stops
existing. And every statement carries a unique tag, because the result cache
would otherwise answer all nine reads from the first one and show no
difference at all.
"""
import json
import os
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import dbx  # noqa: E402

TABLE = "workspace.lab.dvread_orders"
REPS = 3
RUN = uuid.uuid4().hex[:8]
NONCE = [1]

# Defeating the cache needs a predicate the optimiser cannot fold away. A
# comment is normalised out; a constant comparison is folded at compile time,
# so both left the plan identical and the cache answered with 0 bytes read.
# order_id > -N is always true, varies per execution and survives into the plan.
# The comment is kept only so the run can be found in query history.
READ = ("-- %s" + chr(10) +
        "SELECT COUNT(*) AS orders, ROUND(SUM(amount), 2) AS revenue "
        "FROM " + TABLE + " WHERE status <> 'CANCELLED' AND order_id > -%d")

MERGE = """
MERGE INTO %s t
USING (
  SELECT order_id, customer_id, order_ts, status, amount, region, channel, notes
  FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY change_ts DESC) AS rn
    FROM workspace.lab.bronze_changes
    WHERE spread = 'uniform' AND batch_day = 1
  ) WHERE rn = 1
) s
  ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
""" % TABLE


def read_tag(state, rep):
    """Unique per execution: the result cache keys on statement text."""
    return "dvread-%s-%s-r%d" % (RUN, state, rep)


def measure(wid, state):
    """One unmeasured warm-up, then REPS measured reads.

    The warm-up matters: the first query against a state pays compile and
    cold-cache costs that have nothing to do with deletion vectors, and it is
    what made the baseline look slower than the state it was the baseline for.
    """
    dbx.execute(READ % (read_tag(state, 0), NONCE[0]), wid)
    NONCE[0] += 1
    for rep in range(1, REPS + 1):
        dbx.execute(READ % (read_tag(state, rep), NONCE[0]), wid)
        NONCE[0] += 1
        print("   %s done" % read_tag(state, rep), flush=True)


def dv_count(wid):
    """Deletion vectors still live on the table, from the Delta log."""
    res = dbx.execute(
        "SELECT SUM(CAST(COALESCE(operationMetrics['numTargetDeletionVectorsAdded'],'0') AS INT)) "
        "- SUM(CAST(COALESCE(operationMetrics['numDeletionVectorsRemoved'],'0') AS INT)) AS live "
        "FROM (DESCRIBE HISTORY %s)" % TABLE, wid)
    rows = (res.get("result") or {}).get("data_array") or [["?"]]
    return rows[0][0]


def main():
    wid = dbx.warehouse_id()
    out = {"run": RUN, "table": TABLE, "reps": REPS, "read_sql": READ, "states": {}}

    print("S1 baseline -- no corrections applied")
    measure(wid, "s1")
    out["states"]["s1"] = {"when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                           "live_deletion_vectors": dv_count(wid)}

    print("applying one nightly batch")
    dbx.execute(MERGE, wid)

    print("S2 deletion vectors live -- measured immediately")
    measure(wid, "s2")
    out["states"]["s2"] = {"when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                           "live_deletion_vectors": dv_count(wid)}

    # OPTIMIZE alone left the deletion vector in place on the first run -- its
    # metrics came back empty. REORG ... APPLY (PURGE) is the command that
    # actually materialises them.
    print("REORG APPLY (PURGE)")
    dbx.execute("REORG TABLE %s APPLY (PURGE)" % TABLE, wid)
    print("   live deletion vectors after purge: %s" % dv_count(wid))

    print("S3 after compaction")
    measure(wid, "s3")
    out["states"]["s3"] = {"when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                           "live_deletion_vectors": dv_count(wid)}

    dest = Path(__file__).resolve().parent / "results" / "run.json"
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("\nrun tag %s -- wrote %s" % (RUN, dest.name))
    print("query history lags; collect metrics with collect.py once it catches up")


if __name__ == "__main__":
    main()

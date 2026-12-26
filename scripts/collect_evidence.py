#!/usr/bin/env python3
"""Pull a lab's evidence out of the platform's own metadata, as data.

    python scripts/collect_evidence.py sf-pruning  --lab 02 --tag lab02-prune
    python scripts/collect_evidence.py delta-merge --lab 03 --table main.lab.orders
    python scripts/collect_evidence.py --render labs/02-pruning/evidence/*.json

The claims these labs make -- "pruning worked", "the MERGE rewrote the table" --
are numbers in QUERY_HISTORY and in the Delta log, not pixels in a console. So
they are collected rather than transcribed, and the validation table in BLOG.md
is rendered from the JSON. Screenshots stay for what only a UI shows.

Each file records the SQL that produced it, so a figure whose source is gone is
not a claim you can no longer check.

Credentials from the environment: SNOWFLAKE_*, DATABRICKS_HOST/TOKEN.

NOTE: written 2026-11-22 against the documented APIs and not yet run against a
live account. First real run is part of lab 02.
"""
import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

SF_PRUNING_SQL = """
SELECT query_id, query_tag, partitions_scanned, partitions_total,
       bytes_scanned, rows_produced, execution_time, warehouse_size
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE query_tag = %s
  AND start_time >= DATEADD(day, -2, CURRENT_TIMESTAMP())
ORDER BY start_time DESC
"""


IDENTITY_KEYS = ("userId", "userName", "user_name", "user_id", "email",
                 "jobOwnerId", "workspaceId", "clusterId",
                 "queryHistoryStatementId", "cache_origin_statement_id",
                 "statement_id")


def redactions():
    """Strings to mask, from .redact. Same list the screenshot tool uses."""
    f = REPO / ".redact"
    if not f.exists():
        return []
    return [l.strip() for l in f.read_text(encoding="utf-8-sig").splitlines()
            if l.strip() and not l.startswith("#")]


def scrub(obj, needles):
    """Strip identity out of collected evidence before it is committed.

    DESCRIBE HISTORY returns userName and userId on every row. These files are
    published, and a redactor that only covers screenshots leaves the same
    identity sitting in the JSON beside them -- which is where it was found.
    """
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out[k] = "redacted" if k in IDENTITY_KEYS and v else scrub(v, needles)
        return out
    if isinstance(obj, list):
        return [scrub(v, needles) for v in obj]
    if isinstance(obj, str):
        # Delta history nests a JSON blob in the `job` column, so an identity
        # can sit inside a string rather than under a key of its own. That is
        # how jobOwnerId survived the first pass and reached a public file.
        obj = re.sub(r'("(?:jobOwnerId|workspaceId|userId|userName)"\s*:\s*")'
                     r'[^"]*(")', r'<redacted>', obj)
        for n in needles:
            if n and n in obj:
                obj = obj.replace(n, "redacted")
        return obj
    return obj


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write(lab, name, payload):
    payload = scrub(payload, redactions())
    out = REPO / "labs" / lab / "results"
    out.mkdir(parents=True, exist_ok=True)
    path = out / (name + ".json")
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("wrote %s" % path.relative_to(REPO))
    return path


def sf_pruning(args):
    try:
        import snowflake.connector
    except ImportError:
        sys.exit("snowflake-connector-python is not installed")
    for v in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD"):
        if not os.environ.get(v):
            sys.exit("not set: " + v)

    conn = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ["SNOWFLAKE_PASSWORD"],
        login_timeout=30,
    )
    try:
        cur = conn.cursor()
        cur.execute(SF_PRUNING_SQL, (args.tag,))
        cols = [d[0].lower() for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        conn.close()

    if not rows:
        sys.exit("no QUERY_HISTORY rows for tag %r -- ACCOUNT_USAGE lags by "
                 "up to 45 minutes, so this may simply be too early" % args.tag)

    for r in rows:
        total = r.get("partitions_total") or 0
        scanned = r.get("partitions_scanned") or 0
        r["pruned_pct"] = round(100.0 * (total - scanned) / total, 1) if total else None

    return write(args.lab, args.name or ("sf-pruning-" + args.tag), {
        "captured": now(),
        "platform": "snowflake",
        "kind": "pruning",
        "query_tag": args.tag,
        "sql": SF_PRUNING_SQL.strip(),
        "caveat": "ACCOUNT_USAGE.QUERY_HISTORY lags real time; re-read if a "
                  "query is missing",
        "rows": rows,
    })


def dbx_statement(sql, warehouse_id):
    host = os.environ["DATABRICKS_HOST"].rstrip("/")
    body = json.dumps({
        "statement": sql,
        "warehouse_id": warehouse_id,
        "wait_timeout": "30s",
    }).encode()
    req = urllib.request.Request(
        host + "/api/2.0/sql/statements",
        data=body,
        headers={"Authorization": "Bearer " + os.environ["DATABRICKS_TOKEN"],
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.loads(r.read())

    state = res.get("status", {}).get("state")
    sid = res.get("statement_id")
    while state in ("PENDING", "RUNNING") and sid:
        time.sleep(2)
        poll = urllib.request.Request(
            host + "/api/2.0/sql/statements/" + sid,
            headers={"Authorization": "Bearer " + os.environ["DATABRICKS_TOKEN"]},
        )
        with urllib.request.urlopen(poll, timeout=60) as r:
            res = json.loads(r.read())
        state = res.get("status", {}).get("state")

    if state != "SUCCEEDED":
        sys.exit("statement ended %s: %s" % (state, res.get("status")))
    return res


def delta_merge(args):
    for v in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "DATABRICKS_WAREHOUSE_ID"):
        if not os.environ.get(v):
            sys.exit("not set: " + v)

    # Filter to the operation being evidenced. DESCRIBE HISTORY returns newest
    # first, and Databricks runs OPTIMIZE and LIQUID TAGGING of its own accord
    # after a MERGE -- so an unfiltered LIMIT captures the janitor's work and
    # reports empty metrics for the operation you actually asked about.
    sql = ("SELECT * FROM (DESCRIBE HISTORY %s) WHERE operation = '%s' "
           "ORDER BY version LIMIT %d" % (args.table, args.operation, args.limit))
    res = dbx_statement(sql, os.environ["DATABRICKS_WAREHOUSE_ID"])
    schema = [c["name"] for c in res["manifest"]["schema"]["columns"]]
    data = res.get("result", {}).get("data_array") or []
    rows = [dict(zip(schema, r)) for r in data]

    for r in rows:
        m = r.get("operationMetrics")
        if isinstance(m, str):
            try:
                r["operationMetrics"] = json.loads(m)
            except ValueError:
                pass

    return write(args.lab, args.name or "delta-history", {
        "captured": now(),
        "platform": "databricks",
        "kind": "delta-history",
        "operation": args.operation,
        "table": args.table,
        "sql": sql,
        "rows": rows,
    })


def sql_result(args):
    """Capture the rows of a committed .sql file, with the SQL alongside.

    For findings that are an aggregate rather than a Delta operation -- the
    restatement comparison, for instance -- so every number in a post has a
    collected artefact behind it rather than being read off a terminal.
    """
    for v in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "DATABRICKS_WAREHOUSE_ID"):
        if not os.environ.get(v):
            sys.exit("not set: " + v)
    text = Path(args.sql_file).read_text(encoding="utf-8-sig")
    stmts = [x.strip() for x in text.split(";") if x.strip()
             and not all(l.strip().startswith("--") or not l.strip()
                         for l in x.splitlines())]
    if not stmts:
        sys.exit("no statements in %s" % args.sql_file)
    sql = stmts[-1]
    res = dbx_statement(sql, os.environ["DATABRICKS_WAREHOUSE_ID"])
    cols = [c["name"] for c in res["manifest"]["schema"]["columns"]]
    rows = [dict(zip(cols, r))
            for r in (res.get("result") or {}).get("data_array") or []]
    return write(args.lab, args.name or Path(args.sql_file).stem, {
        "captured": now(),
        "platform": "databricks",
        "kind": "sql-result",
        "sql_file": args.sql_file,
        "sql": sql,
        "columns": cols,
        "rows": rows,
    })


ROW_SHAPES = {
    "pruning": [
        ("Partitions scanned", lambda r: r.get("partitions_scanned")),
        ("Partitions total", lambda r: r.get("partitions_total")),
        ("Pruned", lambda r: "%s%%" % r.get("pruned_pct")),
        ("Bytes scanned", lambda r: r.get("bytes_scanned")),
    ],
    "delta-history": [
        ("Operation", lambda r: r.get("operation")),
        ("Rows updated", lambda r: (r.get("operationMetrics") or {}).get(
            "numTargetRowsUpdated")),
        ("Rows COPIED", lambda r: (r.get("operationMetrics") or {}).get(
            "numTargetRowsCopied")),
        ("Files added", lambda r: (r.get("operationMetrics") or {}).get(
            "numTargetFilesAdded")),
        ("Files removed", lambda r: (r.get("operationMetrics") or {}).get(
            "numTargetFilesRemoved")),
        ("Bytes added", lambda r: (r.get("operationMetrics") or {}).get(
            "numTargetBytesAdded")),
        ("Bytes removed", lambda r: (r.get("operationMetrics") or {}).get(
            "numTargetBytesRemoved")),
    ],
}


def render(paths):
    """Print markdown the BLOG.md validation table can be built from."""
    for pattern in paths:
        for path in sorted(glob.glob(pattern)):
            payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            kind = payload.get("kind")
            shape = ROW_SHAPES.get(kind)
            print("\n<!-- %s  captured %s -->" % (path, payload.get("captured")))
            if not shape:
                print("unknown evidence kind %r" % kind)
                continue
            print("| Measure | Value |")
            print("|---|---|")
            want = payload.get("operation")
            rows = [r for r in payload.get("rows", [])
                    if not want or r.get("operation") == want]
            if not rows:
                print("no %s rows in this evidence file" % (want or "matching"))
                continue
            for row in rows:
                for label, get in shape:
                    print("| %s | %s |" % (label, get(row)))
                print("|  |  |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", nargs="?",
                    choices=["sf-pruning", "delta-merge", "sql-result"])
    ap.add_argument("--lab", help="lab directory name, e.g. 02-pruning")
    ap.add_argument("--tag", help="Snowflake query_tag to look up")
    ap.add_argument("--table", help="Delta table, catalog.schema.name")
    ap.add_argument("--sql-file",
                    help="a .sql file; its last statement's rows become the evidence")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--operation", default="MERGE",
                    help="Delta history operation to evidence")
    ap.add_argument("--name", help="evidence filename stem")
    ap.add_argument("--render", nargs="+", metavar="JSON",
                    help="print a markdown table from evidence files")
    args = ap.parse_args()

    if args.render:
        render(args.render)
        return
    if not args.kind:
        ap.error("give a kind, or --render")
    if not args.lab:
        ap.error("--lab is required")

    if args.kind == "sql-result":
        if not args.sql_file:
            ap.error("sql-result needs --sql-file")
        sql_result(args)
        return
    if args.kind == "sf-pruning":
        if not args.tag:
            ap.error("sf-pruning needs --tag")
        sf_pruning(args)
    else:
        if not args.table:
            ap.error("delta-merge needs --table")
        delta_merge(args)


if __name__ == "__main__":
    main()

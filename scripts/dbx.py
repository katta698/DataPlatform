#!/usr/bin/env python3
"""Run SQL against the lab Databricks workspace, over the Statement Execution API.

    python scripts/dbx.py -c "SELECT current_catalog(), current_schema()"
    python scripts/dbx.py labs/01-revenue-restatement/sql/10_bronze.sql
    python scripts/dbx.py --whoami
    python scripts/dbx.py --upload data/customers.csv.gz /Volumes/workspace/lab/raw/

Versioned SQL plus a runner, rather than notebooks as source: a notebook is a
fine place to demonstrate something, but the committed artefact has to be
re-runnable without a human clicking cells.

Environment:
    DATABRICKS_HOST          https://dbc-....cloud.databricks.com
    DATABRICKS_TOKEN         personal access token
    DATABRICKS_WAREHOUSE_ID  SQL warehouse to run on (else the first one found)
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

API_STATEMENTS = "/api/2.0/sql/statements"
API_WAREHOUSES = "/api/2.0/sql/warehouses"
API_ME = "/api/2.0/preview/scim/v2/Me"
API_FILES = "/api/2.0/fs/files"


def env(name):
    v = os.environ.get(name)
    if not v:
        sys.exit("not set: " + name)
    return v.rstrip("/") if name == "DATABRICKS_HOST" else v


def call(path, method="GET", body=None, raw=None, content_type=None):
    host, token = env("DATABRICKS_HOST"), env("DATABRICKS_TOKEN")
    headers = {"Authorization": "Bearer " + token}
    data = None
    if raw is not None:
        data = raw
        headers["Content-Type"] = content_type or "application/octet-stream"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(host + path, data=data, headers=headers,
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            payload = r.read()
            return json.loads(payload) if payload else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:400]
        sys.exit("HTTP %s on %s %s\n%s" % (exc.code, method, path, detail))


def warehouse_id():
    wid = os.environ.get("DATABRICKS_WAREHOUSE_ID")
    if wid:
        return wid
    hits = call(API_WAREHOUSES).get("warehouses", [])
    if not hits:
        sys.exit("no SQL warehouse in this workspace")
    return hits[0]["id"]


def split_sql(text):
    """Split on ';' ending a line, ignoring comments."""
    lines = [l for l in text.splitlines() if not l.strip().startswith("--")]
    out, buf = [], []
    for line in lines:
        buf.append(line)
        if line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            if stmt:
                out.append(stmt)
            buf = []
    tail = "\n".join(buf).strip().rstrip(";").strip()
    if tail:
        out.append(tail)
    return out


def execute(sql, wid, catalog=None, schema=None):
    body = {"statement": sql, "warehouse_id": wid, "wait_timeout": "50s",
            "format": "JSON_ARRAY", "disposition": "INLINE"}
    if catalog:
        body["catalog"] = catalog
    if schema:
        body["schema"] = schema

    res = call(API_STATEMENTS, "POST", body)
    sid = res.get("statement_id")
    state = res.get("status", {}).get("state")
    waited = 0
    while state in ("PENDING", "RUNNING"):
        time.sleep(3)
        waited += 3
        if waited > 1200:
            sys.exit("statement %s still %s after 20 minutes" % (sid, state))
        res = call("%s/%s" % (API_STATEMENTS, sid))
        state = res.get("status", {}).get("state")

    if state != "SUCCEEDED":
        err = res.get("status", {}).get("error", {})
        raise RuntimeError("%s: %s" % (state, err.get("message", res.get("status"))))
    return res


def show(res, limit=30):
    manifest = res.get("manifest") or {}
    cols = [c["name"] for c in (manifest.get("schema") or {}).get("columns", [])]
    rows = (res.get("result") or {}).get("data_array") or []
    if not cols:
        return
    if not rows:
        print("   (no rows)")
        return
    shown = rows[:limit]
    widths = [min(38, max(len(str(c)), *(len(str(r[i])) for r in shown)))
              for i, c in enumerate(cols)]
    print("   " + "  ".join(str(c)[:w].ljust(w) for c, w in zip(cols, widths)))
    print("   " + "  ".join("-" * w for w in widths))
    for r in shown:
        print("   " + "  ".join(str(v)[:w].ljust(w) for v, w in zip(r, widths)))
    if len(rows) > limit:
        print("   ... %d more rows" % (len(rows) - limit))


def normalise_remote(remote):
    """Undo Git Bash path mangling: it rewrites /Volumes/... into
    C:/Program Files/Git/Volumes/... before the script ever sees it."""
    remote = remote.replace("\\", "/")
    idx = remote.find("/Volumes/")
    if idx > 0:
        remote = remote[idx:]
    if not remote.startswith("/Volumes/"):
        sys.exit("remote path must be under /Volumes/, got %r" % remote)
    return remote


def upload(local, remote):
    """PUT a local file into a Unity Catalog volume."""
    remote = normalise_remote(remote)
    if remote.endswith("/"):
        remote += os.path.basename(local)
    with open(local, "rb") as fh:
        data = fh.read()
    call("%s%s?overwrite=true" % (API_FILES, remote), "PUT", raw=data)
    print("uploaded %s -> %s (%.1f MB)" % (local, remote, len(data) / 1048576))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sql_file", nargs="?")
    ap.add_argument("-c", "--command")
    ap.add_argument("--catalog")
    ap.add_argument("--schema")
    ap.add_argument("--whoami", action="store_true")
    ap.add_argument("--upload", nargs=2, metavar=("LOCAL", "REMOTE"))
    ap.add_argument("--continue-on-error", action="store_true")
    args = ap.parse_args()

    if args.upload:
        upload(*args.upload)
        return

    if args.whoami:
        me = call(API_ME)
        print("user:      %s" % me.get("userName"))
        whs = call(API_WAREHOUSES).get("warehouses", [])
        for w in whs:
            print("warehouse: %s  %s  %s  auto_stop=%s"
                  % (w["id"], w["name"], w["state"], w.get("auto_stop_mins")))
        statements = ["SELECT current_catalog() AS catalog, "
                      "current_schema() AS schema, current_version() AS version"]
    elif args.command:
        statements = split_sql(args.command)
    elif args.sql_file:
        with open(args.sql_file, encoding="utf-8-sig") as fh:
            statements = split_sql(fh.read())
    else:
        ap.error("give a .sql file, -c, --whoami or --upload")

    wid = warehouse_id()
    failures = 0
    for i, stmt in enumerate(statements, 1):
        head = " ".join(stmt.split())[:90]
        print("\n[%d/%d] %s" % (i, len(statements), head), flush=True)
        try:
            show(execute(stmt, wid, args.catalog, args.schema))
        except RuntimeError as exc:
            failures += 1
            print("   ERROR: %s" % str(exc).splitlines()[0][:300])
            if not args.continue_on_error:
                sys.exit(1)

    if failures:
        print("\n%d of %d statements failed" % (failures, len(statements)))
        sys.exit(1)
    print("\n%d statements OK" % len(statements))


if __name__ == "__main__":
    main()

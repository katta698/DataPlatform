#!/usr/bin/env python3
"""Fail if anything is still running, or could run without stopping itself.

    python scripts/verify_idle.py                 # both platforms
    python scripts/verify_idle.py --only snowflake

Run after every lab. On these free tiers there is no orphaned resource to find
and no bill to protect -- the trial simply stops. The way money actually
disappears here is a warehouse left running overnight, so this checks for
running compute and for auto-suspend being set tightly enough to save you when
you forget.

Credentials come from the environment, never from a file in the repo:

    SNOWFLAKE_ACCOUNT  SNOWFLAKE_USER  SNOWFLAKE_PASSWORD
    DATABRICKS_HOST    DATABRICKS_TOKEN

NOTE: written 2026-11-22 against the documented APIs and not yet run against a
live account. The first real run is part of lab 01, and anything it gets wrong
is a lab 01 finding.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

MAX_AUTO_SUSPEND = 60  # seconds


def sf_connect():
    try:
        import snowflake.connector
    except ImportError:
        return None, "snowflake-connector-python is not installed"
    missing = [v for v in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER",
                           "SNOWFLAKE_PASSWORD") if not os.environ.get(v)]
    if missing:
        return None, "not set: " + ", ".join(missing)
    try:
        conn = snowflake.connector.connect(
            account=os.environ["SNOWFLAKE_ACCOUNT"],
            user=os.environ["SNOWFLAKE_USER"],
            password=os.environ["SNOWFLAKE_PASSWORD"],
            login_timeout=30,
        )
        return conn, None
    except Exception as exc:
        return None, "connect failed: %s" % exc


def check_snowflake():
    """Return (findings, notes, reached) -- reached is False when nothing was
    actually inspected, which must never read as a pass."""
    conn, err = sf_connect()
    if err:
        return [], ["snowflake NOT CHECKED: %s" % err], False

    findings, notes = [], []
    try:
        cur = conn.cursor()
        cur.execute("SHOW WAREHOUSES")
        cols = [d[0].lower() for d in cur.description]
        for row in cur.fetchall():
            w = dict(zip(cols, row))
            name = w.get("name")
            state = str(w.get("state", "")).upper()
            suspend = w.get("auto_suspend")
            if state not in ("SUSPENDED", "SUSPENDING"):
                findings.append("warehouse %s is %s" % (name, state))
            if not suspend:
                findings.append("warehouse %s has auto_suspend disabled" % name)
            elif int(suspend) > MAX_AUTO_SUSPEND:
                findings.append("warehouse %s auto_suspend is %ss, want <= %ss"
                                % (name, suspend, MAX_AUTO_SUSPEND))

        cur.execute("""
            SELECT warehouse_name, ROUND(SUM(credits_used), 4)
            FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
            WHERE start_time >= DATEADD(day, -1, CURRENT_TIMESTAMP())
            GROUP BY 1 ORDER BY 2 DESC
        """)
        rows = cur.fetchall()
        if rows:
            notes.append("credits last 24h (up to 3h behind): " + ", ".join(
                "%s=%s" % (r[0], r[1]) for r in rows))
        else:
            notes.append("no metering rows in the last 24h")
    except Exception as exc:
        findings.append("snowflake query failed: %s" % exc)
    finally:
        conn.close()
    return findings, notes, True


def dbx_get(path):
    host = os.environ["DATABRICKS_HOST"].rstrip("/")
    req = urllib.request.Request(
        host + path,
        headers={"Authorization": "Bearer " + os.environ["DATABRICKS_TOKEN"]},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def check_databricks():
    missing = [v for v in ("DATABRICKS_HOST", "DATABRICKS_TOKEN")
               if not os.environ.get(v)]
    if missing:
        return [], ["databricks NOT CHECKED: not set: " + ", ".join(missing)], False

    findings, notes = [], []
    try:
        data = dbx_get("/api/2.0/sql/warehouses")
        warehouses = data.get("warehouses", [])
        if not warehouses:
            notes.append("no SQL warehouses")
        for w in warehouses:
            state = str(w.get("state", "")).upper()
            name = w.get("name")
            if state not in ("STOPPED", "STOPPING", "DELETED"):
                findings.append("sql warehouse %s is %s" % (name, state))
            mins = w.get("auto_stop_mins")
            if mins in (0, None):
                findings.append("sql warehouse %s has auto-stop disabled" % name)
            else:
                notes.append("sql warehouse %s auto-stop %s min" % (name, mins))
    except urllib.error.HTTPError as exc:
        findings.append("databricks API %s: %s" % (exc.code, exc.reason))
    except Exception as exc:
        findings.append("databricks call failed: %s" % exc)
    return findings, notes, True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["snowflake", "databricks"])
    args = ap.parse_args()

    findings, notes, reached = [], [], []
    if args.only in (None, "snowflake"):
        f, n, ok = check_snowflake()
        findings += f
        notes += n
        if ok:
            reached.append("snowflake")
    if args.only in (None, "databricks"):
        f, n, ok = check_databricks()
        findings += f
        notes += n
        if ok:
            reached.append("databricks")

    for n in notes:
        print("note  " + n)
    for f in findings:
        print("FAIL  " + f)

    # A pass has to say what it measured. Reporting "idle" after reaching
    # nothing is the failure this check exists to prevent.
    if not reached:
        print("\nFAIL  reached no platform -- this is not a pass, it is a "
              "missing measurement")
        sys.exit(1)
    if findings:
        print("\n%d finding(s) across %s -- something is running or cannot "
              "stop itself" % (len(findings), ", ".join(reached)))
        sys.exit(1)
    print("\nidle: %s checked" % ", ".join(reached))
    if args.only is None and len(reached) < 2:
        print("note  only %s was reachable; the other was not measured"
              % ", ".join(reached))


if __name__ == "__main__":
    main()

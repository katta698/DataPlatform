#!/usr/bin/env python3
"""Run SQL against the lab Snowflake account.

    python scripts/sf.py -c "SELECT CURRENT_VERSION()"
    python scripts/sf.py labs/01-setup/setup.sql
    python scripts/sf.py --whoami

Terraform is not the spine of this series -- the objects worth managing are
tables, not infrastructure -- so versioned SQL plus this runner takes its
place. A .sql file committed next to its results is the reproducible artefact.

Account comes from SNOWFLAKE_ACCOUNT, or --account.

Authentication, in order of preference:
  SNOWFLAKE_PAT       programmatic access token, unattended
  private key         SNOWFLAKE_PRIVATE_KEY_PATH (+ _PASSPHRASE), unattended
  SNOWFLAKE_PASSWORD  password, unattended
  otherwise           externalbrowser SSO, which needs a human to approve

Statements are split on semicolons at end of line, so a semicolon inside a
string or a $$ body does not split a statement.
"""
import argparse
import os
import re
import sys

ACCOUNT_ENV = "SNOWFLAKE_ACCOUNT"


def split_sql(text):
    """Split on ';' that ends a line, ignoring $$-quoted bodies and comments."""
    text = re.sub(r"^\s*--.*$", "", text, flags=re.M)
    out, buf, in_dollar = [], [], False
    for line in text.splitlines():
        if line.count("$$") % 2:
            in_dollar = not in_dollar
        buf.append(line)
        if not in_dollar and line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            if stmt:
                out.append(stmt)
            buf = []
    tail = "\n".join(buf).strip().rstrip(";").strip()
    if tail:
        out.append(tail)
    return out


def connect(account, role=None, warehouse=None):
    import snowflake.connector

    kw = {"account": account, "login_timeout": 300}
    if role:
        kw["role"] = role
    if warehouse:
        kw["warehouse"] = warehouse

    user = os.environ.get("SNOWFLAKE_USER")
    if user:
        kw["user"] = user

    if os.environ.get("SNOWFLAKE_PAT"):
        kw["token"] = os.environ["SNOWFLAKE_PAT"]
        kw["authenticator"] = "PROGRAMMATIC_ACCESS_TOKEN"
        how = "programmatic access token"
    elif os.environ.get("SNOWFLAKE_PRIVATE_KEY_PATH"):
        from cryptography.hazmat.primitives import serialization

        pw = os.environ.get("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE")
        with open(os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"], "rb") as fh:
            key = serialization.load_pem_private_key(
                fh.read(), password=pw.encode() if pw else None)
        kw["private_key"] = key.private_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption())
        how = "key pair"
    elif os.environ.get("SNOWFLAKE_PASSWORD"):
        kw["password"] = os.environ["SNOWFLAKE_PASSWORD"]
        how = "password"
    else:
        kw["authenticator"] = "externalbrowser"
        how = "externalbrowser SSO -- approve the sign-in in your browser"

    print("connecting to %s via %s" % (account, how), flush=True)
    return snowflake.connector.connect(**kw)


def show(cur, limit=40):
    if cur.description is None:
        return
    cols = [d[0] for d in cur.description]
    rows = cur.fetchmany(limit)
    if not rows:
        print("   (no rows)")
        return
    widths = [max(len(str(c)), *(len(str(r[i])) for r in rows))
              for i, c in enumerate(cols)]
    widths = [min(w, 38) for w in widths]
    line = "  ".join(str(c)[:w].ljust(w) for c, w in zip(cols, widths))
    print("   " + line)
    print("   " + "  ".join("-" * w for w in widths))
    for r in rows:
        print("   " + "  ".join(str(v)[:w].ljust(w)
                                for v, w in zip(r, widths)))
    more = cur.fetchmany(1)
    if more:
        print("   ... truncated at %d rows" % limit)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sql_file", nargs="?", help="path to a .sql file")
    ap.add_argument("-c", "--command", help="SQL to run instead of a file")
    ap.add_argument("--account", default=os.environ.get(ACCOUNT_ENV))
    ap.add_argument("--role")
    ap.add_argument("--warehouse")
    ap.add_argument("--whoami", action="store_true")
    ap.add_argument("--continue-on-error", action="store_true",
                    help="report a failed statement and carry on")
    args = ap.parse_args()

    if not args.account:
        sys.exit("no account: set %s or pass --account" % ACCOUNT_ENV)

    if args.whoami:
        statements = ["SELECT CURRENT_ACCOUNT() AS account, CURRENT_USER() AS user, "
                      "CURRENT_ROLE() AS role, CURRENT_REGION() AS region, "
                      "CURRENT_VERSION() AS version"]
    elif args.command:
        statements = split_sql(args.command)
    elif args.sql_file:
        with open(args.sql_file, encoding="utf-8-sig") as fh:
            statements = split_sql(fh.read())
    else:
        ap.error("give a .sql file, -c, or --whoami")

    conn = connect(args.account, args.role, args.warehouse)
    failures = 0
    try:
        cur = conn.cursor()
        for i, stmt in enumerate(statements, 1):
            head = " ".join(stmt.split())[:90]
            print("\n[%d/%d] %s" % (i, len(statements), head), flush=True)
            try:
                cur.execute(stmt)
                show(cur)
            except Exception as exc:
                failures += 1
                print("   ERROR: %s" % str(exc).strip().splitlines()[0])
                if not args.continue_on_error:
                    raise
    finally:
        conn.close()

    if failures:
        print("\n%d of %d statements failed" % (failures, len(statements)))
        sys.exit(1)
    print("\n%d statements OK" % len(statements))


if __name__ == "__main__":
    main()

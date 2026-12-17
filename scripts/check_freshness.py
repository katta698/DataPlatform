#!/usr/bin/env python3
"""Fail when a vendor fact was never verified or has gone stale.

    python scripts/check_freshness.py
    python scripts/check_freshness.py --due 30     # also warn on due-soon
    python scripts/check_freshness.py --verify sf-trial-terms
    python scripts/check_freshness.py --self-test

Snowflake and Databricks rename things and move prices faster than this series
publishes. A capture date printed next to a figure is what you write INSTEAD of
preventing staleness, so the date lives here with a TTL and this check blocks.
"""
import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LEDGER = REPO / "vendor-facts.json"
REQUIRED = ("id", "platform", "claim", "source", "fetched", "ttl_days", "status")


def load(path=LEDGER):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def audit(facts, today=None, due_within=0):
    """Return (failures, warnings). A failure blocks a publish."""
    today = today or date.today()
    fails, warns = [], []
    seen = set()
    for f in facts:
        fid = f.get("id", "<no id>")
        missing = [k for k in REQUIRED if k not in f]
        if missing:
            fails.append("%s: missing keys %s" % (fid, ", ".join(missing)))
            continue
        if fid in seen:
            fails.append("%s: duplicate id" % fid)
        seen.add(fid)

        status = f["status"]
        fetched = f["fetched"]

        # A fact no published artefact cites cannot mislead a reader, so it
        # warns rather than blocks. A gate that is permanently red is a gate
        # that gets switched off, and then it catches nothing at all.
        used = bool(f.get("used_in"))
        report = fails if used else warns
        where = "used in %s" % ", ".join(f["used_in"]) if used else "unused"

        if status != "verified":
            report.append("%s (%s): status is %r -- read %s and verify it"
                          % (fid, where, status, f["source"]))
            continue
        if not fetched:
            fails.append("%s: verified but no fetched date" % fid)
            continue
        try:
            when = datetime.strptime(fetched, "%Y-%m-%d").date()
        except ValueError:
            fails.append("%s: fetched %r is not YYYY-MM-DD" % (fid, fetched))
            continue
        if when > today:
            fails.append("%s: fetched %s is in the future" % (fid, fetched))
            continue

        expires = when + timedelta(days=int(f["ttl_days"]))
        if expires < today:
            fails.append("%s: stale since %s (fetched %s, ttl %sd) -- re-read %s"
                         % (fid, expires, fetched, f["ttl_days"], f["source"]))
        elif due_within and expires <= today + timedelta(days=due_within):
            warns.append("%s: due %s" % (fid, expires))
    return fails, warns


def mark_verified(fact_id, path=LEDGER):
    data = load(path)
    for f in data["facts"]:
        if f.get("id") == fact_id:
            f["fetched"] = date.today().isoformat()
            f["status"] = "verified"
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            print("%s verified %s" % (fact_id, f["fetched"]))
            return 0
    print("no fact with id %r" % fact_id)
    return 1


CANARIES = [
    ("unverified fact", [{"id": "a", "platform": "p", "claim": "c",
                          "source": "s", "fetched": None, "ttl_days": 30,
                          "status": "unverified", "used_in": ["x.md"]}]),
    ("verified with no date", [{"id": "a", "platform": "p", "claim": "c",
                                "source": "s", "fetched": None, "ttl_days": 30,
                                "status": "verified", "used_in": ["x.md"]}]),
    ("stale fact", [{"id": "a", "platform": "p", "claim": "c", "source": "s",
                     "fetched": "2020-01-01", "ttl_days": 30,
                     "status": "verified", "used_in": ["x.md"]}]),
    ("future date", [{"id": "a", "platform": "p", "claim": "c", "source": "s",
                      "fetched": "2099-01-01", "ttl_days": 30,
                      "status": "verified", "used_in": ["x.md"]}]),
    ("malformed date", [{"id": "a", "platform": "p", "claim": "c", "source": "s",
                         "fetched": "January 2026", "ttl_days": 30,
                         "status": "verified", "used_in": ["x.md"]}]),
    ("missing key", [{"id": "a", "claim": "c"}]),
    ("duplicate id", [
        {"id": "a", "platform": "p", "claim": "c", "source": "s",
         "fetched": date.today().isoformat(), "ttl_days": 30, "status": "verified"},
        {"id": "a", "platform": "p", "claim": "c", "source": "s",
         "fetched": date.today().isoformat(), "ttl_days": 30, "status": "verified"},
    ]),
]


UNUSED_FACT = [{"id": "a", "platform": "p", "claim": "c", "source": "s",
                "fetched": None, "ttl_days": 30,
                "status": "unverified", "used_in": []}]


def self_test():
    ok = [{"id": "fresh", "platform": "snowflake", "claim": "c", "source": "s",
           "fetched": date.today().isoformat(), "ttl_days": 90,
           "status": "verified"}]
    fails, _ = audit(ok)
    if fails:
        print("FAIL  a fresh verified fact does not pass:")
        for f in fails:
            print("      " + f)
        return 1
    print("pass  fresh verified fact accepted")
    # An unused unverified fact must WARN, not block -- and must not
    # pass silently either, or the ledger rots unnoticed.
    fails, warns = audit(UNUSED_FACT)
    if fails or not warns:
        print("FAIL  unused unverified fact should warn, not block "
              "(fails=%d warns=%d)" % (len(fails), len(warns)))
        return 1
    print("pass  unused unverified fact warns without blocking")
    bad = 0
    for name, facts in CANARIES:
        fails, _ = audit(facts)
        if fails:
            print("pass  caught: " + name)
        else:
            print("FAIL  missed: " + name)
            bad += 1
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--due", type=int, default=14,
                    help="warn on facts expiring within N days")
    ap.add_argument("--verify", metavar="FACT_ID",
                    help="stamp a fact as verified today")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        sys.exit(self_test())
    if args.verify:
        sys.exit(mark_verified(args.verify))

    data = load()
    facts = data["facts"]
    fails, warns = audit(facts, due_within=args.due)

    for w in warns:
        print("note  " + w)
    for f in fails:
        print("FAIL  " + f)

    verified = sum(1 for f in facts if f.get("status") == "verified")
    print("\n%d of %d facts verified" % (verified, len(facts)))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

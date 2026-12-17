#!/usr/bin/env python3
"""Capture a Databricks screenshot through the attached capture Chrome.

    python scripts/shot.py <url> <out.png> [--wait-ms 9000] [--height 1100]

A thin wrapper over the AWS lab repo's capture.py, which already carries the
login-page guard, the not-found guard and the redaction machinery. This adds
the two things specific to this series:

  1. Redaction strings are loaded from .redact (gitignored, one per line) and
     the capture is REFUSED if that file is missing or empty. Databricks puts
     the signed-in email in table Owner columns and schema detail panes, and
     capture.py's own redactor only knows about AWS console identity -- so
     without this, every figure ships an email address.

  2. The capture Chrome must already be signed in to Databricks. Free Edition
     authenticates through Google, and Google refuses to sign in inside an
     automation-launched browser, so a real Chrome with a debugging port is
     the only route. See START_CHROME.md in the AWS lab repo.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REDACT_FILE = REPO / ".redact"
CAPTURE = Path(
    "/c/Projects/Engineering/AWS-Infrastructure-Projects/"
    "AWS-Platform-Engineering-Lab/scripts/screenshots/capture.py"
)
CAPTURE_WIN = Path(
    r"C:\Projects\Engineering\AWS-Infrastructure-Projects"
    r"\AWS-Platform-Engineering-Lab\scripts\screenshots\capture.py"
)


def redactions():
    if not REDACT_FILE.exists():
        sys.exit(
            "REFUSING TO CAPTURE: %s is missing.\n"
            "Put one sensitive string per line (email, account id, org id).\n"
            "It is gitignored. Without it every figure ships your email."
            % REDACT_FILE)
    values = [l.strip() for l in REDACT_FILE.read_text(encoding="utf-8-sig")
              .splitlines() if l.strip() and not l.startswith("#")]
    if not values:
        sys.exit("REFUSING TO CAPTURE: %s is empty." % REDACT_FILE)
    return values


def capture_script():
    for p in (CAPTURE_WIN, CAPTURE):
        if p.exists():
            return str(p)
    sys.exit("capture.py not found; expected at %s" % CAPTURE_WIN)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("output")
    ap.add_argument("--wait-ms", type=int, default=9000)
    ap.add_argument("--height", type=int, default=1100)
    ap.add_argument("--cdp", type=int, default=9222)
    ap.add_argument("--click-text", action="append", default=None)
    ap.add_argument("--scroll-to")
    args, passthrough = ap.parse_known_args()

    values = redactions()
    env = dict(os.environ)
    env["REDACT_EXTRA"] = ",".join(values)

    cmd = [sys.executable, capture_script(), args.url, args.output,
           "--cdp", str(args.cdp), "--wait-ms", str(args.wait_ms),
           "--height", str(args.height), "--allow-unresolved-account"]
    for t in args.click_text or []:
        cmd += ["--click-text", t]
    if args.scroll_to:
        cmd += ["--scroll-to", args.scroll_to]
    cmd += passthrough

    print("redacting %d string(s) from .redact" % len(values))
    sys.exit(subprocess.run(cmd, env=env).returncode)


if __name__ == "__main__":
    main()

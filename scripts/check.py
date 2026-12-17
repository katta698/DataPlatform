#!/usr/bin/env python3
"""Run every gate. One command, so the sequence cannot drift.

    python scripts/check.py
    python scripts/check.py --self-test   # prove each gate can still fail

Each gate runs its own self-test first. A gate that cannot fail is worse than
no gate, so a broken canary stops the run before any post is judged.
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

GATES = [
    ("lab post shape", "check_lab_shape.py"),
    ("vendor fact freshness", "check_freshness.py"),
]


def run(script, extra=()):
    return subprocess.run([sys.executable, str(HERE / script), *extra]).returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true",
                    help="run only the canaries")
    args = ap.parse_args()

    failed = []

    for name, script in GATES:
        print("=== %s: self-test ===" % name)
        if run(script, ["--self-test"]):
            print("\nABORT: %s cannot prove it still fails. Fix the gate "
                  "before trusting any result from it." % name)
            sys.exit(2)

    if args.self_test:
        print("\nall gates can still fail")
        return

    for name, script in GATES:
        print("\n=== %s ===" % name)
        if run(script):
            failed.append(name)

    print()
    if failed:
        print("BLOCKED by: " + ", ".join(failed))
        sys.exit(1)
    print("all gates green")


if __name__ == "__main__":
    main()

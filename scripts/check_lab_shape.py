#!/usr/bin/env python3
"""A lab BLOG.md must follow STANDARD.md.

    python scripts/check_lab_shape.py              # every lab
    python scripts/check_lab_shape.py 01           # one lab
    python scripts/check_lab_shape.py --self-test  # prove each rule can fail

Checks headings, not markup, so a post can be restyled without breaking.
Every rule carries a canary in --self-test: a rule that passes the case it was
written for is worse than no rule.
"""
import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LABS = REPO / "labs"

SECTIONS = [
    "Lab Overview",
    "Cloud Services and Concepts",
    "Architecture and Workflow",
    "Prerequisites",
    "Implementation",
    "Validation and Evidence",
    "Security and Cost",
    "Troubleshooting and Lessons",
    "Cleanup and Key Takeaways",
]

SERVICES_HEADER = ("service", "purpose here", "what it is")
VALIDATION_HEADER = ("test", "expected", "actual", "status")

WORDS_MIN, WORDS_MAX = 1200, 3000
WORDS_TARGET = (1500, 2500)
IMAGES_TARGET = (4, 7)
MAX_FENCE_LINES = 40
PLACEHOLDERS = ("tbd", "todo", "xxx", "fixme", "lorem ipsum")


def headings(text):
    return [m.group(1).strip() for m in re.finditer(r"^##\s+(.+?)\s*$", text, re.M)]


def body_without_fences(text):
    return re.sub(r"```.*?```", "", text, flags=re.S)


def section_body(text, name):
    """Text between this heading and the next one."""
    pat = re.compile(r"^##\s+" + re.escape(name) + r"\s*$(.*?)(?=^##\s|\Z)",
                     re.M | re.S)
    m = pat.search(text)
    return m.group(1) if m else ""


def table_header(block):
    """Column names of the first markdown table in block, lowercased."""
    for line in block.splitlines():
        line = line.strip()
        if line.startswith("|") and line.count("|") >= 3:
            cells = [c.strip().lower() for c in line.strip("|").split("|")]
            if any(cells):
                return tuple(cells)
    return ()


def table_rows(block):
    rows = []
    seen_header = False
    for line in block.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not seen_header:
            seen_header = True
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return rows


def check(text):
    """Return a list of failure strings. Empty means pass."""
    bad = []
    found = headings(text)

    present = [h for h in found if h in SECTIONS]
    missing = [s for s in SECTIONS if s not in found]
    if missing:
        bad.append("missing sections: " + ", ".join(missing))
    elif present != SECTIONS:
        bad.append("sections out of order: " + " -> ".join(present))

    svc = table_header(section_body(text, "Cloud Services and Concepts"))
    if svc != SERVICES_HEADER:
        bad.append("services table header is %s, must be %s"
                   % (list(svc) or "absent", list(SERVICES_HEADER)))

    val_block = section_body(text, "Validation and Evidence")
    val = table_header(val_block)
    if val[:4] != VALIDATION_HEADER:
        bad.append("validation table header is %s, must start %s"
                   % (list(val) or "absent", list(VALIDATION_HEADER)))
    else:
        rows = table_rows(val_block)
        if not rows:
            bad.append("validation table has no rows")
        for r in rows:
            joined = " ".join(r).lower()
            if any(p in joined for p in PLACEHOLDERS):
                bad.append("validation row still a placeholder: " + " | ".join(r))
            elif len(r) >= 3 and not r[2]:
                bad.append("validation row has no Actual: " + " | ".join(r))

    words = len(body_without_fences(text).split())
    if not (WORDS_MIN <= words <= WORDS_MAX):
        bad.append("word count %d outside hard bounds %d-%d"
                   % (words, WORDS_MIN, WORDS_MAX))

    for m in re.finditer(r"```.*?```", text, re.S):
        n = m.group(0).count("\n")
        if n > MAX_FENCE_LINES:
            bad.append("code block of %d lines exceeds %d -- link to the file"
                       % (n, MAX_FENCE_LINES))
            break

    if re.search(r"^\s*[\w./-]+\s+\|\s*\d+\s+lines\s*$", text, re.M):
        bad.append("repository tree with per-file line counts is forbidden")

    return bad


def advisories(text):
    out = []
    words = len(body_without_fences(text).split())
    if not (WORDS_TARGET[0] <= words <= WORDS_TARGET[1]):
        out.append("word count %d outside target %d-%d" % (words, WORDS_TARGET[0],
                                                           WORDS_TARGET[1]))
    imgs = len(re.findall(r"!\[", text))
    if not (IMAGES_TARGET[0] <= imgs <= IMAGES_TARGET[1]):
        out.append("%d images, target %d-%d" % (imgs, IMAGES_TARGET[0],
                                                IMAGES_TARGET[1]))
    return out


FILLER = " ".join(["word"] * 1400)


def good_post():
    rows = "\n".join("| T%d | expected %d | actual %d | Pass |" % (i, i, i)
                     for i in range(1, 4))
    parts = []
    for s in SECTIONS:
        parts.append("## " + s + "\n")
        if s == "Cloud Services and Concepts":
            parts.append("| Service | Purpose here | What it is |\n|---|---|---|\n"
                         "| Snowflake | runs the lab | a warehouse |\n")
        elif s == "Validation and Evidence":
            parts.append("| Test | Expected | Actual | Status |\n|---|---|---|---|\n"
                         + rows + "\n")
        else:
            parts.append("prose\n")
    return "\n".join(parts) + "\n" + FILLER + "\n" + ("![shot](a.png)\n" * 5)


CANARIES = [
    ("missing section", lambda t: t.replace("## Prerequisites", "## Setup")),
    ("reordered sections", lambda t: t.replace(
        "## Prerequisites", "## ZZZ").replace(
        "## Architecture and Workflow", "## Prerequisites").replace(
        "## ZZZ", "## Architecture and Workflow")),
    ("wrong services header", lambda t: t.replace("| Purpose here |",
                                                  "| Purpose in this lab |")),
    ("wrong validation header", lambda t: t.replace("| Test | Expected |",
                                                    "| Check | Wanted |")),
    ("placeholder in validation", lambda t: t.replace("actual 2", "TBD")),
    ("empty Actual", lambda t: t.replace("| actual 2 |", "|  |")),
    ("short post", lambda t: t.replace(FILLER, "word")),
    ("oversized code block", lambda t: t + "\n```\n" + "x\n" * 50 + "```\n"),
    ("file tree with line counts", lambda t: t + "\nmain.sql | 240 lines\n"),
]


def self_test():
    ok = good_post()
    fails = check(ok)
    if fails:
        print("FAIL  the known-good post does not pass:")
        for f in fails:
            print("      " + f)
        return 1
    print("pass  known-good post accepted")
    bad = 0
    for name, mutate in CANARIES:
        if check(mutate(ok)):
            print("pass  caught: " + name)
        else:
            print("FAIL  missed: " + name)
            bad += 1
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lab", nargs="?", help="lab number or slug prefix")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        sys.exit(self_test())

    posts = sorted(LABS.glob("[0-9]*/BLOG.md"))
    if args.lab:
        posts = [p for p in posts if p.parent.name.startswith(args.lab)]
    if not posts:
        print("no lab BLOG.md found under labs/ -- nothing to check")
        sys.exit(0)

    failed = 0
    for p in posts:
        text = p.read_text(encoding="utf-8")
        bad = check(text)
        for a in advisories(text):
            print("note  %s: %s" % (p.parent.name, a))
        if bad:
            failed += 1
            for b in bad:
                print("FAIL  %s: %s" % (p.parent.name, b))
        else:
            print("pass  %s" % p.parent.name)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

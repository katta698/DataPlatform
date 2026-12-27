#!/usr/bin/env python3
"""Compose the lab's architecture diagrams in Databricks' own visual language.

    python scripts/dbx_arch.py --lab 01-revenue-restatement

Databricks publishes no official architecture icon set -- brand.databricks.com
covers logo, colour and typography only -- so the icons come from a community
pack built out of Databricks' own SVGs, with every file's origin on
databricks.com recorded in _assets/dbx-icons/SOURCE.json.

Each icon is emitted as a nested <svg>, so the finished diagram is one
self-contained element with no external references and renders anywhere the
post does. Same approach as aws_arch.py in the AWS lab repo.
"""
import argparse
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ICONS = REPO / "_assets" / "dbx-icons"
BRAND = json.loads((ICONS / "SOURCE.json").read_text(encoding="utf-8"))["brand_colours"]

LAVA = BRAND["lava"]
NAVY = BRAND["navy900"]
NAVY7 = BRAND["navy700"]
GRAYTXT = BRAND["grayText"]
LINES = BRAND["grayLines"]
OATL = BRAND["oatLight"]
OATM = BRAND["oatMedium"]
WHITE = BRAND["white"]

FONT = ("font-family=\"DM Sans, Segoe UI, Helvetica Neue, Arial, sans-serif\"")


def icon(slug, x, y, size=40):
    """Nest an icon SVG at x,y. Every icon in the pack is a 48x48 viewBox."""
    raw = (ICONS / "svg" / (slug + ".svg")).read_text(encoding="utf-8")
    inner = re.sub(r"^.*?<svg[^>]*>", "", raw, count=1, flags=re.S)
    inner = re.sub(r"</svg>\s*$", "", inner, flags=re.S)
    inner = re.sub(r"<title>.*?</title>", "", inner, flags=re.S)
    return ('<svg x="%d" y="%d" width="%d" height="%d" viewBox="0 0 48 48">%s</svg>'
            % (x, y, size, size, inner))


def text(x, y, s, size=13, fill=NAVY, weight="400", anchor="start"):
    return ('<text x="%d" y="%d" %s font-size="%d" fill="%s" font-weight="%s" '
            'text-anchor="%s">%s</text>'
            % (x, y, FONT, size, fill, weight, anchor, esc(s)))


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def box(x, y, w, h, fill=WHITE, stroke=LINES, rx=8, dash=None, sw=1.5):
    d = ' stroke-dasharray="%s"' % dash if dash else ""
    return ('<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="%s" '
            'stroke="%s" stroke-width="%s"%s/>' % (x, y, w, h, rx, fill, stroke, sw, d))


def step(x, y, n):
    return ('<circle cx="%d" cy="%d" r="11" fill="%s"/>' % (x, y, LAVA)
            + '<text x="%d" y="%d" %s font-size="12" fill="#fff" font-weight="700" '
              'text-anchor="middle">%d</text>' % (x, y + 4, FONT, n))


def arrow(x1, y, x2):
    return ('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="2" '
            'marker-end="url(#a)"/>' % (x1, y, x2, y, NAVY7))


def defs():
    return ('<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" '
            'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M 0 0 L 10 5 L 0 10 z" fill="%s"/></marker></defs>' % NAVY7)


def node(x, y, slug, title, sub, w=150, h=96):
    out = [box(x, y, w, h, fill=WHITE)]
    out.append(icon(slug, x + w // 2 - 20, y + 12))
    out.append(text(x + w // 2, y + 70, title, 12, NAVY, "600", "middle"))
    out.append(text(x + w // 2, y + 86, sub, 10, GRAYTXT, "400", "middle"))
    return "".join(out)


def pipeline_diagram():
    W, H = 1080, 520
    s = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
         'viewBox="0 0 %d %d" role="img" aria-label="Lab pipeline">' % (W, H, W, H),
         defs(), '<rect width="%d" height="%d" fill="%s"/>' % (W, H, OATL)]

    # Databricks platform boundary
    s.append(box(24, 60, W - 48, 400, fill=WHITE, stroke=NAVY7, rx=14))
    s.append(icon("databricks", 40, 24, 30))
    s.append(text(78, 46, "Databricks Free Edition  ·  serverless SQL warehouse",
                  13, NAVY, "600"))

    # Unity Catalog boundary around the managed tables
    # The volume is a Unity Catalog object too; only the warehouse is outside.
    s.append(box(34, 96, 746, 310, fill=OATM, stroke=LINES, rx=12, dash="6 5"))
    s.append(icon("unity-catalog", 48, 104, 22))
    s.append(text(76, 120, "Unity Catalog  ·  workspace.lab", 11, GRAYTXT, "600"))

    y = 150
    s.append(node(48, y, "lakehouse-storage", "raw volume", "96 MB gzip CSV", 140))
    s.append(node(232, y, "delta-lake", "bronze_orders", "5,000,000 rows"))
    s.append(node(424, y, "delta-lake", "silver_orders", "MERGE target"))
    s.append(node(616, y, "delta-lake", "gold_daily_revenue", "732 days"))
    s.append(node(790, y, "sql-warehouse", "AI/BI + SQL", "what finance reads", 104))

    for x1, x2 in ((190, 230), (384, 422), (576, 614), (768, 788)):
        s.append(arrow(x1, y + 48, x2))

    for i, x in enumerate((118, 302, 494, 686, 842), start=1):
        s.append(step(x, y - 18, i))

    # The change feed enters the MERGE from below
    cy = y + 140
    s.append(node(232, cy, "delta-lake", "bronze_changes", "7 nightly batches"))
    s.append('<path d="M 382 %d L 499 %d L 499 %d" fill="none" stroke="%s" '
             'stroke-width="2" marker-end="url(#a)"/>'
             % (cy + 48, cy + 48, y + 102, NAVY7))
    s.append(text(392, cy + 38, "350,000 restatements", 10, GRAYTXT))

    s.append(text(24, H - 24,
                  "1 upload  ·  2 load as Delta  ·  3 MERGE nightly batch  "
                  "·  4 aggregate daily revenue  ·  5 report",
                  11, GRAYTXT))
    s.append(text(W - 24, H - 24, "Icons: official Databricks SVGs", 10, GRAYTXT,
                  "400", "end"))
    s.append("</svg>")
    return "".join(s)


def write_modes_diagram():
    """Copy-on-write vs merge-on-read, with the measured numbers on each side."""
    W, H = 1080, 460
    s = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
         'viewBox="0 0 %d %d" role="img" aria-label="Copy-on-write versus '
         'merge-on-read">' % (W, H, W, H),
         defs(), '<rect width="%d" height="%d" fill="%s"/>' % (W, H, OATL)]

    s.append(text(W // 2, 34, "One MERGE, 34,862 rows changed in a 5,000,000-row table",
                  16, NAVY, "700", "middle"))

    for i, (title, prop, cols) in enumerate((
            ("Copy-on-write", "delta.enableDeletionVectors = false",
             [("rows copied", "4,965,138", LAVA),
              ("bytes written", "57.0 MB", LAVA),
              ("bytes removed", "54.9 MB", LAVA)]),
            ("Merge-on-read", "delta.enableDeletionVectors = true  (default)",
             [("rows copied", "0", "#1B7F5A"),
              ("bytes written", "0.8 MB", "#1B7F5A"),
              ("bytes removed", "0 MB", "#1B7F5A")]))):
        x = 30 + i * 530
        s.append(box(x, 58, 500, 340, fill=WHITE, stroke=LINES, rx=12))
        s.append(text(x + 20, 88, title, 15, NAVY, "700"))
        s.append(text(x + 20, 108, prop, 11, GRAYTXT))

        # The data file, before and after
        s.append(text(x + 20, 142, "before", 10, GRAYTXT, "600"))
        s.append(box(x + 20, 150, 200, 70, fill=OATM, stroke=LINES, rx=6))
        s.append(text(x + 120, 180, "orders file", 11, NAVY, "600", "middle"))
        s.append(text(x + 120, 198, "5,000,000 rows", 10, GRAYTXT, "400", "middle"))

        s.append('<line x1="%d" y1="185" x2="%d" y2="185" stroke="%s" '
                 'stroke-width="2" marker-end="url(#a)"/>' % (x + 232, x + 268, NAVY7))

        s.append(text(x + 280, 142, "after", 10, GRAYTXT, "600"))
        if i == 0:
            s.append(box(x + 280, 150, 200, 70, fill="#FDECE9", stroke=LAVA, rx=6))
            s.append(text(x + 380, 176, "whole file rewritten", 11, LAVA, "700", "middle"))
            s.append(text(x + 380, 194, "4,965,138 untouched", 10, GRAYTXT, "400", "middle"))
            s.append(text(x + 380, 208, "rows copied across", 10, GRAYTXT, "400", "middle"))
        else:
            s.append(box(x + 280, 150, 200, 70, fill=OATM, stroke=LINES, rx=6, dash="4 4"))
            s.append(text(x + 380, 174, "original file untouched", 10, GRAYTXT,
                          "400", "middle"))
            s.append(box(x + 280, 228, 96, 46, fill="#E8F5EF", stroke="#1B7F5A", rx=6))
            s.append(text(x + 328, 248, "deletion", 10, "#1B7F5A", "700", "middle"))
            s.append(text(x + 328, 262, "vector", 10, "#1B7F5A", "700", "middle"))
            s.append(box(x + 386, 228, 94, 46, fill="#E8F5EF", stroke="#1B7F5A", rx=6))
            s.append(text(x + 433, 248, "new rows", 10, "#1B7F5A", "700", "middle"))
            s.append(text(x + 433, 262, "0.8 MB", 10, GRAYTXT, "400", "middle"))

        for j, (label, value, colour) in enumerate(cols):
            yy = 310 + j * 28
            s.append(text(x + 20, yy, label, 11, GRAYTXT))
            s.append(text(x + 480, yy, value, 13, colour, "700", "end"))

    s.append(text(24, H - 20,
                  "Measured on Databricks Free Edition, serverless SQL warehouse. "
                  "Source: DESCRIBE HISTORY operationMetrics.", 10, GRAYTXT))
    s.append("</svg>")
    return "".join(s)


def read_cost_diagram():
    """What a reader pays while deletion vectors are live.

    Only the two post-MERGE states are compared. The pre-correction read is a
    footnote, not a column: the MERGE added rows, so it is not the same query
    over the same data and putting it alongside would invite a wrong subtraction.
    """
    W, H = 1080, 440
    GREEN = "#1B7F5A"
    s = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
         'viewBox="0 0 %d %d" role="img" aria-label="Read cost with and '
         'without live deletion vectors">' % (W, H, W, H),
         defs(), '<rect width="%d" height="%d" fill="%s"/>' % (W, H, OATL)]
    s.append(text(W // 2, 36, "The same read, 4,615,120 rows, three times each",
                  16, NAVY, "700", "middle"))
    s.append(text(W // 2, 58, "identical data -- only the deletion vectors differ",
                  11, GRAYTXT, "400", "middle"))

    panels = (("Deletion vectors live", "straight after the MERGE",
               "20,062,665", "269 ms", LAVA),
              ("After REORG APPLY (PURGE)", "dead rows materialised away",
               "19,150,620", "258 ms", GREEN))
    for i, (title, sub, byts, ms, colour) in enumerate(panels):
        x = 40 + i * 420
        s.append(box(x, 86, 390, 210, fill=WHITE, stroke=LINES, rx=12))
        s.append(text(x + 20, 116, title, 14, NAVY, "700"))
        s.append(text(x + 20, 136, sub, 11, GRAYTXT))
        s.append(text(x + 20, 184, "bytes read", 11, GRAYTXT))
        s.append(text(x + 370, 186, byts, 18, colour, "700", "end"))
        s.append(text(x + 20, 228, "execution, mean of 3 (warm, IO-cached)", 11, GRAYTXT))
        s.append(text(x + 370, 230, ms, 18, colour, "700", "end"))
        s.append(text(x + 20, 268, "2 files", 11, GRAYTXT))

    s.append(box(340, 316, 400, 70, fill=OATM, stroke=LINES, rx=8))
    s.append(text(540, 340, "the reader reads 912,045 more bytes", 13, NAVY,
                  "700", "middle"))
    s.append(text(540, 358, "4.8% more than the purged table read", 12, GRAYTXT,
                  "400", "middle"))
    s.append(text(540, 376, "+4.1% time -- 3 warm cached reads, preliminary", 11,
                  GRAYTXT, "400", "middle"))

    s.append(text(40, H - 18,
                  "Before any correction the same query read 19,448,342 bytes "
                  "over 4,600,147 rows from 1 file. Not a comparison: the MERGE "
                  "added rows.", 10, GRAYTXT))
    s.append("</svg>")
    return "".join(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab", required=True)
    args = ap.parse_args()
    out = REPO / "labs" / args.lab / "docs" / "blog" / "diagrams"
    out.mkdir(parents=True, exist_ok=True)
    built = {"01-revenue-restatement": (("01-pipeline", pipeline_diagram),
                                       ("02-write-modes", write_modes_diagram)),
             "02-deletion-vector-reads": (("01-read-cost", read_cost_diagram),)}
    for name, fn in built.get(args.lab, ()):
        svg = fn()
        p = out / (name + ".svg")
        p.write_text(svg, encoding="utf-8")
        print("wrote %s  (%d bytes)" % (p.relative_to(REPO), len(svg)))


if __name__ == "__main__":
    main()

# Lab 01 figure plan

**Declared after capture, not before.** In the AWS series this file is written
while nothing is deployed, and `check_figures_before_destroy.py` refuses
teardown until every slot is captured or retired in `UNUSED.txt` with a
reason. This lab was captured first and the plan written afterwards, which
is the wrong order and is recorded rather than hidden. Lab 02 declares first.

Annotated figures carry a `.marks.json` with one legend line per badge, and
the post's caption names every badge number.

| # | File | Section | Shows | Source | Annotated |
|---|---|---|---|---|---|
| 01 | `01-catalog-lab-schema.png` | Implementation | The schema, the bronze tables and the raw volume after loading | Console | 3 badges |
| 02 | `02-bronze-orders-table.png` | Cleanup | 5,000,000 rows in 52 MiB across 2 files — why amplification bites at this size | Console | no |
| 03 | `03-delta-history.png` | Validation | Seven numbered MERGE versions; history is addressable | Console | 2 badges |
| 04 | `04-lineage.png` | Validation | Lineage nobody declared, derived from the SQL | Console | 3 badges |
| D1 | `diagrams/01-pipeline.svg` | Architecture | The implemented pipeline, Unity Catalog boundary, 5 numbered steps | Built | numbered steps |
| D2 | `diagrams/02-write-modes.svg` | Validation | Copy-on-write vs merge-on-read with the measured numbers | Built | labelled |

## Notes

- **02 is deliberately unannotated.** Its whole content is one line — "52MiB,
  2 files" — and a badge pointing at a two-word fact adds nothing.

- **No cost figure.** The AWS series reserves a slot for the bill, captured
  about a day after teardown. There is no equivalent here: Free Edition has no
  billing and `system.billing.usage` returns zero rows. The slot is not
  retired for convenience, it does not exist.

- **No teardown figure.** Nothing persists to photograph being gone. The
  equivalent evidence is `verify_idle.py` exiting zero, which is text, not a
  screenshot.

- **04 needed three clicks to reach**, dismissing an onboarding tooltip that
  covered the table on the first capture. The first attempt is not kept; the
  tooltip was a defect in the capture, not in the subject.

- **01 and 03 were recaptured** after the first versions leaked identity the
  AWS redaction rules do not know about — Databricks prints the signed-in
  email in Owner columns and the numeric user id in history. Both are now in
  `.redact`, and `shot.py` refuses to capture without it.

## Retired slots

None. See `UNUSED.txt` if that changes.

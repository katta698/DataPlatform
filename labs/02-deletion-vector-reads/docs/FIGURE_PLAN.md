# Lab 02 figure plan

Declared after the benchmark ran but before the post was written. Lab 01
declared its plan after the fact entirely; this one is closer to the AWS
series, where the plan precedes deployment. Lab 03 declares first.

Annotated figures carry a `.marks.json` with one legend line per badge, and
the post's caption names every badge number.

| # | File | Section | Shows | Source | Annotated |
|---|---|---|---|---|---|
| 01 | `02-delta-history.png` | Validation | MERGE, the OPTIMIZE that did nothing, the REORG that purged, and `OPTIMIZE Auto` running unprompted | Console | 3 badges |
| D1 | `diagrams/01-read-cost.svg` | Validation | Bytes and time for the same read with deletion vectors live and after purge | Built | labelled |

D1 was relabelled during the post-publication audit: the execution times are
marked as warm, IO-cached and preliminary, and the summary box leads with bytes
rather than treating the two figures as equally solid.

## Notes

- **Three figures were planned; two shipped.** Below the 4-7 the standard
  suggests. Padding a focused lab with screenshots that restate the table is
  worse than being short, and the suggestion is a target rather than a rule.

- **The Query History capture was retired**, reason recorded in
  `screenshots/UNUSED.txt`. Its Duration column is wall-clock including queue
  time, 3-4 seconds against the 250-270 ms this lab measures, and the list
  carries no bytes-read column. The figure would have contradicted the table
  it was meant to support.

- **No cost figure and no teardown figure**, same as lab 01. Free Edition has
  no billing, and nothing persists to photograph being gone.

- **01 took three recaptures.** The Predictive Optimization service principal
  appears in the history rows, and its user id, its GUID username and then the
  tail of that GUID each survived a redaction pass in turn. All are now in
  `.redact`. The underlying weakness is that redaction is a list of literal
  strings, so a new identifier is invisible until it appears in a figure and
  someone notices.

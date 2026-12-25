# Lab 02 briefing — What deletion vectors cost the reader

**Status:** awaiting sign-off. Nothing deployed.
**Platform:** Databricks Free Edition · serverless SQL warehouse · `workspace.lab`

## 1. The business problem

Lab 01 showed that deletion vectors make a correction job dramatically cheaper
to write: 0 untouched rows copied instead of 4,965,138. It also said, in as
many words, that it had not measured the other half.

Merge-on-read does not delete work. It moves it. The old row versions stay in
the data file, marked dead in a bitmap, and every reader from that moment
until compaction has to apply that bitmap. Somebody pays, and in a reporting
system the somebody is the analyst waiting for a dashboard.

**The ask:** measure the read, not the write. Does a table carrying live
deletion vectors cost more to query than the same table after compaction, and
by how much?

## 2. Why this is worth measuring rather than reasoning about

The trade is usually stated as a principle and left there. The useful question
is the magnitude: if the read penalty is a rounding error, deletion vectors
are free and the default is simply correct. If it is large, a reporting table
needs compaction on a schedule rather than whenever the platform decides.

Lab 01 also found that Databricks runs `OPTIMIZE` unprompted. That makes the
window in which deletion vectors are observable short, and it is the main risk
to this lab.

## 3. The questions

| Question | What it shows |
|---|---|
| Read cost before any correction | The baseline the other two are judged against |
| Read cost with deletion vectors live | What a reader pays between a MERGE and compaction |
| Read cost after OPTIMIZE | Whether compaction returns it to baseline |
| Files and bytes read, not just duration | Whether any difference is work or noise |

## 4. Workflow

1. Build a fresh table from `bronze_orders` with deletion vectors enabled.
2. Run the measurement query. Record `read_bytes`, `read_files`, `read_rows`
   and `execution_duration_ms` from `system.query.history`.
3. Apply one nightly change batch with `MERGE`, creating deletion vectors.
4. Re-run the identical query. Record the same metrics.
5. Run `OPTIMIZE` explicitly.
6. Re-run the identical query a third time. Record again.
7. Repeat each measurement so a cold first read is not mistaken for a result.

## 5. How we guarantee it costs nothing

Free Edition has no billing attached. `system.billing.usage` exists and
returns zero rows, confirmed in lab 01, so no cost figure is claimed here
either.

## 6. What this lab will not show

**Scale.** The table is 52 MB in a small number of files. A read penalty that
is invisible here may matter on a table of thousands of files, and the reverse
is not true: if it is visible here it is real.

**Concurrency.** One reader at a time.

**Cache effects beyond the obvious.** Databricks caches results and warms
local disk. The design repeats each measurement and defeats the result cache,
but a warm-cache number is not a cold-start number and both will be reported.

## 7. Risks

- **Predictive optimization compacts the deletion vectors before they can be
  measured.** Lab 01 observed it running unprompted. The measurement after the
  MERGE must happen immediately, and the Delta history must be checked for an
  OPTIMIZE that arrived mid-experiment.
- **The result cache returns the first answer three times**, which would show
  identical metrics and look like "no difference". Each query must be made
  textually unique.
- **The effect may be too small to measure at this size.** That is a
  legitimate result and will be reported as one rather than inflated.

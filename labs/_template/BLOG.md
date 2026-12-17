# <Descriptive technical title>

> <Subtitle: the one finding this lab produced, in a sentence.>

<!--
Nine sections below, exact headings, exact order. STANDARD.md is the contract;
scripts/check_lab_shape.py blocks a push that breaks it.

1,500-2,500 words. 4-7 images. No full SQL files, no terminal dumps, no
repository trees with per-file line counts -- link to the file.

Every number in Validation and Evidence comes from evidence/*.json via
    python scripts/collect_evidence.py --render labs/NN-slug/evidence/*.json
Do not type a measurement in by hand.

Every vendor fact must have a verified entry in vendor-facts.json.
-->

## Lab Overview

Problem, objective, expected outcome, and how it was built. A reader should
know what this is for within a minute.

## Cloud Services and Concepts

| Service | Purpose here | What it is |
|---|---|---|
| | | |

One to three paragraphs on the concepts the findings depend on. Not vendor
marketing copy, and not a definition the reader has to already know.

## Architecture and Workflow

One diagram of what was actually built. Four to seven numbered steps matching
the diagram. Important design decisions, with alternatives and trade-offs.

## Prerequisites

Accounts, roles, tools and versions, config assumptions, quotas. Only what is
actually needed. Make cross-lab dependencies explicit.

## Implementation

Final working implementation, in run order. Per major step: what, why, the
action, how it was validated. Concise copyable snippets only.

## Validation and Evidence

Separate *created* from *works*. Real measurements only, rendered from
`evidence/`.

| Test | Expected | Actual | Status |
|---|---|---|---|
| | | | |

At least one negative test: the control refusing what it should refuse. A
successful run does not prove the solution works.

Say what each result proves, and what the measurement could not see.

## Security and Cost

Access model, secrets handling, network exposure, accepted trade-offs.

Costs: what is billable, the estimate and its assumptions, and the measured
figure if there is one. Label an estimate as an estimate. On a free tier the
honest answer is often "$0 measured" plus a clearly-marked paid-equivalent
calculation.

## Troubleshooting and Lessons

Problem → Root Cause → Resolution → Lesson. Not a chronological diary of every
failed attempt.

## Cleanup and Key Takeaways

What was removed, how removal was verified (`python scripts/verify_idle.py`),
what was kept and why, and any remaining billing risk.

Three to five takeaways. Then the repo link and official references.

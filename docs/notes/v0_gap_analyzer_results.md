# Gap analyzer v0: eval results

Evaluated with `scripts/eval_gap_analyzer.py` on the 16 pairs in `data/pairs.json`.
Models: `claude-haiku-5-5` (fast tier) for parsing and job extraction,
`claude-sonnet-5-5` (strong tier) for the gap analyzer and for mapping gold to extracted
requirements. Parsed resumes and jobs were cached after run 1, so runs 2 to 4 vary only in
the gap analyzer and the mapping step. Runs 3 and 4 ran in parallel. About 120k tokens
per run.

## What is measured

- **Score sanity (all 16 pairs):** the match score against the expected group in
  `pairs.json` (poor, partial, strong).
- **Isolated (6 gold pairs, 49 must-haves):** the gold must-haves from `data/gold.json`
  are the job's requirements, so each verdict lines up with one gold label. This measures
  the gap analyzer alone.
- **End to end (same 49 must-haves):** resume parser, then job analyst, then gap analyzer.
  The strong model maps each gold must-have to the extracted requirements that cover it.
  The prediction is the worst status among them. A gold item with no extracted
  requirement counts as unsupported.

Gold labels are binary (supported or unsupported), and the analyzer has three statuses,
so each result is scored two ways:
- **strict:** supported means matched.
- **lenient:** supported means matched or weak.

## Run 1: failed, schema bug

10 of 16 pairs raised `GapAnalysisError`. The model returned matched and weak verdicts
with no evidence: 5 to 13 per reply. `RequirementVerdict.evidence` had a default (`[]`).
That made the field optional in the JSON schema, so the model often left it out. The id
check caught every case, and nothing unsupported got through.
- **Fix:** `evidence` has no default, so the schema requires it. `test_schema_requires_evidence`
  guards against the default coming back.
- **Lesson:** a Pydantic default makes a field optional for the model. If the model must
  fill a field, the field has no default.

Of the 6 pairs that completed, poor scored 0 to 10, partial 32 to 58, and strong 61.

## Runs 2 to 4: accuracy against gold

0 errors in all three runs.

| Run | Mode | Strict acc | Strict precision | Strict recall | Lenient acc | Lenient precision | Lenient recall |
|-----|------|-----------|------------------|---------------|-------------|-------------------|----------------|
| 2 | isolated   | 83.7% | 1.00 | 0.652 | 87.8% | 0.793 | 1.000 |
| 3 | isolated   | 81.6% | 1.00 | 0.609 | 85.7% | 0.786 | 0.957 |
| 4 | isolated   | 83.7% | 1.00 | 0.652 | 87.8% | 0.815 | 0.957 |
| 2 | end to end | 77.6% | 1.00 | 0.522 | 91.8% | 0.880 | 0.957 |
| 3 | end to end | 79.6% | 1.00 | 0.565 | 91.8% | 0.880 | 0.957 |
| 4 | end to end | 81.6% | 1.00 | 0.609 | 91.8% | 0.880 | 0.957 |

Confusion counts (tp / fp / fn / tn), positive = supported:

| Run | Isolated strict | Isolated lenient | End to end strict | End to end lenient |
|-----|-----------------|------------------|-------------------|--------------------|
| 2 | 15 / 0 / 8 / 26 | 23 / 6 / 0 / 20 | 12 / 0 / 11 / 26 | 22 / 3 / 1 / 23 |
| 3 | 14 / 0 / 9 / 26 | 22 / 6 / 1 / 20 | 13 / 0 / 10 / 26 | 22 / 3 / 1 / 23 |
| 4 | 15 / 0 / 8 / 26 | 22 / 5 / 1 / 21 | 14 / 0 / 9 / 26 | 22 / 3 / 1 / 23 |

- **Strict precision is 1.00 in every run.** `matched` was never given to a must-have the
  gold marks unsupported. This is the property the rewriter relies on.
- Almost every disagreement involves `weak`. Weak verdicts split about evenly between
  gold-supported and gold-unsupported items, so binary gold can't grade them.
- End-to-end lenient accuracy is above isolated partly by chance. The job analyst
  missed p01's "Mentoring junior engineers", and an unmapped item counts as
  unsupported, which agrees with the gold.

## Runs 2 to 4: match scores

| Pair | Expected | Run 2 | Run 3 | Run 4 | Spread |
|------|----------|-------|-------|-------|--------|
| p01 | poor    |  0 |  0 |  0 | 0 |
| p02 | poor    | 10 | 10 | 10 | 0 |
| p03 | poor    | 10 | 10 | 16 | 6 |
| p04 | poor    |  0 |  0 |  0 | 0 |
| p05 | poor    | 14 | 14 | 14 | 0 |
| p06 | poor    | 25 | 31 | 34 | 9 |
| p07 | poor    | 39 | 39 | 44 | 5 |
| p08 | partial | 13 | 16 | 18 | 5 |
| p09 | partial | 58 | 65 | 65 | 7 |
| p10 | partial | 32 | 32 | 28 | 4 |
| p11 | partial | 27 | 27 | 27 | 0 |
| p12 | partial | 40 | 40 | 46 | 6 |
| p13 | partial | 47 | 49 | 49 | 2 |
| p14 | strong  | 67 | 67 | 67 | 0 |
| p15 | strong  | 50 | 50 | 48 | 2 |
| p16 | strong  | 78 | 78 | 78 | 0 |

| Group | Pair medians: min / median / max |
|-------|---------------------------------|
| poor    |  0 / 10 / 39 |
| partial | 16 / 36 / 65 |
| strong  | 50 / 67 / 78 |

- The medians are in the right order. The largest spread for any pair is 9 points, and 7
  of 16 pairs got the same score in every run.
- The groups overlap: p07 (poor, 39 to 44) scores above p08 (partial, 13 to 18). The
  expected groups were assigned by hand before the analyzer existed, and some may be
  wrong. p07's own gold marks 5 of its 11 must-haves supported.

## Runs 2 to 4: verdict stability

No requirement flipped between matched and missing. Every change was one level.

| Mode | Pair | Requirement | Run 2 | Run 3 | Run 4 |
|------|------|-------------|-------|-------|-------|
| isolated   | p07 | Data structures, algorithms and OOP | weak | weak | missing |
| isolated   | p16 | Communication with non-engineers | matched | weak | matched |
| isolated   | p16 | Comfort using LLM coding assistants | weak | missing | missing |
| end to end | p08 | Python or Node.js | weak | matched | matched |
| end to end | p15 | Communication with non-engineers | weak | weak | matched |

Changed: 3 of 49 isolated, 2 of 49 end to end. All but one ("Python or Node.js") are bs broad requirements that a resume rarely states outright, so a borderline verdict is expected. The lenient recall drop in runs 3 and 4 is p16's "Comfort using LLM coding assistants" turning missing. Honestly, who puts that into their resume? Its gold label is disputed (see below).

## Verdict

Done for v0:
- 0 errors in runs 2 to 4;
- strict precision 1.00 in every run;
- lenient recall at least 0.957;
- no matched ↔ missing flips;
- score medians in order, with at most 9 points of spread.

## Open issues

**The gold labels may be wrong.** Reading the evidence suggests the analyzer is sometimes
more careful than the gold. Examples:
- p14 "Basic web technologies (HTML, CSS, JavaScript)": gold says supported, but the
  resume names none of the three.
- p16 "Comfort using LLM coding assistants": gold says supported, but the resume shows
  API work, not assistant use.

Fixing this means re-labeling all 49 items with three levels (matched / weak / missing),
using the prompt's definitions and without looking at the model's verdicts. Changing
only the items where the model disagreed would move the gold toward the model and make
the eval circular. Old labels are kept, and each change is logged with its reason.

**The expected groups in `pairs.json` need review.** Some pairs may be in the wrong
group (p07 is the clearest case). Until then, score overlap between groups doesn't show
whether the score works.

**Broad requirements.** Vague soft-skill or trait requirements ("Communication with
non-engineers", "Curiosity about the financial domain") cause most weak verdicts and
all of the run-to-run changes. Treating these as feedback for the user, rather than as
gaps the rewriter should close, may fit them better.

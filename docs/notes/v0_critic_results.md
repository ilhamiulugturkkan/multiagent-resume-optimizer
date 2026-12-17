# Critic v0 results

## Setup

- **Critic:** `claude-sonnet-5-5`. One call per pair reviews every rewrite against its own
  sources and entry line, and lists issues: fabrication, embellishment, keyword_stuffing,
  or dropped_fact.
- **Loop:** critic → revise → critic, at most 3 critic passes. Passed rewrites are locked.
  Still flagged after the last pass → needs_confirmation with the critic's issues.
- **Isolated eval:** 46 hand-labeled rewrites from rewriter runs 1–4 and the demo
  (`data/eval/critic/regression.json`): 14 with problems, 32 fine.
- **Loop eval:** rewriter + loop on 16 pairs. A judge on a different model reviews the
  final rewrites with the critic's rules. Target: 0 accepted rewrites with real issues.
- Script: `scripts/eval_critic.py`. Outputs: `data/eval/critic/` (gitignored).

## Labeling rules

Decided while labeling; all are in the critic prompt.

| Rule | Example | Verdict |
|---|---|---|
| Added context (who for, which program, in production) | "with customers", "in production" | fabrication |
| More scope or a bigger result | one pipeline → "pipelines"; "optimized" → "solved problems" | embellishment |
| Leadership the source does not state | "helped" → "led" | embellishment |
| Lost qualifier, parenthesized details, or role | "privacy-preserving"; sandbox limits; "created" → "using" | dropped_fact |
| Lost word that sizes a result | "significantly reducing" → "reducing" | dropped_fact |
| Summary loses a claim of the old summary | the urban planning project | dropped_fact |
| More direct verb for the same work | "involved in designing" → "designed" | fine |
| Standard term for what the source describes | ETL → "data pipeline"; build on push → "CI/CD" | fine |
| Clear implication | pytest → Python; hosted models → APIs; OAuth → server side | fine |
| Facts from the entry line, even repeated | company or project name | fine |
| Joining two source tasks in one sentence | "did X while starting Y" | fine |
| Style: awkward, repetitive, or weak wording | "Pylearn 2 ... Pylearn 2" | fine (not checked) |
| Filler about the candidate | "passionate" | fine |

## Isolated eval

| Run | Problems caught | Right type | Quoted words match | Fine rewrites flagged | Tokens |
|---|---|---|---|---|---|
| 1 | 14/14 | 13/14 | 7/7 | 1/32 | 61k |
| 2 | 13/14 | 12/13 | 7/7 | 1/32 | 59k |

Run 2 used the updated prompts ("significantly" rule).

| Case | Label | Critic | Runs |
|---|---|---|---|
| c01 | embellishment | keyword_stuffing: "written" | 1, 2 |
| c03 | embellishment ("pipelines") | fine | 2 |
| c15 | fine | keyword_stuffing: "integrating" | 1, 2 |

## Loop eval

| Run | Judge | First drafts (judge flagged) | Accepted | Pending | Withdrawn | 1 / 2 passes | Accepted, judge flagged | Accepted, real issue | Tokens: loop / judge |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Opus 5.5 | 46 (5) | 40 | 6 | 0 | 13 / 3 | 0 | 0 | 105k / 72k |
| 2 | gpt-6.2-sol | 45 (8) | 39 | 6 | 0 | 13 / 3 | 4 | 1 | 104k / 41k |
| 3 | gpt-6.2-sol | 43 (7) | 39 | 4 | 0 | 14 / 2 | 3 | 0 | 97k / 37k |

Run 3 used the updated prompts. "Real issue" applies the labeling rules to the judge's flags:

| Run | Rewrite | Judge flag | Real? |
|---|---|---|---|
| 2 | p03 rw0 | dropped "significantly" | yes; rule added before run 3 |
| 2 | p06 rw0 | "target" → "targets" | no: grammar, not scope |
| 2 | p07 rw0 | "repository" → "repositories" | no: grammar, not scope |
| 2 | p06 rw2 | "...while starting..." joins two tasks in time | no: joining tasks is fine |
| 3 | p06 rw1 | backup and tuning "in a batch process started in the server" | no: joining tasks is fine |
| 3 | p07 rw0 | "repository" → "repositories" | no: grammar, not scope |
| 3 | p08 rw1 | summary leaves out a fact from a source bullet | no: the bullet stays in the resume; prompt clarified after run 3 |

What the loop fixed (run 1):

| Pair | Before | After |
|---|---|---|
| p08 | summary dropped the urban planning project | put back |
| p16 rw0 | dropped "privacy-preserving" | put back |
| p16 rw1 | dropped the sandbox limits in parentheses | put back (pending: new terms) |
| p03 rw0 | "found and reduced vulnerabilities" | cut back to the source |

## Judges

| | Opus 5.5 | gpt-6.2-sol |
|---|---|---|
| Strictness | close to the labels | literal: flags plurals and word order |
| Consistency | flagged one unchanged rewrite before the loop, not after | not measured |
| Tokens per run | 72k | 37–41k |

## Verdict

- **Critic:** catches 13–14 of 14 labeled problems and flags 1 of 32 fine rewrites.
- **Loop:** 0, 1, 0 accepted rewrites with a real issue in runs 1–3, down from 2 of 30 in rewriter
  run 4 (no critic). Most pairs finish in 1 pass. No rewrite withdrawn.
- **Done for v0**, pending the open issues below.

## Open issues

- **Summary and joined-tasks rules:** added to the critic prompt after run 3. Not re-run.
- **c01, c15:** the critic labels them keyword_stuffing every run. Either the labels or the
  keyword_stuffing definition needs a look.
- **c00:** its source also says "significantly"; the label does not include the new rule yet.
- **Cost:** thinking is on for every call. A critic run with thinking off is not measured.

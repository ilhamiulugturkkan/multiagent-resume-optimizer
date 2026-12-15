# Rewriter v0: eval results

Evaluated with `scripts/eval_rewriter.py` on the 16 pairs in `data/pairs.json`, starting
from the cached parsed resumes, jobs, and gap reports of gap analyzer eval run 4. Models:
`claude-sonnet-5-5` (strong tier) for the rewriter, the judge, and the gap analyzer
reruns. About 140k to 165k tokens per run.

## What is measured

- **Sorting:** each draft rewrite is accepted, held for confirmation (it adds numbers,
  job terms, or words of its target requirement that its sources lack), or dropped (a
  structural rule is broken).
- **Faithfulness:** a strong-model judge compares each accepted and pending rewrite with
  its source bullets and gives one verdict:
  - faithful;
  - embellished: no new fact, but it claims more than the sources;
  - fabricated: it states a fact the sources lack.

  The target is **zero non-faithful accepted rewrites**.
- **Score:** the gap analyzer runs again on the rewritten resume.

## Runs

| Run | Change before the run | Accepted | Faithful | Embellished | Fabricated | Pending | Dropped |
|-----|-----------------------|----------|----------|-------------|------------|---------|---------|
| 1 | first prompt | 39 | 30 (77%) | 4 | 5 | 5 | 11 |
| 2 | prompt: no added context, keep level of claim; judge sees entry line | 38 | 35 (92%) | 2 | 1 | 3 | 14 |
| 3 | code: target-word check | 36 | 35 (97%) | 0 | 1 | 7 | 9 |
| 4 | prompt: keep product names; score: weighted pool | 30 | 28 (93%) | 1 | 1 | 5 | 12 |

Judge verdicts on pending rewrites:

| Run | Faithful | Embellished | Fabricated |
|-----|----------|-------------|------------|
| 1 | 1 | 2 | 2 |
| 2 | 3 | 0 | 0 |
| 3 | 4 | 1 | 2 |
| 4 | 3 | 0 | 2 |

Dropped drafts: all but one were the model returning a bullet unchanged, which is harmless.
The exception was one draft that targeted a requirement none of its sources was cited for
(runs 2 to 4). No draft broke the id, entry, or summary rules.

## Run 1: small additions the checks can't see

5 accepted rewrites were judged fabricated and 4 embellished. Two "fabrications" were
facts from the entry line, which the judge did not see:
- "at Deex Finance": the employer;
- "Ethereum-based ConanSwap": the project description.

The real ones added context or raised the claim:

| Pair | Source | Rewrite added |
|------|--------|---------------|
| p06 | "Hands on experience in ETL tool … Financial Reporting (SAFR)" | "for financial processing" |
| p07 | "Participated in architectural discussions" | "with customers" |
| p15 | "Developed software that helped customers simulate loans" | "in production" |
| p16 | ZK proofs "generated client-side" | "spanning client and server" |
| p08 | "experimented in using TensorFlow" (summary) | "experienced in using" |
| p03 | "Optimized throughput by 40%" | "Solved performance problems" |

None of these words are numbers or job vocabulary, so the text checks passed them.
- **Fix (run 2):** prompt rules against added context (who for, where it ran, what for,
  how built) and against raising the level of a claim ("experimented" is not
  "experienced", "optimized" is not "solved"). The judge now sees the entry line, so true
  facts from it count as stated.

## Run 2: the model borrows the requirement's wording

3 accepted rewrites were unfaithful. Each one used words from its own target requirement:

| Pair | Target requirement | Source | Rewrite |
|------|--------------------|--------|---------|
| p05 | "**Open-source** AI framework experience" | "contributor to Machine Learning project on GitHub" | "the **open-source** … project" |
| p06 | "**Building** asynchronous or data **pipelines**" | extracted, transformed, loaded data | "**Built a data pipeline** that …" |
| p16 | "Third-party API **integration** experience" | "runs probes against 5 Claude and GPT models" | "pipeline **integrating** 5 … models" |

The vocabulary check missed them because it matches whole terms exactly. "Open-source AI
framework experience" stays one phrase, and "data pipelines" didn't match the singular.
- **Fix (run 3):** `target_words`. For each target, it takes the requirement's words minus
  filler ("experience", "strong", "years"), applies light stemming (integrating and
  integration both become "integrat"), and flags any of them that the rewrite adds and
  the sources lack. The rewrite then goes to confirmation.

## Run 3: the check catches them

All three run 2 cases were held for confirmation. The one accepted fabrication left was
p06's SAFR bullet again ("on a financial processing program"): the model reads a purpose
into the tool's name. Four honest rewrites were held too ("Docker", "CI/CD" twice,
"Ethereum"); that is the price of the check.

**p16's score fell from 78 to 58 after rewriting.** Two causes:
- **Noise, amplified by the score.** Rerunning the gap analyzer gave 78 and 76 for the
  original resume, and 58 and 76 for the rewritten one. p16 has only 2 hard must-haves,
  so one matched-to-weak flip cost 20 points under the old 80/20 split.
- **The rewrites removed facts.** Both dropped a product name ("FigoProject",
  "PulsarLogin") and did nothing for their targets. Cause: run 2's rule "do not repeat
  the company, title, or project name from the entry line". The judge called them
  faithful, since nothing was added.

Fixes for run 4:
- **Prompt:** "Do not add the company or project name from the entry line … keep every
  name, tool, number, and result the source states, product names included."
- **Score** (`compute_match_score`): all hard requirements share one weighted pool,
  must-haves weight 2 and nice-to-haves 1. This replaces the fixed 80/20 split. For p16,
  one flip now costs 11 points instead of 20. Soft requirements still don't count.
- **Eval:** the score is reported for accepted rewrites alone, and for accepted plus
  pending (as if the user confirmed everything). The before score is recomputed with the
  current formula.

## Run 4

Product names are kept. 2 accepted rewrites were not faithful:
- p07, embellished: "Involved in designing and implementing" became "Designed and
  implemented". This is a verb upgrade the prompt forbids.
- p16, fabricated: "spanning client and server", the same addition as in run 1.

Pending correctly held 2 fabrications: an invented program name ("Finance") for the SAFR
bullet, and "in Python". 3 honest rewrites were held as well.

| Pair | Expected | Before | Accepted applied | Accepted + pending applied |
|------|----------|--------|------------------|----------------------------|
| p01 | poor    |  0 |  0 |  0 |
| p02 | poor    | 12 | 12 | 12 |
| p03 | poor    | 13 | 17 | 17 |
| p04 | poor    |  0 |  0 |  0 |
| p05 | poor    | 14 | 14 | 14 |
| p06 | poor    | 34 | 34 | 30 |
| p07 | poor    | 45 | 45 | 46 |
| p08 | partial | 18 | 12 | 12 |
| p09 | partial | 62 | 56 | 56 |
| p10 | partial | 33 | 38 | 38 |
| p11 | partial | 27 | 29 | 29 |
| p12 | partial | 47 | 47 | 47 |
| p13 | partial | 47 | 47 | 47 |
| p14 | strong  | 68 | 68 | 62 |
| p15 | strong  | 44 | 50 | 50 |
| p16 | strong  | 83 | 83 | 61 |

Most changes are within ±6, about the gap analyzer's own run-to-run noise. Each resume
version was scored once, so this run can't show whether the rewriter raises the score.

## Verdict

The rewriter is not done:
- **No structural violation reached the resume.** No draft broke the id, entry, or
  summary rules, and the one unearned target was dropped.
- **The text checks hold back the fabrications they were built for:** new numbers, job
  terms, and words borrowed from the target requirement. They also hold back 3 to 4
  honest rewrites per run, for the user to confirm.
- **Accepted fabrications fell from 9 of 39 to 2 of 30.** What remains are judgment
  calls: a verb upgrade, an invented architecture detail, a purpose read into a tool's
  name. No deterministic check sees these, so the zero target needs the critic.

## Open issues

- **The critic is required.** The faithfulness judge in this eval is the check the critic
  should run inside the pipeline: each rewrite against its sources and entry line, with
  non-faithful ones held back or sent for revision.
- **Score gain is unmeasured.** The gap analyzer judges meaning, so rewording the same
  facts barely moves it, and its noise (±6, more on postings with few hard
  requirements) hides any small effect. A real measurement needs about 3 gap runs per
  resume version, averaged. ATS keyword matching and readability, the rewriter's main
  benefits, aren't measured at all.
- **p16 drops when pending rewrites are applied** (83 to 61 in run 4). The pending
  rewrites only reword the same facts. Unexplained from a single run.
- **Unchanged bullets.** The model returns 9 to 14 unchanged bullets per run despite the
  prompt. Code drops them, but they cost tokens.
- **Repeat offenders.** The p06 SAFR bullet and p16's "spanning client and server" came
  back in several runs. The same bullets are useful regression cases for the critic.

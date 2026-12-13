# Failures log

Misses and mislabels found while evaluating agents, what caused them, and what changed.

## Job analyst

Evaluated with `scripts/eval_job_analyst.py` on the 11 postings in `data/job_descriptions`.
Must-have recall is scored on the 5 postings with gold answers in `data/gold.json`
(43 gold must-haves). Pairs p15 and p16 share `software_eng3.txt` and are scored once. A
strong-model judge grades each gold must-have; I checked every verdict by hand. Model:
`claude-haiku-5-5` (fast tier).

| Run | Prompt | Valid | Recall |
|-----|--------|-------|--------|
| 1 | original | 10/11 (software_eng2: empty title) | 37/43 = 86.0% |
| 2 | must-have by default, group category lists, title fallback | 11/11 | 42/43 = 97.7% |
| 3 | + a separate preferred section stays nice-to-have; no duplicates | 11/11 | 43/43 = 100% |
| 4 | same as 3, gold files only (repeat to check stability) | 5/5 | 43/43 = 100% |

Run 1 passed the 80% bar, but it hid two failures and an over-splitting problem that would
hurt the gap report. So the prompt was revised anyway.

### Misses (run 1, fixed)

**software_eng2.txt: all 6 gold must-haves were labeled nice-to-have.** The list sits
under "What you'll need", then "Specific qualifications desired:". The model read
"desired" as optional and moved the whole list to nice_to_have. Only the four generic
"you should be motivated..." lines stayed must-have. The old rule ("must-have only if the
posting says required, must, minimum, proven") gave it no reason to do otherwise.
- Fix: requirements are must-haves by default. An item becomes nice-to-have only if it
  is marked optional itself, or sits in a separate optional section. A single list stays
  required even if its heading says "desired".

**software_eng.txt: the whole "Technical Stack / Skills" block was dropped** (languages,
frameworks, APIs, databases, cloud, CI/CD). Only 3 must-haves came out, all items that
used the word "required". This posting has no gold file, so recall did not show the
failure. I found it by reading the output. Same cause and fix as above; it now gives 14
must-haves.

**software_eng2.txt: empty title.** The posting never states a title. The model followed
"do not invent" and returned "". Fix: if no title is stated, write a short plain one for
the role ("Junior Software Developer"). Company is still left empty when not stated
(python_dev, agent_chatbot, software_eng3), which is correct.

### Over-splitting (run 1, fixed)

**python_dev.txt: 52 must-haves.** Each tool under "Programming Languages: Python,
Node.js, Go", "Databases: ...", and so on became its own must-have. A matcher would then
demand Python and Node.js and Go. Fix: a tool list under a category label or after
"e.g." becomes one requirement: "Databases (PostgreSQL, MySQL, MongoDB, Redis)". Count:
52 → 32 → 24 across runs 2 to 4.

### Regression introduced and fixed (run 2 → 3)

**repair_technician.txt: the PREFERRED QUALIFICATIONS section became must-have.** Run 2's
rule ("judge each item by its own wording") overrode a real heading that sets a
preferred list apart from a required list. Nice-to-haves dropped from 18 to 0. Fix in
run 3: a separate optional section keeps its items nice-to-have. Only a lone list's
heading is ignored. Back to 11 must / 14 nice.

**software_eng2.txt (run 2): "Linux / bash familiarity" partial.** The extracted
requirement said "Familiarity with Linux" and dropped "you'll be in bash every day".
Run 3 and run 4 kept "Linux and bash". This varies between runs; no prompt change was
made for it.

### Open issues (not fixed)

**Duties extracted as must-haves.** Since run 2, the analyst sometimes turns
"Responsibilities" bullets into requirements. The clearest case is pharmacist.txt, with
26 must-haves (8 in run 1), including "Dispensing medications and verifying
prescriptions". This lowers precision, not recall. A blanket "duties are not
requirements" rule would risk gold items that come from duty bullets, such as python_dev's
"Mentoring junior engineers". Revisit once the gap analyst shows whether extra must-haves
hurt its scores.

**Hard/soft mislabels** (judged against the prompt's own definitions; gold has no kinds):
- agent_chatbot: "Explaining complex workflows to non-technical stakeholders" is labeled
  soft. The prompt names "presenting to stakeholders" as hard.
- software_eng3: "Constructive participation in code review" is soft, while python_dev's
  "Code reviews" is hard. Same skill, different labels.
- software_eng3: "Full-stack reasoning across UI, API, and data" is soft, while
  software_eng2's "Contributing across the full stack" is hard.
- python_dev: "Data integrity" is soft. It is a technical practice, so hard.
- software_eng2: "Motivated to write solid, well-tested production code" is soft. It is
  defensible either way; the prompt counts clean code as soft.

**seniority_level is not normalized.** It comes back as "5+ years experience",
"5+ Years", or "1-3 years experience" rather than a level. The schema allows any string.
Normalize it in code if a later agent needs to compare levels.

**Run-to-run variance in counts.** The same prompt gave 32 and 24 must-haves for
python_dev in runs 3 and 4, mostly in how far it splits the security and architecture
lists. Recall held at 100% in both runs.

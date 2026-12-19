# Pipeline demo: one resume, one job posting

Run on 2026-12-18. Fast model: `claude-haiku-5-5`, strong model: `claude-sonnet-5-5`. Tokens: 37,465 in total.

Every agent's output is shown below, in pipeline order. The candidate's name and contact details are redacted. Ids in `code` are assigned by code, and later agents cite them.

```
resume PDF ──> 1. resume parser ──┐
                                  ├──> 3. gap analyzer ──> 4. rewriter ──> 5. critic ⇄ revise
job posting ─> 2. job analyst ────┘                                              │
                                          7. re-score <── 6. your confirmation <──┘
```

Steps 1–6 run as one LangGraph graph; each section is what that node streamed out. Step 1 and 2 run in parallel. Step 6 pauses the run until the user answers.

## 1. Resume parser

Fast model. Reads the PDF and splits it into sections and bullets. Tokens: 10,676.

Resume parser gave this:

**Summary**

- `summary` Machine Learning Engineer and Data Science M.S. candidate at the University of Maryland (graduating May 2027) with production experience building distributed data pipelines and backend systems in Python and TypeScript. I build LLM evaluation and monitoring tooling, train deep learning models in PyTorch (a GPT-style transformer and LSTM from scratch, CNN transfer learning), and have trained and served models on AWS SageMaker.

**Experience**

- `exp0` *Software Engineer, Node-101 (November 2025 – August 2026)*
  - `exp0-b0` Built and owned the backend for the Blockchain Developer Report, ingesting metadata from 345M+ GitHub repositories via REST and GraphQL APIs to identify 1.03M+ blockchain repositories and 505K+ developers
  - `exp0-b1` Delivered confidential, data-driven developer analyses to ecosystem partners, measuring event outcomes (e.g., hackathons) by tracking participants' post-event contribution behavior against a 505K+ developer dataset
  - `exp0-b2` Architected the distributed backend for FigoProject, a zero-knowledge receipt settlement platform, designing the parallel execution model and BullMQ/Redis-backed queue infrastructure for long-running cryptographic workloads
  - `exp0-b3` Designed and implemented PulsarLogin, a privacy-preserving authentication system combining Google OAuth and zero-knowledge proofs generated client-side via WASM

**Education**

- `edu0` *Master of Science in Data Science, University of Maryland (Expected May 2027), GPA 4.0*
  - `edu0-b0` Relevant Coursework: Big Data Systems, Cloud Computing (AWS), Deep Learning, Machine Learning, Data Modeling, Algorithms, Statistics
- `edu1` *Bachelor of Science in Computer Science, Bilkent University (June 2025), GPA 3.33*

**Projects**

- `proj0` *Model Performance Tracker*
  - `proj0-b0` Built and deployed an LLM monitoring pipeline that runs 68 fixed probes (math, coding, instruction-following, structured output) against 5 Claude and GPT models twice a day, logging every call's raw response, tokens, cost and latency to SQLite; runs unattended on a cloud server via systemd timers, with backups and alerts
  - `proj0-b1` Wrote four automatic scorers, including one that runs model-written code against unit tests inside a locked-down Docker sandbox (no network, read-only filesystem, non-root user, CPU/memory/process limits); covered by 74 pytest tests and GitHub Actions CI (lint, sandbox image build, probe validation)
  - `proj0-b2` In progress: statistical drift detectors with calibrated false-alarm rates, validated against model swaps I cause myself on self-hosted Gemma 4, and a PyTorch classifier that identifies which LLM wrote an output
- `proj1` *Multi-Agent Resume Optimizer*
  - `proj1-b0` Building a LangGraph workflow of parser, job-analyst, gap-analyzer, rewriter and critic agents over one shared state: parsing and job analysis run in parallel, and a bounded critic loop (max 3 passes) rejects any draft containing a fact not in the source resume
  - `proj1-b1` Designing the evaluation first: keyword coverage, fabrication rate and LLM-judged quality (checked against hand labels) on a fixed set of resume/job pairs; agent outputs are schema-validated with Pydantic
- `proj2` *Fraud Detection on AWS SageMaker*
  - `proj2-b0` Trained a LightGBM fraud classifier as a SageMaker script-mode training job and served it from a serverless endpoint (81 ms median warm latency); PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud)
  - `proj2-b1` Created least-privilege IAM roles and policies for the training job and endpoint (S3 access scoped to single prefixes instead of managed full-access policies)
- `proj3` *Deep Learning in PyTorch*
  - `proj3-b0` Built a GPT-style decoder-only transformer from scratch (6 layers, 6 heads, 384-dim embeddings, 256-token context; causal multi-head self-attention, pre-norm residual blocks) and trained it as a character-level language model
  - `proj3-b1` Implemented RNN and LSTM cells from scratch and benchmarked them against nn.LSTM at matched hyperparameters; tracked gradient norms and applied clipping to study vanishing and exploding gradients, cutting per-epoch training cost ~64x with non-overlapping windows
  - `proj3-b2` Fine-tuned an ImageNet-pretrained ResNet-50 with discriminative learning rates: ~97% validation accuracy on CIFAR-10 (vs. ~80% with a frozen backbone) and 91.4% test accuracy on a 25-class dog-breed dataset, with confusion-matrix error analysis
  - `proj3-b3` Wrote a YAML-config training harness: mixed precision, gradient accumulation, warmup with cosine decay, checkpoint/resume, W&B

**Skills**

`skill0` PyTorch · `skill1` scikit-learn · `skill2` LightGBM · `skill3` LangGraph · `skill4` LangChain · `skill5` Claude and OpenAI APIs · `skill6` W&B · `skill7` Pandas · `skill8` NumPy · `skill9` Python · `skill10` TypeScript · `skill11` SQL · `skill12` R · `skill13` AWS (SageMaker, S3, IAM) · `skill14` Docker · `skill15` GitHub Actions · `skill16` PostgreSQL · `skill17` MongoDB · `skill18` Redis · `skill19` BullMQ · `skill20` Node.js · `skill21` REST & GraphQL APIs · `skill22` Git

## 2. Job analyst

Fast model. Turns the posting into requirements. Code assigns the ids. Tokens: 5,479.

Job analyst gave this: **Software Engineer** at **YA BEI Inc.**, Pittsburgh, PA (On-site) / New York, NY (On-site) / San Francisco, CA (On-site).

| id | group | kind | requirement |
|---|---|---|---|
| `must_hard0` | must-have | hard | Bachelor's or Master's degree in Computer Science, Software Engineering, IT, or related field |
| `must_hard1` | must-have | hard | Professional fluency in English and Mandarin Chinese, written and spoken |
| `must_hard2` | must-have | hard | Core programming languages (Python, Java, Node.js/TypeScript, Go, PHP) |
| `must_hard3` | must-have | hard | Modern web frameworks (React, Vue.js, Next.js, Django, Express) |
| `must_hard4` | must-have | hard | RESTful APIs |
| `must_hard5` | must-have | hard | GraphQL |
| `must_hard6` | must-have | hard | Microservices |
| `must_hard7` | must-have | hard | Database design |
| `must_hard8` | must-have | hard | SQL/NoSQL databases (PostgreSQL, MySQL, Redis, MongoDB) |
| `must_hard9` | must-have | hard | Cloud platforms (AWS, GCP, Azure) |
| `must_hard10` | must-have | hard | CI/CD pipelines |
| `must_soft11` | must-have | soft | Strong analytical thinking |
| `must_soft12` | must-have | soft | Self-motivation |
| `must_soft13` | must-have | soft | Problem-solving mindset |
| `must_soft14` | must-have | soft | Cross-cultural teamwork |
| `nice0` | nice-to-have | hard | E-commerce platform experience (Shopify APIs, Amazon Web Services, ERP/WMS integrations) |

Keywords: Software Engineer, e-commerce, supply chain integration, Shopify, WMS, ERP, order processing, RESTful APIs, GraphQL, microservices, database design, PostgreSQL, MySQL, Redis, MongoDB, Python, Java, Node.js, TypeScript, Go, PHP, React, Vue.js, Next.js, Django, Express, AWS, GCP, Azure, CI/CD, Mandarin Chinese, performance optimization.

## 3. Gap analyzer

Strong model. Judges every requirement as matched, weak, or missing and cites the resume ids it relies on. Code checks the ids and computes the score from hard requirements only. Tokens: 5,762.

Gap analyzer gave this: match score **72/100**. 9 matched, 5 weak, 2 missing.

| id | requirement | verdict | evidence |
|---|---|---|---|
| `must_hard0` | Bachelor's or Master's degree in Computer Science, Software Engineering, IT, or related field | **matched** | `edu1` Bachelor of Science in Computer Science from Bilkent University (June 2025).<br>`edu0` Pursuing a Master of Science in Data Science at the University of Maryland, expected May 2027. |
| `must_hard1` | Professional fluency in English and Mandarin Chinese, written and spoken | **missing** | – |
| `must_hard2` | Core programming languages (Python, Java, Node.js/TypeScript, Go, PHP) | **matched** | `exp0-b2` Built distributed backend infrastructure with BullMQ/Redis, which is Node.js/TypeScript tooling, in a Software Engineer role.<br>`proj0-b1` Wrote Python scorers covered by 74 pytest tests.<br>`skill9` Python is listed in skills, and TypeScript is also listed. |
| `must_hard3` | Modern web frameworks (React, Vue.js, Next.js, Django, Express) | **missing** | – |
| `must_hard4` | RESTful APIs | **matched** | `exp0-b0` Built a backend that ingests GitHub repository metadata via REST and GraphQL APIs.<br>`skill21` REST & GraphQL APIs are listed as skills. |
| `must_hard5` | GraphQL | **matched** | `exp0-b0` Ingested metadata from 345M+ GitHub repositories via REST and GraphQL APIs.<br>`skill21` GraphQL APIs are listed in skills. |
| `must_hard6` | Microservices | **weak** | `exp0-b2` Architected a distributed backend with queue infrastructure, which is related to but does not explicitly name microservices. |
| `must_hard7` | Database design | **weak** | `edu0-b0` Coursework in Data Modeling, though no applied database design work is shown. |
| `must_hard8` | SQL/NoSQL databases (PostgreSQL, MySQL, Redis, MongoDB) | **matched** | `exp0-b2` Used Redis-backed queue infrastructure for cryptographic workloads.<br>`proj0-b0` Logged all probe calls to a SQLite database.<br>`skill16` PostgreSQL, MongoDB, and Redis are listed in skills. |
| `must_hard9` | Cloud platforms (AWS, GCP, Azure) | **matched** | `proj2-b0` Trained and served a fraud classifier on AWS SageMaker using a serverless endpoint.<br>`proj2-b1` Created least-privilege IAM roles and scoped S3 access on AWS. |
| `must_hard10` | CI/CD pipelines | **matched** | `proj0-b1` Set up GitHub Actions CI covering lint, sandbox image build, and probe validation. |
| `must_soft11` | Strong analytical thinking | **matched** | `proj2-b0` Compared a LightGBM classifier against a logistic-regression baseline on a time-held-out test set.<br>`exp0-b1` Analyzed participants' post-event contribution behavior against a 505K+ developer dataset to measure event outcomes. |
| `must_soft12` | Self-motivation | **weak** | `proj0-b0` Built and deployed a monitoring pipeline that runs unattended with backups and alerts, as a self-directed project.<br>`proj3-b0` Built a GPT-style transformer from scratch as an independent project. |
| `must_soft13` | Problem-solving mindset | **matched** | `proj3-b1` Studied vanishing and exploding gradients with gradient clipping and cut per-epoch training cost ~64x.<br>`exp0-b3` Designed a privacy-preserving authentication system combining Google OAuth and zero-knowledge proofs. |
| `must_soft14` | Cross-cultural teamwork | **weak** | `exp0-b1` Delivered analyses to ecosystem partners, but no cross-cultural teamwork is shown. |
| `nice0` | E-commerce platform experience (Shopify APIs, Amazon Web Services, ERP/WMS integrations) | **weak** | `proj2-b0` Used AWS SageMaker, but this is not e-commerce platform work. |

## 4. Rewriter

Strong model. Rewords bullets toward the requirements the resume supports; it never sees the missing ones. Code then sorts every draft: accepted, held for the user's confirmation (it adds a term or number its sources lack), or dropped (it breaks a structural rule). Tokens: 5,731.

Rewriter gave this: 2 accepted, 2 need confirmation, 0 dropped.

### Accepted

**`rw0`** targets `must_hard4` (RESTful APIs), `must_hard5` (GraphQL)

Before:

> `exp0-b0` Built and owned the backend for the Blockchain Developer Report, ingesting metadata from 345M+ GitHub repositories via REST and GraphQL APIs to identify 1.03M+ blockchain repositories and 505K+ developers  

After:

> Built and owned the backend for the Blockchain Developer Report, using REST and GraphQL APIs to ingest metadata from 345M+ GitHub repositories and identify 1.03M+ blockchain repositories and 505K+ developers

**`rw1`** targets `must_hard10` (CI/CD pipelines)

Before:

> `proj0-b1` Wrote four automatic scorers, including one that runs model-written code against unit tests inside a locked-down Docker sandbox (no network, read-only filesystem, non-root user, CPU/memory/process limits); covered by 74 pytest tests and GitHub Actions CI (lint, sandbox image build, probe validation)  

After:

> Set up GitHub Actions CI (lint, sandbox image build, probe validation) and wrote four automatic scorers, including one that runs model-written code against unit tests inside a locked-down Docker sandbox (no network, read-only filesystem, non-root user, CPU/memory/process limits), covered by 74 pytest tests

### Needs confirmation

**`rw2`** targets `must_hard9` (Cloud platforms (AWS, GCP, Azure)), `must_soft11` (Strong analytical thinking)

Before:

> `proj2-b0` Trained a LightGBM fraud classifier as a SageMaker script-mode training job and served it from a serverless endpoint (81 ms median warm latency); PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud)  

After:

> Trained a LightGBM fraud classifier as an AWS SageMaker script-mode training job and served it from a serverless endpoint (81 ms median warm latency), reaching PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud)

Held because it adds: `AWS`.

**`rw3`** targets `must_hard9` (Cloud platforms (AWS, GCP, Azure))

Before:

> `proj2-b1` Created least-privilege IAM roles and policies for the training job and endpoint (S3 access scoped to single prefixes instead of managed full-access policies)  

After:

> Created least-privilege AWS IAM roles and policies for the training job and endpoint (S3 access scoped to single prefixes instead of managed full-access policies)

Held because it adds: `AWS`.

### Dropped

Drafts the sorter rejected, with its reason:

None.

## 5. Critic loop

Strong model. Checks every rewrite against its sources for fabrication, embellishment, keyword stuffing, and dropped facts. Flagged rewrites go back to the rewriter, which may fix only the text; the fix is checked again. A rewrite that passes is never reviewed again. At most 1 of 3 passes ran. Tokens: critic 3,189, revise 0.

**Pass 1.** Critic gave this: 0 flagged, 0 unjudged.

After the loop: 2 accepted, 2 need confirmation.

## 6. Your confirmation

The graph pauses with `interrupt()` and shows every rewrite that adds something the sources lack or that the critic still flagged. Only an explicit yes applies it; a rejected rewrite leaves the original bullet as it was.

**`rw2`**: approved

Before:

> Trained a LightGBM fraud classifier as a SageMaker script-mode training job and served it from a serverless endpoint (81 ms median warm latency); PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud)  

After:

> Trained a LightGBM fraud classifier as an AWS SageMaker script-mode training job and served it from a serverless endpoint (81 ms median warm latency), reaching PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud)

Why it asked: adds terms your resume doesn't state: AWS.

**`rw3`**: approved

Before:

> Created least-privilege IAM roles and policies for the training job and endpoint (S3 access scoped to single prefixes instead of managed full-access policies)  

After:

> Created least-privilege AWS IAM roles and policies for the training job and endpoint (S3 access scoped to single prefixes instead of managed full-access policies)

Why it asked: adds terms your resume doesn't state: AWS.

## 7. Re-score

The gap analyzer runs again on the final resume (accepted and approved rewrites). It varies by a few points between runs on the same resume, so small changes are noise. Tokens: 6,628.

| | score |
|---|---|
| original resume | 72 |
| final resume | 65 |

Verdicts that changed:

| id | requirement | original | final |
|---|---|---|---|
| `must_hard10` | CI/CD pipelines | matched | weak |
| `must_soft14` | Cross-cultural teamwork | weak | missing |
| `nice0` | E-commerce platform experience (Shopify APIs, Amazon Web Services, ERP/WMS integrations) | weak | missing |

## Final resume

The confirmed rewrites in place, reordered for the job: bullets and skills by the requirements they support, projects by the distinct requirements they cover, experience reverse-chronological. Education comes first: the degree is ongoing or recent. The demo also renders it as an ATS-safe DOCX, kept private.

<details><summary>Final resume</summary>

**Summary**

- `summary` Machine Learning Engineer and Data Science M.S. candidate at the University of Maryland (graduating May 2027) with production experience building distributed data pipelines and backend systems in Python and TypeScript. I build LLM evaluation and monitoring tooling, train deep learning models in PyTorch (a GPT-style transformer and LSTM from scratch, CNN transfer learning), and have trained and served models on AWS SageMaker.

**Education**

- `edu0` *Master of Science in Data Science, University of Maryland (Expected May 2027), GPA 4.0*
  - `edu0-b0` Relevant Coursework: Big Data Systems, Cloud Computing (AWS), Deep Learning, Machine Learning, Data Modeling, Algorithms, Statistics
- `edu1` *Bachelor of Science in Computer Science, Bilkent University (June 2025), GPA 3.33*

**Experience**

- `exp0` *Software Engineer, Node-101 (November 2025 – August 2026)*
  - `exp0-b2` Architected the distributed backend for FigoProject, a zero-knowledge receipt settlement platform, designing the parallel execution model and BullMQ/Redis-backed queue infrastructure for long-running cryptographic workloads
  - `exp0-b0` Built and owned the backend for the Blockchain Developer Report, using REST and GraphQL APIs to ingest metadata from 345M+ GitHub repositories and identify 1.03M+ blockchain repositories and 505K+ developers
  - `exp0-b1` Delivered confidential, data-driven developer analyses to ecosystem partners, measuring event outcomes (e.g., hackathons) by tracking participants' post-event contribution behavior against a 505K+ developer dataset
  - `exp0-b3` Designed and implemented PulsarLogin, a privacy-preserving authentication system combining Google OAuth and zero-knowledge proofs generated client-side via WASM

**Projects**

- `proj0` *Model Performance Tracker*
  - `proj0-b1` Set up GitHub Actions CI (lint, sandbox image build, probe validation) and wrote four automatic scorers, including one that runs model-written code against unit tests inside a locked-down Docker sandbox (no network, read-only filesystem, non-root user, CPU/memory/process limits), covered by 74 pytest tests
  - `proj0-b0` Built and deployed an LLM monitoring pipeline that runs 68 fixed probes (math, coding, instruction-following, structured output) against 5 Claude and GPT models twice a day, logging every call's raw response, tokens, cost and latency to SQLite; runs unattended on a cloud server via systemd timers, with backups and alerts
  - `proj0-b2` In progress: statistical drift detectors with calibrated false-alarm rates, validated against model swaps I cause myself on self-hosted Gemma 4, and a PyTorch classifier that identifies which LLM wrote an output
- `proj2` *Fraud Detection on AWS SageMaker*
  - `proj2-b0` Trained a LightGBM fraud classifier as an AWS SageMaker script-mode training job and served it from a serverless endpoint (81 ms median warm latency), reaching PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud)
  - `proj2-b1` Created least-privilege AWS IAM roles and policies for the training job and endpoint (S3 access scoped to single prefixes instead of managed full-access policies)
- `proj3` *Deep Learning in PyTorch*
  - `proj3-b1` Implemented RNN and LSTM cells from scratch and benchmarked them against nn.LSTM at matched hyperparameters; tracked gradient norms and applied clipping to study vanishing and exploding gradients, cutting per-epoch training cost ~64x with non-overlapping windows
  - `proj3-b0` Built a GPT-style decoder-only transformer from scratch (6 layers, 6 heads, 384-dim embeddings, 256-token context; causal multi-head self-attention, pre-norm residual blocks) and trained it as a character-level language model
  - `proj3-b2` Fine-tuned an ImageNet-pretrained ResNet-50 with discriminative learning rates: ~97% validation accuracy on CIFAR-10 (vs. ~80% with a frozen backbone) and 91.4% test accuracy on a 25-class dog-breed dataset, with confusion-matrix error analysis
  - `proj3-b3` Wrote a YAML-config training harness: mixed precision, gradient accumulation, warmup with cosine decay, checkpoint/resume, W&B
- `proj1` *Multi-Agent Resume Optimizer*
  - `proj1-b0` Building a LangGraph workflow of parser, job-analyst, gap-analyzer, rewriter and critic agents over one shared state: parsing and job analysis run in parallel, and a bounded critic loop (max 3 passes) rejects any draft containing a fact not in the source resume
  - `proj1-b1` Designing the evaluation first: keyword coverage, fabrication rate and LLM-judged quality (checked against hand labels) on a fixed set of resume/job pairs; agent outputs are schema-validated with Pydantic

**Skills**

`skill21` REST & GraphQL APIs · `skill9` Python · `skill16` PostgreSQL · `skill0` PyTorch · `skill1` scikit-learn · `skill2` LightGBM · `skill3` LangGraph · `skill4` LangChain · `skill5` Claude and OpenAI APIs · `skill6` W&B · `skill7` Pandas · `skill8` NumPy · `skill10` TypeScript · `skill11` SQL · `skill12` R · `skill13` AWS (SageMaker, S3, IAM) · `skill14` Docker · `skill15` GitHub Actions · `skill17` MongoDB · `skill18` Redis · `skill19` BullMQ · `skill20` Node.js · `skill22` Git

</details>

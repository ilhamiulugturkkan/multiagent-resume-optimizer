# Pipeline demo: one resume, one job posting

Run on 2026-12-15. Fast model: `claude-haiku-5-5`, strong model: `claude-sonnet-5-5`. Tokens: 33,535 in total.

Every agent's output is shown below, in pipeline order. The candidate's name and contact details are redacted. Ids in `code` are assigned by code, and later agents cite them.

```
resume PDF ──> 1. resume parser ──┐
                                  ├──> 3. gap analyzer ──> 4. rewriter ──> 5. re-score
job posting ─> 2. job analyst ────┘
```

## 1. Resume parser

Fast model. Reads the PDF and splits it into sections and bullets. Tokens: 10,929.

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

Fast model. Turns the posting into requirements. Code assigns the ids. Tokens: 5,513.

Job analyst gave this: **Software Engineer** at **YA BEI Inc.**, Pittsburgh, PA (On-site) / New York, NY (On-site) / San Francisco, CA (On-site).

| id | group | kind | requirement |
|---|---|---|---|
| `must_hard0` | must-have | hard | Bachelor's or Master's in Computer Science, Software Engineering, IT, or related field |
| `must_hard1` | must-have | hard | Professional fluency in English and Mandarin Chinese, spoken and written |
| `must_hard2` | must-have | hard | Open to OPT/STEM OPT or H-1B work authorization status |
| `must_hard3` | must-have | hard | Core programming languages (Python, Java, Node.js/TypeScript, Go, PHP) |
| `must_hard4` | must-have | hard | Modern web frameworks (React, Vue.js, Next.js, Django, Express) |
| `must_hard5` | must-have | hard | RESTful APIs |
| `must_hard6` | must-have | hard | GraphQL |
| `must_hard7` | must-have | hard | Microservices |
| `must_hard8` | must-have | hard | Database design (PostgreSQL, MySQL, Redis, MongoDB) |
| `must_hard9` | must-have | hard | Cloud platforms (AWS, GCP, Azure) |
| `must_hard10` | must-have | hard | CI/CD pipelines |
| `must_soft11` | must-have | soft | Strong analytical thinking |
| `must_soft12` | must-have | soft | Self-motivation |
| `must_soft13` | must-have | soft | Problem-solving mindset |
| `must_soft14` | must-have | soft | Cross-cultural teamwork |
| `nice0` | nice-to-have | hard | E-commerce platform experience (Shopify APIs, ERP/WMS integrations) |

Keywords: Shopify, WMS, ERP, REST, GraphQL, microservices, PostgreSQL, MySQL, Redis, MongoDB, AWS, GCP, Azure, CI/CD, React, Vue.js, Next.js, Django, Express, Python, Java, Node.js, TypeScript, Go, PHP, e-commerce, supply chain integration, Mandarin Chinese.

## 3. Gap analyzer

Strong model. Judges every requirement as matched, weak, or missing and cites the resume ids it relies on. Code checks the ids and computes the score from hard requirements only. Tokens: 5,687.

Gap analyzer gave this: match score **65/100**. 9 matched, 3 weak, 4 missing.

| id | requirement | verdict | evidence |
|---|---|---|---|
| `must_hard0` | Bachelor's or Master's in Computer Science, Software Engineering, IT, or related field | **matched** | `edu1` Bachelor of Science in Computer Science from Bilkent University (June 2025).<br>`edu0` Master of Science in Data Science in progress at University of Maryland, a related field. |
| `must_hard1` | Professional fluency in English and Mandarin Chinese, spoken and written | **missing** | – |
| `must_hard2` | Open to OPT/STEM OPT or H-1B work authorization status | **missing** | – |
| `must_hard3` | Core programming languages (Python, Java, Node.js/TypeScript, Go, PHP) | **matched** | `exp0-b3` Implemented an authentication system in a backend context, with TypeScript/Node.js listed as skills for this work.<br>`proj2-b0` Trained and served a LightGBM classifier on SageMaker using Python script-mode training.<br>`skill9` Python is listed as a skill. |
| `must_hard4` | Modern web frameworks (React, Vue.js, Next.js, Django, Express) | **missing** | – |
| `must_hard5` | RESTful APIs | **matched** | `exp0-b0` Built a backend ingesting GitHub repository metadata via REST and GraphQL APIs, consuming such APIs.<br>`skill21` REST & GraphQL APIs are listed as skills. |
| `must_hard6` | GraphQL | **matched** | `exp0-b0` Ingested metadata from 345M+ GitHub repositories via REST and GraphQL APIs.<br>`skill21` GraphQL APIs are listed in skills. |
| `must_hard7` | Microservices | **weak** | `exp0-b2` Architected a distributed backend with queue infrastructure, which is related to but not explicitly microservices. |
| `must_hard8` | Database design (PostgreSQL, MySQL, Redis, MongoDB) | **matched** | `exp0-b2` Designed Redis-backed queue infrastructure for long-running workloads.<br>`proj0-b0` Logged every probe call's response, tokens, cost and latency to SQLite, a related database.<br>`skill16` PostgreSQL and MongoDB are listed in skills. |
| `must_hard9` | Cloud platforms (AWS, GCP, Azure) | **matched** | `proj2-b0` Trained a model as a SageMaker training job and served it from a serverless endpoint on AWS.<br>`proj2-b1` Created least-privilege IAM roles and policies with S3 access scoped to single prefixes. |
| `must_hard10` | CI/CD pipelines | **matched** | `proj0-b1` Set up GitHub Actions CI covering lint, sandbox image build and probe validation. |
| `must_soft11` | Strong analytical thinking | **matched** | `proj3-b1` Tracked gradient norms and benchmarked RNN/LSTM cells to analyze vanishing and exploding gradients.<br>`exp0-b1` Analyzed post-event contribution behavior against a 505K+ developer dataset to measure event outcomes. |
| `must_soft12` | Self-motivation | **weak** | `proj0-b0` Built and deployed a monitoring pipeline running unattended, indicating independent initiative on a personal project.<br>`proj3-b0` Built a GPT-style transformer from scratch as a self-directed project. |
| `must_soft13` | Problem-solving mindset | **matched** | `proj3-b1` Diagnosed vanishing and exploding gradients, applying clipping and cutting per-epoch training cost ~64x.<br>`proj3-b2` Improved CIFAR-10 accuracy from ~80% to ~97% using discriminative learning rates. |
| `must_soft14` | Cross-cultural teamwork | **weak** | `exp0-b1` Delivered analyses to ecosystem partners, which shows partner collaboration but not explicitly cross-cultural teamwork. |
| `nice0` | E-commerce platform experience (Shopify APIs, ERP/WMS integrations) | **missing** | – |

## 4. Rewriter

Strong model. Rewords bullets toward the requirements the resume supports; it never sees the missing ones. Code then sorts every draft: accepted, held for the user's confirmation (it adds a term or number its sources lack), or dropped (it breaks a structural rule). Tokens: 5,663.

Rewriter gave this: 3 accepted, 0 need confirmation, 2 dropped.

### Accepted

**`rw0`** targets `must_hard10` (CI/CD pipelines)

Before:

> `proj0-b1` Wrote four automatic scorers, including one that runs model-written code against unit tests inside a locked-down Docker sandbox (no network, read-only filesystem, non-root user, CPU/memory/process limits); covered by 74 pytest tests and GitHub Actions CI (lint, sandbox image build, probe validation)  

After:

> Set up GitHub Actions CI covering lint, sandbox image build and probe validation, alongside 74 pytest tests and four automatic scorers, including one that runs model-written code against unit tests inside a locked-down Docker sandbox

**`rw1`** targets `must_hard9` (Cloud platforms (AWS, GCP, Azure)), `must_hard3` (Core programming languages (Python, Java, Node.js/TypeScript, Go, PHP))

Before:

> `proj2-b0` Trained a LightGBM fraud classifier as a SageMaker script-mode training job and served it from a serverless endpoint (81 ms median warm latency); PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud)  

After:

> Trained a LightGBM fraud classifier as a SageMaker script-mode training job and served it from a serverless endpoint, reaching PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud) with 81 ms median warm latency

**`rw2`** targets `must_soft11` (Strong analytical thinking), `must_soft13` (Problem-solving mindset)

Before:

> `proj3-b1` Implemented RNN and LSTM cells from scratch and benchmarked them against nn.LSTM at matched hyperparameters; tracked gradient norms and applied clipping to study vanishing and exploding gradients, cutting per-epoch training cost ~64x with non-overlapping windows  

After:

> Diagnosed vanishing and exploding gradients by tracking gradient norms and applying clipping, and benchmarked RNN and LSTM cells implemented from scratch against nn.LSTM at matched hyperparameters, cutting per-epoch training cost ~64x with non-overlapping windows

### Needs confirmation

None.

### Dropped

Drafts the sorter rejected, with its reason:

- draft 0: unchanged
- draft 1: unchanged

## 5. Re-score

The gap analyzer runs again on the rewritten resume: once with the accepted rewrites, once with every rewrite as if the user confirmed them all. The gap analyzer varies by a few points between runs on the same resume, so small changes are noise.

| | score |
|---|---|
| original resume | 65 |
| with accepted rewrites | 70 |
| with accepted + confirmed rewrites | 70 |

Verdicts that changed:

| id | requirement | original | accepted | accepted + confirmed |
|---|---|---|---|---|
| `must_hard4` | Modern web frameworks (React, Vue.js, Next.js, Django, Express) | missing | weak | weak |
| `must_soft12` | Self-motivation | weak | matched | matched |

<details><summary>Final resume with the accepted rewrites</summary>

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
  - `proj0-b1` Set up GitHub Actions CI covering lint, sandbox image build and probe validation, alongside 74 pytest tests and four automatic scorers, including one that runs model-written code against unit tests inside a locked-down Docker sandbox
  - `proj0-b2` In progress: statistical drift detectors with calibrated false-alarm rates, validated against model swaps I cause myself on self-hosted Gemma 4, and a PyTorch classifier that identifies which LLM wrote an output
- `proj1` *Multi-Agent Resume Optimizer*
  - `proj1-b0` Building a LangGraph workflow of parser, job-analyst, gap-analyzer, rewriter and critic agents over one shared state: parsing and job analysis run in parallel, and a bounded critic loop (max 3 passes) rejects any draft containing a fact not in the source resume
  - `proj1-b1` Designing the evaluation first: keyword coverage, fabrication rate and LLM-judged quality (checked against hand labels) on a fixed set of resume/job pairs; agent outputs are schema-validated with Pydantic
- `proj2` *Fraud Detection on AWS SageMaker*
  - `proj2-b0` Trained a LightGBM fraud classifier as a SageMaker script-mode training job and served it from a serverless endpoint, reaching PR-AUC 0.878 vs. 0.307 for a logistic-regression baseline on a time-held-out test set of simulated transactions (~0.4% fraud) with 81 ms median warm latency
  - `proj2-b1` Created least-privilege IAM roles and policies for the training job and endpoint (S3 access scoped to single prefixes instead of managed full-access policies)
- `proj3` *Deep Learning in PyTorch*
  - `proj3-b0` Built a GPT-style decoder-only transformer from scratch (6 layers, 6 heads, 384-dim embeddings, 256-token context; causal multi-head self-attention, pre-norm residual blocks) and trained it as a character-level language model
  - `proj3-b1` Diagnosed vanishing and exploding gradients by tracking gradient norms and applying clipping, and benchmarked RNN and LSTM cells implemented from scratch against nn.LSTM at matched hyperparameters, cutting per-epoch training cost ~64x with non-overlapping windows
  - `proj3-b2` Fine-tuned an ImageNet-pretrained ResNet-50 with discriminative learning rates: ~97% validation accuracy on CIFAR-10 (vs. ~80% with a frozen backbone) and 91.4% test accuracy on a 25-class dog-breed dataset, with confusion-matrix error analysis
  - `proj3-b3` Wrote a YAML-config training harness: mixed precision, gradient accumulation, warmup with cosine decay, checkpoint/resume, W&B

**Skills**

`skill0` PyTorch · `skill1` scikit-learn · `skill2` LightGBM · `skill3` LangGraph · `skill4` LangChain · `skill5` Claude and OpenAI APIs · `skill6` W&B · `skill7` Pandas · `skill8` NumPy · `skill9` Python · `skill10` TypeScript · `skill11` SQL · `skill12` R · `skill13` AWS (SageMaker, S3, IAM) · `skill14` Docker · `skill15` GitHub Actions · `skill16` PostgreSQL · `skill17` MongoDB · `skill18` Redis · `skill19` BullMQ · `skill20` Node.js · `skill21` REST & GraphQL APIs · `skill22` Git

</details>

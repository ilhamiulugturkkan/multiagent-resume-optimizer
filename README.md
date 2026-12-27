# Multi-Agent Resume Optimizer

Give it a resume and a job description. It returns a tailored resume that matches the job better, and it never adds a fact that isn't already in your resume.

> **Live at [resumeopt.com](https://resumeopt.com).** Watch a [sample run](https://resumeopt.com/runs/demo?auto) without signing in, or sign in with GitHub or Google to run your own (3 a day).

## What it does

1. **Parser** turns a PDF resume into structured data. Pages that are only images are read with OCR (Tesseract).
2. **Job analyst** extracts required skills, keywords, and seniority from the job description. It runs in parallel with the parser.
3. **Gap analyzer** compares the two and reports what matches, what is weak, and what is missing.
4. **Rewriter** rephrases bullets to close the gaps, using only facts already in the resume.
5. **Critic** checks every rewrite for invented claims, ATS-unfriendly formatting, and keyword stuffing. Flagged rewrites go back to the rewriter, for up to 3 critic passes.
6. **Confirm:** a rewrite that is still flagged after the last pass is not applied silently. The run pauses and asks the user to approve or reject it.
7. **Assemble** applies the approved rewrites, reorders bullets and sections for the job, and renders a DOCX.
8. **Rescore:** the gap analyzer scores the final resume again. The run ends with a report: the score before and after, which requirements are met, partly met, or missing and why, every change (applied automatically or approved by the user), and every rewrite that was declined or refused by the critic.

**The one rule:** the rewriter may rephrase, reorder, and tighten. It may never add a skill, tool, metric, title, or date that isn't in the source resume.

## Architecture

This is a fixed workflow with one bounded loop, not a free-roaming agent. The steps are known ahead of time, and the agents have no tools, so a prompt injection hidden in a resume or job post has nothing to act on.

```mermaid
flowchart LR
    R[Resume PDF] --> P[Parser]
    J[Job description] --> A[Job analyst]
    P --> G[Gap analyzer]
    A --> G
    G --> W[Rewriter]
    W --> C[Critic]
    C -- revise --> W
    C -- done --> U{Anything still flagged?}
    U -- yes, user decides --> S[Assemble]
    U -- no --> S
    S --> D[DOCX]
    S -. final resume .-> G
    G -. rescore .-> X[Run report]
```

The dashed path is the last step: the gap analyzer scores the finished resume with the same rules as the first pass, so the before and after scores are comparable. When no rewrite was applied it skips the LLM call and reuses the first score.

Agents never copy text between each other. They point at it by id. Code assigns ids after each agent returns (`exp0-b1`, `skill3`, `must2`, `rw0`), and code verifies every id an LLM later cites. That check is what makes the no-fabrication rule enforceable.

The graph is built with LangGraph. State is checkpointed to Postgres after every step, so a run that pauses for the user, or is cut off by a restart, continues where it stopped instead of starting over.

## API

A run takes a minute or more, so the API starts it in the background and returns at once (`202 Accepted`).

| Method | Path | What it does |
|---|---|---|
| `POST` | `/runs` | Upload a resume PDF and a job description; starts a run |
| `GET` | `/runs/{id}` | Status, tokens spent and their cost; while it waits, the flagged rewrites and the draft resume to review them in; once done, the run report |
| `GET` | `/runs/{id}/events` | Live progress as Server-Sent Events, each with its numbers (scores, counts, tokens); a dropped connection resumes with `Last-Event-ID` |
| `POST` | `/runs/{id}/decisions` | Approve or reject the flagged rewrites; the run continues |
| `GET` | `/runs/{id}/resume.docx` | Download the result |
| `DELETE` | `/runs/{id}` | Delete the run and its saved state |
| `GET` | `/usage` | Runs you have left today |
| `GET` | `/health`, `/ready` | Liveness and readiness (database reachable); `/ready` is not public |

With `DEV_MODE=true`, interactive docs are at `/docs`. They are off in production.

## Security and operations

| Concern | How it is handled |
|---|---|
| Sign-in | Clerk (GitHub or Google). The API verifies tokens with Clerk's public keys only: RS256 pinned, issuer and authorized party required. It holds no Clerk secret. |
| Other users' data | Every run belongs to one user; anyone else gets `404`, as if it didn't exist |
| Cost abuse | Atomic daily quotas per user and in total, rate limits per IP address and per user, a cap on input text, and a token ceiling that covers the whole run, restarts included |
| Open connections | At most 5 progress streams per user, each closed after 5 minutes; the frontend reconnects with a fresh token |
| Malicious uploads | Sign-in is checked before the body is read; size and page limits; PDFs recognized by their bytes, not their name, and read in a separate process with memory and time limits |
| Prompt injection | Agents have no tools; resume and job text is marked as data and can't close its own tag; code checks every id an agent returns |
| Browser access | CORS allows only the frontend's origin; no cookies, so no CSRF |
| Data retention | Runs and their saved state are deleted after 12 hours |
| Containers | Non-root users, read-only filesystems, no Linux capabilities, no secrets in the images; only runtime packages installed |
| Network | Only ports 80 and 443 are open, and SSH is closed; the database has no route to the internet, and only the API and migrations can reach it |
| Secrets | The Claude key is in Azure Key Vault, and the server's identity can read that one secret; containers can't use that identity. Database passwords are generated on the server and never leave it |
| Website | HTTPS only, with a content security policy that allows scripts from the site, Clerk and its bot check |
| Database rights | Migrations run as their own step and create a separate user for the app. It can read and write rows, but not create, change or drop tables |
| Dependencies | Python and Go packages locked by hash, base images and CI actions by digest; CI scans both images for vulnerabilities and the git history for secrets; monthly Dependabot updates |
| Observability | JSON logs, one line per event, with a request id (returned as `X-Request-ID`) and the run id on every line; tokens and resume text are never logged, and exceptions are logged without their message |

## Deployment

One small Azure server runs three containers. Terraform creates the server, and nothing on it is set up by hand.

```mermaid
flowchart LR
    V[Visitor] -->|HTTPS| C[Caddy: website and proxy]
    C -->|/api| F[FastAPI and the agents]
    F --> D[(Postgres)]
    F --> L[Claude API]
    F -->|public keys| K[Clerk]
```

1. CI tests the code, builds both images and scans them. On `main`, it then publishes those same images, tagged with the commit.
2. `deploy/deploy.sh` tells the server which commit to run, through the owner's own Azure login. GitHub holds no Azure credentials.
3. The server reads the Claude key from Key Vault, pulls the images, runs the migrations and restarts. `deploy/deploy.sh <commit>` goes back to an earlier version.

There are no backups on purpose: runs are deleted after 12 hours.

## Tech stack

- **Backend:** Python 3.11, FastAPI, LangGraph, Pydantic, SQLAlchemy, Alembic
- **LLM:** Anthropic Claude (Haiku 5.5 and Sonnet 5.5), behind one wrapper with retries, timeouts, and cost logging
- **Data:** Postgres (pipeline checkpoints, runs, usage)
- **Auth:** Clerk
- **Infra:** Azure with Terraform, Docker Compose, Caddy, GitHub Actions
- **Frontend:** React, TypeScript, Vite; pixel art drawn as SVG, no UI library

## Project structure

```
backend/
  agents/         one module per agent
  graph/          the LangGraph pipeline, progress messages
  schemas/        Pydantic models, id assignment, id validation
  assembly/       applying rewrites, reordering, DOCX rendering
  llm/            the Claude client: retries, timeouts, token budget, cost logs
  api/            FastAPI app, auth, runs, storage, logs, settings
  migrations/     Alembic database migrations
  text_extraction.py   PDF text, with OCR for image-only pages
frontend/         the web app: pages, pixel-art scene, API client
scripts/          pipeline demo, agent evals, dev token helper
tests/            pytest suite (SQLite by default, Postgres when available)
infra/            Terraform: server, network, firewall, key vault
deploy/           production Compose file, deploy and visit-count scripts
docs/             decisions and design notes
Dockerfile, docker-compose.yml
```

## Run it locally

You need Python 3.11, Docker, Tesseract (`brew install tesseract` or `apt-get install tesseract-ocr`), and an Anthropic API key.

```bash
git clone https://github.com/ilhamiulugturkkan/multiagent-resume-optimizer.git
cd multiagent-resume-optimizer

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install --require-hashes -r requirements-dev.txt

cp .env.example .env               # then fill in the values
```

**Tests**

```bash
pytest                             # Postgres tests are skipped

docker compose up -d --wait db     # with Postgres too
docker compose exec db createdb -U resume resume_test
TEST_DATABASE_URL=postgresql://resume:resume@localhost:5432/resume_test pytest
```

**The pipeline from the terminal** (no API, no sign-in):

```bash
python -m scripts.pipeline_demo --resume path/to/resume.pdf --job path/to/job.txt
```

**The API** needs a Clerk application: set `CLERK_ISSUER` and `ALLOWED_ORIGINS` in `.env` (see `.env.example`). Then either run everything in containers:

```bash
docker compose up --build          # database, migrations, API on http://127.0.0.1:8000
```

or run the API on your machine, with reload:

```bash
docker compose up -d --wait db
set -a && source .env && set +a
python -m backend.api.migrate
uvicorn backend.api.app:create_app --factory --reload --env-file .env
```

To call it without a frontend, sign in to your Clerk app once, then create a short-lived token for your user (needs a development `CLERK_SECRET_KEY` in `.env`) and paste it into **Authorize** on `/docs`:

```bash
python -m scripts.dev_token user_...
```

**The web app** needs Node 22 and the API running:

```bash
cd frontend
npm install
cp .env.example .env.local         # Clerk publishable key, API address
npm run dev                        # http://localhost:5173
```

| Page | What it shows |
|---|---|
| `/runs/demo` | A scripted sample run: no sign-in, no API calls. Stops at the review for your decisions |
| `/runs/demo?auto` | The same sample, making its own decisions and playing through to the result and the run report. Good for showing the app to someone |
| `/new` | Sign in, then your recent runs and the form to start a new one |
| `/runs/<id>` | One of your runs, live: the workshop, the review when it needs your decisions, then the download and the run report (score before and after, requirements met, partly met or missing, every change, refusals and your decisions) |

## Privacy

Don't commit real resumes. The test set uses only synthetic and self-owned resumes. Never commit `.env` or API keys. The deployed API deletes every run after 12 hours.

The site counts page views on its own server, with no cookies or tracking scripts. It logs a shortened IP address, the site a visitor came from, and the standard details browsers send, such as their type and language, for up to 90 days.

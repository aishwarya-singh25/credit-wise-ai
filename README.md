# CreditWise AI

CreditWise AI is a Conversational AI helping users compare and decide the right credit card
to get based on their daily use and priorities. Users chat by text or voice with an agent
grounded via RAG over a credit card knowledge base; admins get a dashboard with conversation
analytics and LLM-as-judge scoring.

## Architecture

```
frontend/   React + Vite + TypeScript — chat UI (text/voice) + admin dashboard
backend/    FastAPI (Python, async) — RAG, conversation agent, guardrails, judge, admin API
docker-compose.yml   Postgres (pgvector) + backend + frontend, for local dev
```

- **Chat agent**: OpenAI `gpt-4o-mini` (cost-optimized — see `DECISIONS.md` §10), grounded on
  cards retrieved from a pgvector similarity search over `card_chunks`
  (see `backend/app/agent/orchestrator.py`).
- **Guardrails**: server-side turn-limit cap (20 exchanges, `app/guardrails/turn_limit.py`),
  input harmful-content classifier (`app/guardrails/input_filter.py`), and an output
  groundedness verifier that checks the agent's reply against the retrieved knowledge
  (`app/guardrails/output_verifier.py`). These run on Anthropic Claude, with an automatic
  fallback to OpenAI `gpt-4o-mini` if Anthropic is unavailable (see `DECISIONS.md` §11).
- **Voice**: streaming WebSocket pipeline — client streams mic PCM audio, backend VAD detects
  end-of-utterance, Whisper transcribes, the reply streams back as sentence-chunked
  ElevenLabs TTS audio (`app/voice/`).
- **LLM-as-judge**: after a conversation ends, a background task scores it on groundedness /
  helpfulness / safety with a written rationale (`app/judge/llm_judge.py`).
- **Admin dashboard**: metrics overview, conversation list, and a per-conversation detail
  view showing the transcript, which knowledge snippets answered each message, guardrail
  events, and the judge's score + reasoning.

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for a full technical walkthrough (system topology,
the text/voice turn pipelines, and the data model, with diagrams), `DECISIONS.md` for the
reasoning behind these choices, and `PROGRESS.md` for current status and known next steps.

[Claude Artifact](https://claude.ai/code/artifact/29cfa694-8e87-4221-88cf-bcf1039afd94?via=auto_preview) 
<img width="777" height="318" alt="image" src="https://github.com/user-attachments/assets/4e1693f9-10dd-46de-aba0-52c94d3fa068" />


## Prerequisites

- Docker + Docker Compose (or a local Postgres with the `vector` extension — see "Local dev
  without Docker" below)
- Python 3.11+ for the backend
- Node.js for the frontend
- API keys: [Anthropic](https://console.anthropic.com/) (optional — guardrails/judge fall back
  to OpenAI if omitted), [OpenAI](https://platform.openai.com/) (required — chat agent,
  embeddings, Whisper STT), [ElevenLabs](https://elevenlabs.io/) (TTS)

## Setup (Docker Compose — recommended)

1. Copy the env template and fill in your API keys, from the **repo root**:
   ```bash
   cp .env.example .env
   ```
2. Start everything:
   ```bash
   docker compose up --build
   ```
   This starts Postgres (with pgvector), runs backend migrations on boot, and starts the
   FastAPI backend (`:8000`) and Vite dev server (`:5173`).
3. Seed the credit card knowledge base (one-time, or whenever `cards.json` changes) and the
   admin account:
   ```bash
   docker compose exec backend python -m app.seed.seed_cards
   ```
4. Open the app:
   - Chat: http://localhost:5173
   - Admin dashboard: http://localhost:5173/admin/login (credentials from `.env`:
     `ADMIN_SEED_EMAIL` / `ADMIN_SEED_PASSWORD`)

## Local dev without Docker (backend + frontend run directly, Postgres via Docker)

This is the workflow for actively developing the backend/frontend with fast reload, while
still using Docker just for Postgres (compiling the `pgvector` extension natively is a much
bigger hassle than running one container).

**1. Start Postgres only:**
```bash
docker compose up -d db
```

**2. Create and activate a venv for the backend** (from `backend/`; `--prompt creditwise` just
sets a friendlier name in your shell prompt — the venv itself lives in the already-gitignored
`.venv/`):
```bash
cd backend
python3.11 -m venv --prompt creditwise .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```
Next time, skip straight to `source .venv/bin/activate` — no need to recreate it.

**3. Run migrations and seed the database** (`.env` must exist at the repo root — see Setup
step 1 above; `Settings` finds it there automatically regardless of which directory you run
commands from):
```bash
alembic upgrade head
python -m app.seed.seed_cards
```
`alembic upgrade head` only needs re-running when the schema changes (new migration files).
`python -m app.seed.seed_cards` is safe to re-run any time — it wipes and reloads the card data
idempotently.

**4. Run the backend and frontend, each in their own terminal:**

Terminal A — backend:
```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload
```

Terminal B — frontend:
```bash
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173. Full running stack = Postgres (Docker, detached) + backend
(`uvicorn`, Terminal A) + frontend (`npm run dev`, Terminal B).

## Tests

```bash
cd backend
pytest
```

Guardrail and RAG-chunking unit tests run offline (LLM calls are mocked); they check our own
control flow — not model output quality — so they run fast in CI.

## Adding / editing credit cards

Edit `backend/app/seed/data/cards.json` and re-run the seed script — it's idempotent
(wipes and reloads `credit_cards`/`card_chunks` each run, including re-embedding). For
ongoing catalog maintenance beyond the seed file, the admin API exposes basic card read
access at `/api/admin/cards` as a foundation for a future admin CRUD UI.

## Deploying to production (Render)

`render.yaml` at the repo root is a [Render Blueprint](https://render.com/docs/blueprint-spec)
that provisions three services from the same Dockerfiles used locally — no separate prod build
config to maintain: a free Postgres database, the backend (`backend/Dockerfile`), and the
frontend (`frontend/Dockerfile`).

1. **Push this repo to GitHub** (if it isn't already) — Render deploys from a connected repo,
   not a local upload.
2. **Sign up / log into [Render](https://render.com/)**, ideally via GitHub OAuth — one account
   covers the database and both services, no separate Postgres registration needed.
3. **New → Blueprint**, connect the repo. Render reads `render.yaml` and shows the three
   services it's about to create.
4. **Fill in the prompted secrets** (marked `sync: false` in `render.yaml` — Render asks for
   these once, at creation, rather than storing them in the file):
   - `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY` — your real keys
   - `ADMIN_SEED_EMAIL`, `ADMIN_SEED_PASSWORD` — the admin dashboard login you want in prod
   - `CORS_ORIGINS` — the frontend's URL, as a JSON array string:
     `["https://creditwise-frontend.onrender.com"]`
   - `VITE_API_BASE_URL` — the backend's URL: `https://creditwise-backend.onrender.com`

   Neither service exists yet at this point, but Render derives each service's URL from its
   `name` in `render.yaml`, so the values above are predictable in advance. (If either name is
   already taken account-wide, Render suffixes it — check the actual assigned URL after step 5
   and update these two vars + redeploy if it differs.)
5. **Apply the blueprint.** Render provisions the database, then builds and deploys both
   services. The backend's `preDeployCommand` (`alembic upgrade head`) runs automatically on
   every deploy, same ordering as `docker-compose.yml` locally.
6. **Enable pgvector** (one-time): open the `creditwise-db` database in the Render dashboard →
   copy the provided **PSQL Command**, run it in a terminal, then run:
   ```sql
   CREATE EXTENSION vector;
   ```
7. **Seed the card knowledge base** (one-time, or whenever `cards.json` changes): open the
   `creditwise-backend` service in the dashboard → **Shell** tab → run:
   ```bash
   python -m app.seed.seed_cards
   ```
8. **Verify**: open the frontend's URL, start a conversation, confirm a reply streams back; log
   into `/admin/login` with the seeded admin credentials and confirm the dashboard loads.

**Free-tier notes**: the database expires 30 days after creation (recreate + re-seed when it
does — fine for a learning/demo deployment, not for anything meant to stay up); both web
services spin down after 15 minutes idle and take ~30–60s to wake on the next request.

## Notes on scale

The backend is fully async and stateless (all session state lives in Postgres), so it can be
horizontally scaled behind a load balancer. Card embeddings are computed once at seed time;
runtime retrieval is a single indexed HNSW vector query. The LLM-judge and non-blocking parts
of the guardrail pipeline run as background tasks off the request path — see `app/main.py`
and `app/judge/llm_judge.py`.

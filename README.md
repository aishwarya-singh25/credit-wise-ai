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

- **Chat agent**: Anthropic Claude, grounded on cards retrieved from a pgvector similarity
  search over `card_chunks` (see `backend/app/agent/orchestrator.py`).
- **Guardrails**: server-side turn-limit cap (20 exchanges, `app/guardrails/turn_limit.py`),
  input harmful-content classifier (`app/guardrails/input_filter.py`), and an output
  groundedness verifier that checks the agent's reply against the retrieved knowledge
  (`app/guardrails/output_verifier.py`).
- **Voice**: streaming WebSocket pipeline — client streams mic PCM audio, backend VAD detects
  end-of-utterance, Whisper transcribes, the reply streams back as sentence-chunked
  ElevenLabs TTS audio (`app/voice/`).
- **LLM-as-judge**: after a conversation ends, a background task scores it on groundedness /
  helpfulness / safety with a written rationale (`app/judge/llm_judge.py`).
- **Admin dashboard**: metrics overview, conversation list, and a per-conversation detail
  view showing the transcript, which knowledge snippets answered each message, guardrail
  events, and the judge's score + reasoning.

## Prerequisites

- Docker + Docker Compose
- API keys: [Anthropic](https://console.anthropic.com/), [OpenAI](https://platform.openai.com/)
  (embeddings + Whisper STT), [ElevenLabs](https://elevenlabs.io/) (TTS)

## Setup

1. Copy the env template and fill in your API keys:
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

## Running without Docker

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# Point DATABASE_URL at a local Postgres with the `vector` extension available.
alembic upgrade head
python -m app.seed.seed_cards
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
npm run dev
```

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

## Notes on scale

The backend is fully async and stateless (all session state lives in Postgres), so it can be
horizontally scaled behind a load balancer. Card embeddings are computed once at seed time;
runtime retrieval is a single indexed HNSW vector query. The LLM-judge and non-blocking parts
of the guardrail pipeline run as background tasks off the request path — see `app/main.py`
and `app/judge/llm_judge.py`.

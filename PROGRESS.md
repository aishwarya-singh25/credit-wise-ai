# Progress Log

Keep this updated as work continues: move items from "Next Steps" to "Done" as they land, and
add newly-discovered work to "Next Steps" rather than letting it live only in chat history.
See [DECISIONS.md](DECISIONS.md) for the reasoning behind the architectural choices referenced
below.

---

## Status: initial full-stack scaffold complete, not yet run against live API keys/DB

## Done (2026-08-09, later same day) — model routing changes

- **Main chat agent switched to OpenAI `gpt-4o-mini`** for cost (see DECISIONS.md §10). Added
  `app/agent/openai_client.py` (same `system`/`messages` interface as the existing
  `app/agent/claude_client.py`, so the orchestrator is provider-agnostic); the orchestrator's
  generation call now imports from it instead of `claude_client`. Added `openai_chat_model`
  (default `"gpt-4o-mini"`) to `Settings` and removed the now-unused `anthropic_chat_model`.
- **Anthropic-unavailable fallback**: `app/agent/claude_client.complete_json` — the shared
  entrypoint the input guardrail, output guardrail, and LLM-judge all call through — now falls
  back to OpenAI `gpt-4o-mini` if `ANTHROPIC_API_KEY` isn't set, or if the Anthropic call
  itself raises (auth error, rate limit, outage). See DECISIONS.md §11.
- **Not yet re-verified**: per explicit instruction, skipped re-running the venv install /
  pytest / import-check pass this round since more changes are coming in the same session —
  do this before merging (see Next Steps).

## Done (as of 2026-08-09)

### Backend (`backend/`)
- **Project setup**: FastAPI app skeleton, `pyproject.toml`/`requirements.txt`, Dockerfile.
- **Database schema** (`app/db/models.py` + `alembic/versions/0001_initial_schema.py`):
  `credit_cards`, `card_chunks` (with `vector(1536)` embedding column + HNSW index),
  `conversations`, `messages`, `message_citations`, `guardrail_events`, `judge_evaluations`,
  `admin_users`. Async SQLAlchemy + `asyncpg`, pooled engine (`app/db/session.py`).
- **Seed data & script**: 17 curated real credit cards (`app/seed/data/cards.json`),
  idempotent seed script (`app/seed/seed_cards.py`) that chunks, embeds, and loads them, and
  seeds the admin account from env vars.
- **RAG pipeline** (`app/rag/`): facet-level chunking (`chunking.py`), OpenAI embeddings
  (`embeddings.py`), pgvector cosine-similarity retrieval (`retrieval.py`).
- **Conversation agent** (`app/agent/`): prompts for the advisor persona, input guardrail,
  output guardrail, and judge (`prompts.py`); thin Anthropic SDK wrapper with streaming
  support (`claude_client.py`); the full per-turn orchestrator tying guardrails → retrieval →
  generation → verification → persistence together (`orchestrator.py`).
- **Guardrails** (`app/guardrails/`): server-side 20-exchange turn cap, input harmful-content
  classifier, output groundedness verifier — see DECISIONS.md §8 for the fail-open rationale.
- **LLM-as-judge** (`app/judge/llm_judge.py`): background evaluation of completed
  conversations (groundedness/helpfulness/safety/overall + written reasoning), triggered via
  FastAPI `BackgroundTasks` when a conversation ends, with a "re-run" entry point for the
  admin UI.
- **Voice pipeline** (`app/voice/`): Whisper STT (`stt.py`), streaming ElevenLabs TTS
  (`tts.py`), WebRTC VAD utterance detection (`vad.py`), PCM/WAV + sentence-chunking helpers
  (`audio_utils.py`), and the WebSocket handler wiring it all to the same orchestrator used by
  text chat (`ws_handler.py`).
- **API layer** (`app/api/`): `chat.py` (create session, SSE-streamed message turns, end
  conversation), `voice.py` (WebSocket endpoint), `auth.py` (admin login/logout/me via JWT
  cookie), `admin.py` (metrics overview, conversation list/detail, re-judge, basic card read),
  shared `deps.py` (DB session + `require_admin` guard). All wired up in `main.py`.
- **Tests** (`backend/tests/`): guardrail unit tests (turn-limit boundary, input/output
  classifiers with mocked LLM calls, fail-open behavior) and RAG-chunking tests. **9/9
  passing.**

### Frontend (`frontend/`)
- **Project setup**: Vite + React + TypeScript, React Router, Dockerfile, clean minimal
  hand-written CSS (`src/styles/global.css`) — no UI framework dependency.
- **API client & types** (`src/api/client.ts`): typed fetch wrapper + all response shapes
  shared across pages.
- **Chat hooks**: `useChatStream` (manual SSE-over-POST parsing, since `EventSource` doesn't
  support POST), `useVoiceChat` (mic capture → 16kHz PCM16 → WebSocket, JSON transcript/token
  events, binary TTS audio playback), `useAudioPlayer` (queued blob playback so sentence-level
  audio chunks play back-to-back).
- **Chat UI** (`src/pages/Chat.tsx` + `MessageBubble`, `MicButton`): text/voice mode toggle,
  streamed assistant replies, citation chips, guardrail-flag indicator, turn counter, graceful
  end-of-conversation state.
- **Admin UI**: `AdminLogin.tsx`; `AdminDashboard.tsx` with `MetricsCards`,
  `ConversationsTrend` (14-day bar chart), `ConversationsTable`; `ConversationDetail.tsx` with
  full transcript, per-message `CitationPanel` (which knowledge snippet answered each
  message), guardrail event list, and `JudgeScoreCard` (scores + reasoning + re-run action).

### Infra & docs
- `docker-compose.yml` — Postgres (`pgvector/pgvector:pg16`), backend (auto-runs Alembic
  migrations on boot), frontend (Vite dev server, proxies `/api` to the backend).
- `.env.example` — all required env vars documented (JWT secret, admin seed credentials,
  Anthropic/OpenAI/ElevenLabs keys, DB URL).
- `README.md` — architecture overview, setup steps, local (non-Docker) run instructions, test
  instructions, notes on extending the card catalog and on scalability.
- `DECISIONS.md` — architecture decision log (this build's "why," not just "what").

### Verification performed
- Backend dependencies installed cleanly in an isolated Python 3.11 venv (not the project's
  own environment); `pytest` run twice, **9/9 passing** both times.
- Caught and fixed two real bugs found via this testing, not just written and assumed correct:
  1. Guardrail/judge prompt templates had literal JSON braces that broke `str.format()`
     (`KeyError` on every guardrail call) — fixed by escaping braces in `app/agent/prompts.py`.
  2. OpenAI/Anthropic SDK clients were constructed eagerly at module import time, crashing
     app startup whenever API keys weren't set yet — fixed by making all provider clients
     lazy + cached (`app/agent/claude_client.py`, `app/rag/embeddings.py`, `app/voice/stt.py`).
- Confirmed `app.main` imports cleanly end-to-end (all routers/models/config wire up) without
  a live database or real API keys.
- Frontend: `npm install`, `tsc -b` (clean, no type errors), full `vite build` (clean, ~180KB
  gzip bundle).
- **Not yet verified**: any live LLM/STT/TTS calls, a running Postgres instance, or an actual
  end-to-end conversation — see Next Steps.

---

## Next Steps

### Immediate — before merging the model-routing branch
- Re-run the verification pass skipped above: reinstall backend deps in a clean venv, run
  `pytest`, and confirm `app.main` still imports cleanly (the OpenAI-fallback code path in
  `claude_client.complete_json` in particular hasn't been exercised by a test yet).
- Consider adding a unit test for the Anthropic → OpenAI fallback itself (e.g. mock Anthropic
  to raise, assert `complete_json` still returns a parsed result via the OpenAI path).

### Immediate — first live run
1. `cp .env.example .env` and fill in `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`,
   `ELEVENLABS_API_KEY`, a real `JWT_SECRET`, and admin credentials.
2. `docker compose up --build`, then `docker compose exec backend python -m app.seed.seed_cards`.
3. Manually run through: a multi-turn text conversation (confirm streaming works, citations
   show up, hard-stops at 20 exchanges); a deliberately harmful test input (confirm refusal +
   guardrail log); a voice conversation end-to-end (mic → transcript → streamed reply audio);
   the admin dashboard (metrics populate, conversation detail shows citations/guardrails/judge
   score).
4. Fix whatever that live pass surfaces — this is the first time the app runs against real
   models, so treat the plan above as a hypothesis, not a guarantee.

### Near-term feature gaps
- **Admin card management UI**: the backend only exposes read access to cards
  (`GET /api/admin/cards`) today; there's no create/update/delete API or UI yet. Needed for
  ongoing catalog maintenance beyond editing `cards.json` and re-seeding.
- **Conversation "end" UX**: the frontend never calls `POST /api/chat/{id}/end` — a
  conversation currently only ends via the 20-turn limit or a guardrail termination. Consider
  adding an explicit "end conversation" action in the chat UI so the judge can score
  intentionally-concluded conversations too.
- **Voice error/reconnect handling**: `useVoiceChat` doesn't retry on WebSocket drop or handle
  mid-conversation mic permission revocation gracefully — worth hardening before real users
  rely on voice.
- **Rate limiting / abuse protection**: no rate limiting is implemented yet on the public chat
  endpoints (mentioned as a scalability option in the original plan, not yet built).

### Deployment
- Everything currently targets local Docker Compose only (see DECISIONS.md §4). No cloud
  target, CI pipeline, or production secrets management has been set up.
- The backend's stateless design (session state in Postgres, not memory) should make
  horizontal scaling straightforward once a real deployment target is chosen — revisit this
  when that decision is made.

### Polish
- No automated frontend tests yet (component tests, or an end-to-end test against a running
  backend).
- No loading skeletons / retry UX beyond basic error banners.
- Accessibility pass (keyboard navigation, ARIA labeling on the chat stream and mic button)
  hasn't been done.

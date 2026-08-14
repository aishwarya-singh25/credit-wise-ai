# Architecture Decisions

This document records the key decisions made before and during the initial build of
CreditWise AI, the options considered, and why each choice was made. Keep this updated when a
decision is revisited — note what changed and why, rather than deleting the old entry.

---

## 1. Frontend + backend stack

**Decision: React (Vite + TypeScript) frontend, Python FastAPI backend.**

Options considered:
- **React + Python/FastAPI (chosen)** — separates concerns cleanly, and Python has the
  richer, more mature ecosystem for AI/RAG work (Anthropic SDK, OpenAI SDK, embeddings
  tooling, `pgvector` bindings, VAD libraries). FastAPI's native `async`/`await` support is a
  good fit for an app that's mostly I/O-bound waiting on LLM/STT/TTS calls.
- Next.js + Node/TypeScript full-stack — appealing for a single-language codebase and easy
  Vercel deployment, but would mean either fewer/rougher AI libraries or shelling out to a
  Python service anyway once RAG, VAD, and multi-provider orchestration got involved.

**Why chosen over the alternative:** the project's hardest problems (RAG pipeline, guardrail
classifiers, streaming voice orchestration) are AI/data-engineering problems where Python's
ecosystem is meaningfully stronger, and the frontend's job here (chat UI + admin dashboard) is
comparatively simple — so paying the "two languages" cost buys a materially better backend
without meaningfully worse frontend DX.

---

## 2. LLM and voice providers

**Decision: Anthropic Claude (chat agent, guardrail checks, LLM-judge) + OpenAI (embeddings +
Whisper STT) + ElevenLabs (TTS).**

Options considered:
- **Anthropic + OpenAI + ElevenLabs (chosen)** — Claude for the conversational agent/judge,
  OpenAI Whisper for STT, ElevenLabs or OpenAI TTS for voice output.
- All-OpenAI (GPT for chat/judge, Whisper for STT, OpenAI TTS) — single-vendor simplicity,
  one API key, one bill.

**Why chosen over the alternative:** this was a direct user preference for Claude as the
reasoning/judge model (best-in-class instruction-following for the grounded-advisor and
strict-JSON-classifier prompts this app leans on heavily), while still using OpenAI where it's
the practical default (Whisper for STT, `text-embedding-3-small` for RAG embeddings) and
ElevenLabs for materially higher voice quality than OpenAI TTS. The cost of juggling three
providers is offset by centralizing every provider call behind a single thin wrapper per
provider (`app/agent/claude_client.py`, `app/rag/embeddings.py`, `app/voice/stt.py`,
`app/voice/tts.py`), so swapping any one of them later is a localized change.

---

## 3. Database and vector store

**Decision: Postgres + pgvector — a single database for structured card data, RAG
embeddings, and all conversation/analytics logging.**

Options considered:
- **Postgres + pgvector (chosen)** — one database handles structured credit card data,
  conversation/message logs, admin metrics, *and* vector embeddings.
- Postgres (structured data) + a dedicated vector DB (Pinecone/Weaviate) — more scalable at
  very large knowledge-base sizes, but adds a second system to run, back up, and keep in sync.

**Why chosen over the alternative:** at the scale of a credit-card knowledge base (tens to
low hundreds of cards, a handful of RAG chunks each), a dedicated vector database's extra
scale headroom isn't needed, but its operational cost (separate service, separate auth,
separate backup story, keeping structured and vector data consistent across two systems) is
paid regardless. `pgvector` with an HNSW index gives fast approximate nearest-neighbor search
inside the same transactional database as everything else — fewer moving parts, and joins
between `card_chunks` and `credit_cards` are trivial SQL instead of a cross-system fetch.
Revisit this if the card catalog grows by orders of magnitude or query volume demands a
purpose-built vector index.

---

## 4. Deployment target for initial build

**Decision: Local development via Docker Compose (Postgres+pgvector, backend, frontend).**

Options considered:
- **Docker Compose, local (chosen)** — portable to any cloud later; no cloud accounts or
  billing needed to start building.
- Vercel + Supabase, deployed immediately — faster to get a public URL, but commits to a
  specific hosting stack before the app itself was built or tested.
- Native processes, no containers — no container overhead, but "works on my machine" drift
  between DB/Python/Node versions is a real risk mid-build.

**Why chosen over the alternatives:** the immediate goal was building and iterating on the
product, not standing up production infrastructure. Docker Compose gets a reproducible,
close-to-production environment (real Postgres with the `vector` extension, not a mock)
without tying the project to a specific cloud vendor before any of the architecture had been
validated. The backend is intentionally stateless (see below), so moving to any cloud target
later is a deployment-config change, not a rewrite.

---

## 5. Source of credit card data

**Decision: Seed script with a curated set of ~15–20 real, well-known credit cards.**

Options considered:
- **Curated seed set (chosen)** — a seed script (`app/seed/seed_cards.py`,
  `app/seed/data/cards.json`) loads realistic, real-world cards (Chase Sapphire Preferred,
  Amex Gold, Discover it, etc.) with accurate-as-of-writing fees/rewards/perks.
- Wait for a user-provided data file (CSV/JSON/spreadsheet).
- Build an admin CRUD UI first and populate data manually after launch.

**Why chosen over the alternatives:** every other part of the system (RAG retrieval,
guardrails, judge scoring, the admin dashboard) needs real data to be testable end-to-end, and
waiting on an external data file or building CRUD-first would have blocked that. A curated
seed set unblocks immediate testing while staying realistic enough to sanity-check the RAG
chunking strategy. The seed script is idempotent and re-runnable, so swapping in a real/larger
dataset later (from a provided file, or a future admin CRUD UI) is a drop-in replacement of
`cards.json`, not a schema change.

---

## 6. Voice interaction model

**Decision: Streaming, near-real-time voice (WebSocket audio in, VAD-based end-of-utterance
detection, sentence-chunked TTS streamed back) rather than record-and-send.**

Options considered:
- Record-and-send — user holds/taps a mic button, speaks, releases; the clip is sent to STT,
  processed as one turn, and the reply plays back as one audio clip. Simpler, more reliable,
  much less code.
- **Streaming real-time voice (chosen)** — continuous mic streaming, VAD to detect when the
  user stops talking (no explicit "send" step), and the reply is synthesized and streamed back
  sentence-by-sentence as it's generated, so playback starts before the full reply is done.

**Why chosen over the simpler alternative:** record-and-send was the recommended default for
lower complexity and higher reliability, but the user explicitly wanted a more natural,
conversational (phone-call-like) voice experience over the simpler request/response pattern.
This was called out as a deliberate complexity trade-off at decision time — it requires a
WebSocket audio pipeline, frame-level VAD, and sentence-boundary detection for TTS chunking
(`app/voice/vad.py`, `app/voice/ws_handler.py`, `app/voice/audio_utils.py`) — and was accepted
knowingly in exchange for a materially better voice UX. Build order deliberately put this
piece last (step 9 of 10), after the lower-risk text/RAG/guardrail/admin core was working, so
this complexity wouldn't block or destabilize the rest of the app.

---

## 7. Admin authentication

**Decision: Simple email/password login with a JWT session stored in an httpOnly cookie; a
single admin account seeded from environment variables.**

Options considered:
- **Email/password + JWT cookie (chosen)** — `admin_users` table with hashed passwords
  (bcrypt via passlib), JWT issued on login, stored httpOnly so client-side JS (and therefore
  XSS) can't read the token directly.
- No auth for now (local-only, open `/admin`) — less code, but leaves the dashboard
  (conversation transcripts, judge scores) unprotected even in local/shared dev environments.
- OAuth/SSO or an existing auth provider — unnecessary overhead for a single admin user at
  this stage, and there was no existing auth provider to integrate with.

**Why chosen over the alternatives:** conversation transcripts and guardrail/judge data are
sensitive enough that "no auth, even locally" felt like the wrong default, but a full
OAuth/SSO integration would be solving a problem (multi-admin, third-party identity) the
project doesn't have yet. Email/password + JWT cookie is the minimum that actually protects
the dashboard, is simple to seed a single admin account for, and upgrades cleanly to SSO later
without a schema rewrite (the `admin_users` table and `require_admin` dependency in
`app/api/deps.py` are the seam to extend).

---

## 8. Guardrail design (turn limit, input safety, output groundedness)

**Decision: Three separate, independently-testable guardrails rather than one combined
moderation step.**

- **Turn limit** (`app/guardrails/turn_limit.py`) — a plain counter check
  (`turn_count >= 20`), enforced **server-side** in the orchestrator, not just hidden/disabled
  in the UI. Chosen over a client-side-only limit because a client-side cap is trivially
  bypassable (e.g. via direct API calls) and wouldn't actually bound LLM spend or abuse.
- **Input safety** (`app/guardrails/input_filter.py`) — a fast, low-temperature Claude call
  classifies the *user's* message for harmful content **before** any retrieval or generation
  work happens, so a flagged message never reaches the RAG pipeline or the main agent. Chosen
  over relying on the main agent's own judgment because a single-pass agent with one job
  (classify: safe or not) is cheaper, faster, and more consistently strict than asking a
  larger conversational prompt to also self-censor.
- **Output groundedness** (`app/guardrails/output_verifier.py`) — a second, separate Claude
  call checks whether the draft reply's factual claims are actually supported by the RAG
  chunks that were retrieved for that turn, flagging (and logging) anything that looks
  fabricated. This was chosen as a practical, implementable interpretation of "no incorrect
  information": true world-fact-checking isn't tractable, but checking the reply against the
  specific knowledge base it was supposed to be grounded in is.

**Why guardrails fail open, not closed:** both classifiers default to the *safe* interpretation
on a malformed/empty response (e.g. the classifier itself errors or returns unparseable JSON)
rather than blocking the user — a guardrail-classifier hiccup should degrade to "flagged for
admin review" behavior, not "the whole product stops working." This trade-off (availability
over maximal strictness) was a deliberate call; revisit it if the product's risk tolerance
changes.

---

## 9. RAG chunking granularity

**Decision: Chunk each credit card into 4–6 facet-level pieces (overview, fees, rewards,
perks, eligibility) rather than one chunk per card.**

**Why:** a single "one blob per card" chunk would force every retrieval to pull in a card's
entire profile even when the user asked a narrow question (e.g. "what's the annual fee?"),
diluting relevance and burning more context-window budget per retrieved chunk. Facet-level
chunking means a fee-specific question retrieves fee-specific chunks across multiple
candidate cards, which is both more precise and cheaper. The trade-off is more chunks to
embed/store per card (~5x), which was judged negligible at this dataset size.

---

## 10. Main chat model: switched to OpenAI gpt-4o-mini

**Decision: the main conversational agent (the streamed advisor replies the user actually
talks to) runs on OpenAI `gpt-4o-mini` (`app/agent/openai_client.py`), not Claude.**

Options considered:
- **OpenAI gpt-4o-mini (chosen)** — the highest-volume LLM call in the product (every user
  turn, potentially up to 20 per conversation) on a materially cheaper model.
- Keep the original Claude model for chat (as built initially, see the now-superseded
  "Anthropic + OpenAI + ElevenLabs" call in §2) — better reasoning ceiling, but at a per-turn
  cost that doesn't fit this product's affordability target given how often this call fires.

**Why chosen over the alternative:** this was a direct, explicit user requirement
("ensure openai 4o mini model is being used for chatting as that is affordable") — the chat
turn is by far the most frequently invoked LLM call in the system (every message, both
directions, vs. guardrails/judge which run once or twice per conversation), so it's where
model cost matters most. Anthropic is kept for the guardrail classifiers and the LLM-judge
(§8, §11 below), where call volume is much lower and strict instruction-following on a
constrained JSON-output task matters more than raw cost. The provider-wrapper pattern
established in §2 (`app/agent/claude_client.py`, now joined by `app/agent/openai_client.py`
with a matching `system`/`messages` signature) meant this swap was a two-line change in
`app/agent/orchestrator.py` — the orchestrator itself doesn't know or care which provider is
generating the reply.

---

## 11. Anthropic-unavailable fallback: OpenAI gpt-4o-mini

**Decision: if Anthropic is unavailable — no `ANTHROPIC_API_KEY` configured, or the API call
itself fails (auth error, rate limit, outage) — the guardrail classifiers and the LLM-judge
transparently fall back to OpenAI gpt-4o-mini instead of failing outright.**

Options considered:
- **Fall back to OpenAI gpt-4o-mini (chosen)** — implemented once, centrally, in
  `app/agent/claude_client.complete_json` (the single entrypoint both guardrails and the judge
  call through), so no per-caller logic is needed.
- Let Anthropic failures propagate — simpler, but combined with the guardrails' existing
  fail-open-on-malformed-JSON behavior (§8), an Anthropic outage would either silently disable
  guardrails (bad) or hard-fail chat turns entirely (worse), depending on where the exception
  surfaced.
- Retry Anthropic with backoff instead of switching providers — doesn't help when the root
  cause is a missing/invalid API key rather than a transient failure, which is the more likely
  case during development/deployment.

**Why chosen over the alternatives:** with the main chat agent already running on OpenAI
(§10), the app already depends on an OpenAI key being present and working — so falling back to
a provider the app already requires, rather than introducing a new failure mode, costs nothing
extra operationally. This keeps guardrails and judge scoring functioning (in "OpenAI-only"
mode) even if Anthropic credentials are never configured at all, which is a reasonable
deployment shape for a cost-conscious setup. The fallback only engages when Anthropic is
actually unavailable — it doesn't change guardrail/judge behavior at all when both providers
are configured and healthy.

---

## 12. Bug fixes found during the first live run-through

Getting the app running end-to-end for the first time (real Postgres, real API keys, real
browser) surfaced three real bugs that unit tests and import checks hadn't caught, since none
of them exercise a live database, a live bcrypt hash, or a live browser `fetch` stream. Recorded
here rather than just in commit messages, because each one reflects a class of bug worth
watching for elsewhere in the codebase too.

**12.1 — `passlib` + `bcrypt>=4.1` incompatibility.** Seeding the admin account crashed with
`ValueError: password cannot be longer than 72 bytes` on a short, ordinary password. Root
cause: `passlib` (unmaintained since 2020) does an internal self-test with a long dummy string
that assumes bcrypt silently truncates passwords over 72 bytes — behavior `bcrypt` 4.1 removed.
**Fix:** pinned `bcrypt<4.1` in `requirements.txt`/`pyproject.toml`. This is a workaround, not a
real fix — the underlying incompatibility is in `passlib` itself. Revisit if `passlib` gets a
compatible release, or consider replacing it with a direct `bcrypt` call if this recurs.

**12.2 — `Settings.env_file` resolved against the wrong directory.** `.env` lives at the repo
root (matching `README.md`/`.env.example`), but `app/core/config.py` pointed
`SettingsConfigDict(env_file=".env")` — a **relative** path, resolved against whatever
directory the process happens to be launched from. Every documented way of running the backend
(`uvicorn` from `backend/`, `alembic` from `backend/`, `python -m app.seed.seed_cards` from
`backend/`) is run from `backend/`, not the repo root — so it was silently looking for
`backend/.env`, finding nothing, and falling back to empty-string defaults with **no error**,
which is what made this so easy to run into: `OPENAI_API_KEY` read as unset even after being
correctly filled in at the repo root. **Fix:** anchor the `.env` path to `config.py`'s own file
location (`Path(__file__).resolve().parents[3] / ".env"`) instead of `cwd`, so it resolves
correctly regardless of where a command is launched from. Doesn't affect Docker, where env vars
come from `docker-compose`'s `env_file:`/`environment:` directives directly into the process
environment rather than through this file lookup at all.

**12.3 — SSE line-ending mismatch broke frontend streaming entirely.** The chat UI would send a
message and the assistant bubble would sit on the `…` placeholder forever, even though the
backend logged a real `200 OK` for the request. Root cause: `useChatStream.ts` parsed SSE event
boundaries with `buffer.split("\n\n")`, but `sse-starlette` (over uvicorn, on this stack) emits
`\r\n\r\n` as the blank-line separator between events — a plain-`\n\n` split never matched a
single event boundary, so every chunk just accumulated in `buffer` indefinitely and was
silently discarded once the stream closed (`if (done) break;` with no flush of the remaining
buffer). This is a good example of a bug that's invisible to `curl`-based testing (the terminal
happily displays `\r\n` as a normal line break) and only shows up against a real browser
`fetch()` reader, which treats it as literal bytes. **Fix:** normalize `\r\n` → `\n` immediately
after decoding each chunk, before splitting — the SSE spec permits `\r\n`, `\r`, or `\n` as line
terminators, so normalizing at the point of decode is the robust fix rather than guessing which
one a given server/library combination will emit.

**Process note:** all three were found by actually running the full stack end-to-end (local
Postgres, real keys, real browser) rather than by code review — a reminder that this project's
test suite (guardrail logic, RAG chunking) intentionally mocks out LLM calls and never touches
a live DB or browser, so it can't catch this category of bug. Worth doing a live run-through
like this again after any change to `config.py`, auth/password handling, or the SSE streaming
path specifically.

---

## 13. Production deployment target: Render

**Decision: Render, via a Blueprint (`render.yaml`) provisioning three services — a free
Postgres database, and the backend/frontend deployed from their existing Dockerfiles.**

§4 deliberately deferred this until the app was built and validated locally; that validation
happened (first live run-through, §12), so this is the point where a real target got picked.

Options considered:
- **Render (chosen)** — Docker-native (deploys straight from `backend/Dockerfile` and
  `frontend/Dockerfile`, no separate prod build system), supports long-lived WebSocket
  connections (required for the voice pipeline, `app/voice/ws_handler.py` — rules out
  serverless/edge platforms), managed Postgres with the `pgvector` extension available
  (`CREATE EXTENSION vector`, no schema changes needed for the existing `vector(1536)` +
  HNSW-indexed `card_chunks` table). Free tier available for both the DB and both web services.
- **Railway** — near-identical fit (Docker-native, WebSocket support, pgvector via managed
  Postgres); not chosen only because Render's Blueprint format and docs were the more direct
  path from the existing Dockerfiles, not because of any real technical gap. A reasonable
  swap if preferred.
- **AWS/GCP/Azure** — more control and scale headroom, but real setup cost (VPC, a
  pgvector-capable managed Postgres, container hosting, secrets manager) before a single
  request is served — not worth it for a project whose current goal is to learn the deployment
  process itself, not to size for production traffic.

**Free-tier tradeoff, explicit:** Render's free Postgres expires 30 days after creation (14-day
grace period, then deletion); free web services spin down after 15 minutes idle (~30–60s cold
start on the next request). Accepted deliberately — this deployment's purpose is learning
Docker/deployment mechanics, not staying up continuously, so recreating + re-seeding the DB
when it expires is a fine tradeoff against the $6/mo minimum for a persistent Render Postgres
instance. Revisit if this ever needs to stay up for real users.

**Code change this required:** the frontend previously hardcoded same-origin `/api` for REST
calls and the WebSocket, relying on a proxy sitting in front of both services (true in dev via
Vite's proxy, and implicitly in Docker Compose). Render deploys the frontend and backend as two
separate services with two separate URLs, so this became configurable via
`VITE_API_BASE_URL`/`WS_BASE` (new `frontend/src/api/config.ts`), falling back to the old
same-origin behavior when unset — local dev and Docker Compose are unaffected.

**Not obviously encodable in the Blueprint:** Render's `fromService` env var references don't
expose a service's full public HTTPS URL (only private-network `host`/`port`), so
`CORS_ORIGINS` (backend) and `VITE_API_BASE_URL` (frontend) couldn't be wired automatically
between the two services. They're `sync: false` in `render.yaml` instead — Render prompts for
them once at Blueprint creation — relying on the fact that Render derives each service's URL
from its `name` in the Blueprint, so the values are predictable in advance of either service
actually existing. See `README.md` "Deploying to production" for the full walkthrough.

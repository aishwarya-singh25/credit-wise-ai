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

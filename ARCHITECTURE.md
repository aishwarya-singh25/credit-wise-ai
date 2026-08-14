# CreditWise AI — System Architecture

A technical reference for reviewers: components, request flow, and data model. Diagrams here
are [Mermaid](https://mermaid.js.org/) and render natively on GitHub — no external tooling
needed to view this file.

See [README.md](README.md) for setup/run instructions and [DECISIONS.md](DECISIONS.md) for the
reasoning behind these choices.

## Overview

The backend is a single stateless FastAPI service. It has no in-memory session state — every
conversation, message, guardrail event, and judge score lives in Postgres, so the service can
scale horizontally without sticky sessions. One orchestrator function
(`handle_user_turn` in `backend/app/agent/orchestrator.py`) drives every turn of the
conversation regardless of whether it arrived over text (SSE) or voice (WebSocket) — that
shared core is the throughline of the diagrams below.

## System & deployment topology

The frontend is a static SPA — it serves the app shell once, then gets out of the way. Every
chat request after that goes **directly from the browser to the backend**, not through the
frontend server. That's a deliberate decoupling (see `frontend/src/api/config.ts`): it's what
lets the two be deployed, scaled, and versioned as independent Render services rather than one
unit.

```mermaid
flowchart TB
    Browser["Browser<br/>chat + admin UI"]
    Frontend["Frontend<br/>React + Vite SPA, static build<br/>Render: creditwise-frontend"]
    Backend["Backend<br/>FastAPI, async<br/>Render: creditwise-backend"]
    DB[("Postgres + pgvector<br/>Render: creditwise-db<br/>HNSW index")]
    OpenAI["OpenAI<br/>chat · embeddings · Whisper"]
    Anthropic["Anthropic<br/>guardrails · judge"]
    ElevenLabs["ElevenLabs<br/>text-to-speech"]

    Browser -- "HTTPS, loads SPA once" --> Frontend
    Browser -- "REST + SSE (chat) / WSS (voice)" --> Backend
    Backend -- "asyncpg" --> DB
    Backend -- "streamed completion, embeddings, STT" --> OpenAI
    Backend -- "input filter, groundedness, judge" --> Anthropic
    Backend -- "sentence-chunked audio (voice only)" --> ElevenLabs
    Anthropic -. "fallback on error/timeout" .-> OpenAI
```

All three services deploy from Docker images (`render.yaml`) as independent Render services;
the frontend never proxies API traffic, it only serves the compiled app.

## A single text chat turn

This is what `handle_user_turn` actually does, in order. It's a single generator that yields
small events (`token`, `guardrail`, `done`) which the API layer forwards as SSE — the function
has no idea it's talking to an HTTP stream. Two guardrails can end the turn early without ever
calling the model; a third can flag a reply after generation without blocking it. Reply tokens
are forwarded to the client as `token` SSE events as they're generated, concurrently with the
step shown below, not after it completes.

```mermaid
flowchart TD
    A(["User sends a message<br/>POST /chat/{id}/message"]) --> B{"Turn limit reached?"}
    B -- yes --> B1["Wrap-up message sent<br/>status → terminated_turn_limit"] --> Z1(["SSE stream ends"])
    B -- no --> C["Input guardrail<br/>Claude classifies intent<br/>(fallback: gpt-4o-mini)"]
    C --> D{"Unsafe input?"}
    D -- yes --> D1["Refusal message returned<br/>guardrail_event, severity: high"] --> Z2(["SSE stream ends"])
    D -- no --> E["RAG retrieval<br/>embed query, cosine search top-k<br/>over card_chunks (HNSW)"]
    E --> F["Generate reply<br/>gpt-4o-mini, streamed token-by-token"]
    F --> G["Output guardrail<br/>groundedness vs. retrieved context"]
    G --> H{"Response ungrounded?"}
    H -- yes --> H1["Flag guardrail_event<br/>severity: medium — reply still sent"] --> I
    H -- no --> I["Persist turn<br/>message + citations → Postgres"]
    I --> J(["SSE 'done' event → client"])
    I -. "background task, if conversation ended" .-> K["LLM-judge evaluation"]
```

Guardrail checks run cheapest first — turn limit and input safety can end a turn before a
single model token is generated.

## What changes for voice

Voice reuses the exact same `handle_user_turn` pipeline from the diagram above — nothing about
guardrails, retrieval, or generation is duplicated (see `backend/app/voice/ws_handler.py`).
What's different is entirely in how a turn starts and ends: audio in through VAD + Whisper,
audio out through sentence-chunked TTS, all multiplexed over one long-lived WebSocket instead
of one SSE stream per message.

```mermaid
flowchart LR
    Mic["Mic capture<br/>16kHz PCM16 frames<br/>over WebSocket"] --> VAD["VAD<br/>buffers until end of utterance"]
    VAD --> STT["Whisper STT<br/>transcribes utterance"]
    STT -- "transcript text" --> Core["Same turn pipeline as text<br/>guardrails → RAG → generation<br/>(see previous diagram)"]
    Core --> TTS["Sentence-chunked TTS<br/>ElevenLabs, per completed sentence"]
    TTS --> Out(["Streamed back over WS:<br/>token / guardrail / done JSON<br/>+ binary audio chunks"])
    Out -. "loop: next utterance" .-> Mic
```

## Data model

Everything a turn touches is relational, not cached in memory — this is what makes the backend
safely stateless. Key fields only. Not shown: `AdminUser`, which only backs dashboard login and
has no foreign keys into conversation data.

```mermaid
erDiagram
    CREDIT_CARD ||--o{ CARD_CHUNK : "has"
    CONVERSATION ||--o{ MESSAGE : "has"
    MESSAGE ||--o{ MESSAGE_CITATION : "has"
    CARD_CHUNK ||--o{ MESSAGE_CITATION : "cited by"
    CONVERSATION ||--o{ GUARDRAIL_EVENT : "has"
    CONVERSATION ||--o| JUDGE_EVALUATION : "scored by, post-conversation"

    CREDIT_CARD {
        uuid id
        string name
        string issuer
        numeric annual_fee
    }
    CARD_CHUNK {
        uuid id
        uuid card_id
        string chunk_type
        vector embedding "1536-dim"
    }
    CONVERSATION {
        uuid id
        string session_id
        string channel
        string status
        int turn_count
    }
    MESSAGE {
        uuid id
        uuid conversation_id
        string role
        text content
        int latency_ms
    }
    MESSAGE_CITATION {
        uuid message_id
        uuid card_chunk_id
        float relevance_score
    }
    GUARDRAIL_EVENT {
        uuid id
        uuid conversation_id
        string type
        string severity
    }
    JUDGE_EVALUATION {
        uuid conversation_id
        float groundedness
        float helpfulness
        float safety
    }
```

## Guardrails & reliability

- **Turn limit** — a hard server-side cap (20 exchanges by default) enforced from
  `conversation.turn_count`, not client state, so it can't be bypassed by replaying old
  requests.
- **Input filter** — classifies harmful or out-of-scope requests before any retrieval or
  generation cost is spent.
- **Output verifier** — checks the generated reply against the retrieved context and flags
  unsupported claims. It fails open: an ungrounded reply is logged and shown to admins, not
  blocked from the user — availability over false positives.
- **Fallback chain** — guardrail and judge calls run on Anthropic Claude by default; on error,
  timeout, or a missing key, they fail over to OpenAI gpt-4o-mini automatically. A single
  provider outage doesn't take down the request path.
- **LLM-as-judge** — runs as a `BackgroundTasks` job after a conversation ends, scoring
  groundedness/helpfulness/safety with a written rationale. It never blocks the user-facing
  response.

## Tech stack

| Layer | Technology | Role |
|---|---|---|
| Frontend | React · TypeScript · Vite | Chat UI (text/voice), admin dashboard; hand-written CSS, no UI framework. |
| Backend | FastAPI · SQLAlchemy (async) · asyncpg | Single async service, no in-memory session state. |
| Database | PostgreSQL 16 · pgvector | Relational data + vector similarity search (HNSW index). |
| Chat model | OpenAI gpt-4o-mini | Primary agent, streamed generation — cost-optimized. |
| Guardrails / judge | Anthropic Claude → OpenAI fallback | Input safety, output groundedness, post-conversation scoring. |
| Embeddings | OpenAI text-embedding-3-small | 1536-dim vectors for RAG retrieval. |
| Speech-to-text | OpenAI Whisper | Transcribes voice utterances server-side. |
| Text-to-speech | ElevenLabs | Streamed, sentence-chunked reply audio. |
| Transport | SSE (text) · WebSocket (voice) | Streamed responses over both channels. |
| Auth | JWT cookie session | Admin dashboard only — chat is unauthenticated, session-scoped. |
| Migrations | Alembic | Schema versioning, run as a pre-deploy step. |
| Containers / deploy | Docker · Render Blueprint | Three independent services from one repo. |

## Deployment notes

Deployed to Render from `render.yaml` as three services matching the topology diagram above —
each built from the same Dockerfile used locally, so there's no separate prod build path to
drift out of sync.

- **Provisioning** — Postgres, backend, and frontend all come up from a single Blueprint apply,
  no manual service setup.
- **Config** — `CORS_ORIGINS` and `VITE_API_BASE_URL` decouple the two services' URLs — no
  shared origin or reverse proxy assumption in production.
- **Free tier** — Postgres expires 30 days after creation; both web services cold-start after
  15 minutes idle. Accepted deliberately for this project's current stage — see
  [DECISIONS.md](DECISIONS.md) §13.

See [README.md](README.md) "Deploying to production" for the full setup walkthrough.

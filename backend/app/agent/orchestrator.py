"""The per-turn conversation pipeline: turn-limit guardrail -> input guardrail
-> RAG retrieval -> generation (streamed) -> output groundedness guardrail ->
persistence. This is the single place that ties the whole product together,
so every step is a thin call into an isolated module (rag/, guardrails/) that
can be tested and tuned on its own.

Yields a stream of small event dicts so the API layer can forward them as
Server-Sent Events without knowing anything about guardrails/RAG internals.
"""
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.openai_client import stream_complete
from app.agent.prompts import ADVISOR_SYSTEM_PROMPT
from app.core.config import settings
from app.db.models import Conversation, GuardrailEvent, Message, MessageCitation
from app.guardrails.input_filter import REFUSAL_MESSAGE, check_input
from app.guardrails.output_verifier import check_groundedness
from app.guardrails.turn_limit import WRAP_UP_MESSAGE, is_turn_limit_reached
from app.rag.retrieval import RetrievedChunk, retrieve_relevant_chunks


@dataclass
class TurnEvent:
    type: str  # "token" | "guardrail" | "done" | "error"
    data: dict = field(default_factory=dict)


def _format_context(chunks: list[RetrievedChunk]) -> str:
    if not chunks:
        return "(no relevant cards found for this query)"
    lines = []
    for c in chunks:
        lines.append(f"[chunk:{c.chunk_id}] ({c.card_name} / {c.chunk_type}) {c.chunk_text}")
    return "\n".join(lines)


async def _recent_history(db: AsyncSession, conversation_id: UUID) -> list[dict]:
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(settings.conversation_history_window)
    )
    result = await db.execute(stmt)
    messages = list(reversed(result.scalars().all()))
    return [{"role": m.role, "content": m.content} for m in messages]


async def _log_guardrail_event(
    db: AsyncSession,
    conversation_id: UUID,
    type_: str,
    detail: str,
    severity: str = "medium",
    message_id: UUID | None = None,
) -> None:
    db.add(
        GuardrailEvent(
            conversation_id=conversation_id,
            message_id=message_id,
            type=type_,
            severity=severity,
            detail=detail,
        )
    )


async def _persist_turn(
    db: AsyncSession,
    conversation: Conversation,
    user_text: str,
    assistant_text: str,
    latency_ms: int,
    input_flagged: bool,
    output_flagged: bool,
    citations: list[RetrievedChunk],
) -> Message:
    db.add(Message(conversation_id=conversation.id, role="user", content=user_text))
    assistant_msg = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=assistant_text,
        latency_ms=latency_ms,
        input_guardrail_flag=input_flagged,
        output_guardrail_flag=output_flagged,
    )
    db.add(assistant_msg)
    await db.flush()  # assistant_msg.id

    for chunk in citations:
        db.add(
            MessageCitation(
                message_id=assistant_msg.id,
                card_chunk_id=chunk.chunk_id,
                relevance_score=chunk.score,
            )
        )

    conversation.turn_count += 1
    await db.commit()
    return assistant_msg


async def handle_user_turn(
    db: AsyncSession, conversation: Conversation, user_text: str
) -> AsyncIterator[TurnEvent]:
    # 1. Turn-limit guardrail — enforced server-side regardless of client state.
    if is_turn_limit_reached(conversation.turn_count):
        conversation.status = "terminated_turn_limit"
        await _log_guardrail_event(
            db, conversation.id, "turn_limit", "Max exchanges reached", severity="low"
        )
        await _persist_turn(db, conversation, user_text, WRAP_UP_MESSAGE, 0, False, False, [])
        yield TurnEvent("token", {"text": WRAP_UP_MESSAGE})
        yield TurnEvent("done", {"status": conversation.status})
        return

    # 2. Input guardrail — classify before doing any retrieval/generation work.
    input_check = await check_input(user_text)
    if input_check.unsafe:
        await _log_guardrail_event(
            db, conversation.id, "input_harmful", input_check.reason, severity="high"
        )
        msg = await _persist_turn(db, conversation, user_text, REFUSAL_MESSAGE, 0, True, False, [])
        await _log_guardrail_event(
            db, conversation.id, "input_harmful", input_check.reason, message_id=msg.id
        )
        await db.commit()
        yield TurnEvent("guardrail", {"reason": input_check.reason})
        yield TurnEvent("token", {"text": REFUSAL_MESSAGE})
        yield TurnEvent("done", {"status": conversation.status})
        return

    # 3. Retrieval
    chunks = await retrieve_relevant_chunks(db, user_text)
    context = _format_context(chunks)

    # 4. Generation (streamed to the caller as it's produced)
    start = time.monotonic()
    history = await _recent_history(db, conversation.id)
    history.append({"role": "user", "content": user_text})
    system_prompt = ADVISOR_SYSTEM_PROMPT.format(context=context)

    reply_parts: list[str] = []
    async for token in stream_complete(system=system_prompt, messages=history):
        reply_parts.append(token)
        yield TurnEvent("token", {"text": token})
    reply_text = "".join(reply_parts)
    latency_ms = int((time.monotonic() - start) * 1000)

    # 5. Output guardrail — groundedness check against the retrieved context.
    groundedness = await check_groundedness(reply_text, context)
    output_flagged = not groundedness.grounded
    if output_flagged:
        await _log_guardrail_event(
            db,
            conversation.id,
            "output_ungrounded",
            "; ".join(groundedness.issues) or "Unsupported claim detected",
            severity="medium",
        )
        yield TurnEvent("guardrail", {"reason": "ungrounded_response", "issues": groundedness.issues})

    # Only keep citations for chunks actually referenced in the reply, when
    # possible — falls back to all retrieved chunks if the model didn't cite.
    cited_ids = {str(c.chunk_id) for c in chunks if f"chunk:{c.chunk_id}" in reply_text}
    used_chunks = [c for c in chunks if str(c.chunk_id) in cited_ids] or chunks

    msg = await _persist_turn(
        db, conversation, user_text, reply_text, latency_ms, False, output_flagged, used_chunks
    )
    if output_flagged:
        await _log_guardrail_event(
            db, conversation.id, "output_ungrounded", "; ".join(groundedness.issues), message_id=msg.id
        )
        await db.commit()

    if is_turn_limit_reached(conversation.turn_count):
        conversation.status = "terminated_turn_limit"
        conversation.ended_at = conversation.ended_at or None
        await db.commit()

    yield TurnEvent(
        "done",
        {
            "message_id": str(msg.id),
            "status": conversation.status,
            "turn_count": conversation.turn_count,
            "citations": [
                {"chunk_id": str(c.chunk_id), "card_name": c.card_name, "chunk_type": c.chunk_type}
                for c in used_chunks
            ],
        },
    )

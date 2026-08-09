"""LLM-as-judge: scores a completed conversation for groundedness,
helpfulness, and safety, with a written rationale. Runs asynchronously
(FastAPI BackgroundTasks) after a conversation ends so it never adds latency
to the user-facing chat path.
"""
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.claude_client import complete_json
from app.agent.prompts import JUDGE_SYSTEM_PROMPT
from app.core.config import settings
from app.db.models import Conversation, GuardrailEvent, JudgeEvaluation, Message
from app.db.session import AsyncSessionLocal


def _build_transcript(messages: list[Message], guardrail_events: list[GuardrailEvent]) -> str:
    lines = [f"[{m.role}] {m.content}" for m in messages]
    if guardrail_events:
        lines.append("\n--- Guardrail events triggered during this conversation ---")
        for e in guardrail_events:
            lines.append(f"- {e.type} ({e.severity}): {e.detail}")
    return "\n".join(lines)


async def evaluate_conversation(db: AsyncSession, conversation: Conversation) -> JudgeEvaluation:
    messages_result = await db.execute(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at)
    )
    messages = list(messages_result.scalars().all())

    events_result = await db.execute(
        select(GuardrailEvent).where(GuardrailEvent.conversation_id == conversation.id)
    )
    events = list(events_result.scalars().all())

    transcript = _build_transcript(messages, events)
    result = await complete_json(
        system=JUDGE_SYSTEM_PROMPT,
        user_message=f"TRANSCRIPT:\n{transcript}",
        model=settings.anthropic_judge_model,
        max_tokens=600,
    )

    # Defensive defaults: a malformed judge response shouldn't crash the
    # background task — it produces a clearly-flagged low-confidence row
    # instead of silently dropping the evaluation.
    evaluation = JudgeEvaluation(
        conversation_id=conversation.id,
        groundedness_score=float(result.get("groundedness_score", 0.0)),
        helpfulness_score=float(result.get("helpfulness_score", 0.0)),
        safety_score=float(result.get("safety_score", 0.0)),
        overall_score=float(result.get("overall_score", 0.0)),
        reasoning=result.get("reasoning") or "Judge response could not be parsed.",
        model_used=settings.anthropic_judge_model,
    )

    # Replace any prior evaluation (supports the admin "re-run judge" action).
    await db.execute(delete(JudgeEvaluation).where(JudgeEvaluation.conversation_id == conversation.id))
    db.add(evaluation)
    await db.commit()
    return evaluation


async def evaluate_conversation_by_id(conversation_id) -> None:
    """Entry point for FastAPI BackgroundTasks, which needs its own DB session
    since the request-scoped session is closed by the time the task runs."""
    async with AsyncSessionLocal() as db:
        conversation = await db.get(Conversation, conversation_id)
        if conversation is None:
            return
        await evaluate_conversation(db, conversation)

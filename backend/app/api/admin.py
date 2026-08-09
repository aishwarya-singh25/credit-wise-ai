"""Admin API: conversation analytics, transcript drill-down (with citations
and guardrail flags), judge re-run, and basic card CRUD. Everything here
requires an authenticated admin session (see api/deps.require_admin)."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import cast, Date, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, require_admin
from app.db.models import (
    Conversation,
    CreditCard,
    GuardrailEvent,
    JudgeEvaluation,
    Message,
)
from app.judge.llm_judge import evaluate_conversation
from app.schemas.admin import (
    CardOut,
    ConversationListItemOut,
    GuardrailEventOut,
    JudgeEvaluationOut,
    MetricsOverviewOut,
)
from app.schemas.chat import ConversationOut

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/metrics/overview", response_model=MetricsOverviewOut)
async def metrics_overview(db: AsyncSession = Depends(get_db)):
    total = (await db.execute(select(func.count(Conversation.id)))).scalar_one()
    active = (
        await db.execute(select(func.count(Conversation.id)).where(Conversation.status == "active"))
    ).scalar_one()
    avg_turns = (await db.execute(select(func.avg(Conversation.turn_count)))).scalar_one() or 0.0

    avg_judge = (await db.execute(select(func.avg(JudgeEvaluation.overall_score)))).scalar_one()

    convo_with_guardrail = (
        await db.execute(select(func.count(func.distinct(GuardrailEvent.conversation_id))))
    ).scalar_one()
    guardrail_rate = (convo_with_guardrail / total) if total else 0.0

    avg_latency = (
        await db.execute(select(func.avg(Message.latency_ms)).where(Message.role == "assistant"))
    ).scalar_one()

    voice_count = (
        await db.execute(select(func.count(Conversation.id)).where(Conversation.channel == "voice"))
    ).scalar_one()
    text_count = total - voice_count

    since = datetime.now(timezone.utc) - timedelta(days=14)
    per_day_rows = (
        await db.execute(
            select(cast(Conversation.started_at, Date), func.count(Conversation.id))
            .where(Conversation.started_at >= since)
            .group_by(cast(Conversation.started_at, Date))
            .order_by(cast(Conversation.started_at, Date))
        )
    ).all()

    return MetricsOverviewOut(
        total_conversations=total,
        active_conversations=active,
        avg_turns=round(float(avg_turns), 2),
        avg_overall_judge_score=round(float(avg_judge), 2) if avg_judge is not None else None,
        guardrail_trigger_rate=round(guardrail_rate, 3),
        avg_response_latency_ms=round(float(avg_latency), 1) if avg_latency is not None else None,
        voice_conversations=voice_count,
        text_conversations=text_count,
        conversations_per_day=[{"date": str(d), "count": c} for d, c in per_day_rows],
    )


@router.get("/conversations", response_model=list[ConversationListItemOut])
async def list_conversations(
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    status_filter: str | None = Query(default=None, alias="status"),
):
    stmt = select(Conversation).order_by(Conversation.started_at.desc()).limit(limit).offset(offset)
    if status_filter:
        stmt = stmt.where(Conversation.status == status_filter)
    conversations = (await db.execute(stmt)).scalars().all()

    items = []
    for c in conversations:
        judge = (
            await db.execute(
                select(JudgeEvaluation.overall_score).where(JudgeEvaluation.conversation_id == c.id)
            )
        ).scalar_one_or_none()
        guardrail_count = (
            await db.execute(
                select(func.count(GuardrailEvent.id)).where(GuardrailEvent.conversation_id == c.id)
            )
        ).scalar_one()
        items.append(
            ConversationListItemOut(
                id=c.id,
                session_id=c.session_id,
                channel=c.channel,
                status=c.status,
                turn_count=c.turn_count,
                started_at=c.started_at,
                ended_at=c.ended_at,
                overall_judge_score=judge,
                guardrail_event_count=guardrail_count,
            )
        )
    return items


@router.get("/conversations/{conversation_id}")
async def get_conversation_detail(conversation_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(
            selectinload(Conversation.messages).selectinload(Message.citations),
            selectinload(Conversation.guardrail_events),
            selectinload(Conversation.judge_evaluation),
        )
    )
    conversation = (await db.execute(stmt)).scalar_one_or_none()
    if not conversation:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")

    return {
        "conversation": ConversationOut.model_validate(conversation, from_attributes=True),
        "guardrail_events": [
            GuardrailEventOut.model_validate(e, from_attributes=True) for e in conversation.guardrail_events
        ],
        "judge_evaluation": (
            JudgeEvaluationOut.model_validate(conversation.judge_evaluation, from_attributes=True)
            if conversation.judge_evaluation
            else None
        ),
    }


@router.post("/conversations/{conversation_id}/rejudge", response_model=JudgeEvaluationOut)
async def rejudge_conversation(conversation_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    conversation = await db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    evaluation = await evaluate_conversation(db, conversation)
    return evaluation


@router.get("/cards", response_model=list[CardOut])
async def list_cards(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(CreditCard).order_by(CreditCard.name))
    return result.scalars().all()

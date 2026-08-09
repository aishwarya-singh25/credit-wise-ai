"""Public chat API: create a conversation, send a message and stream the
reply back over Server-Sent Events. No auth — this is the consumer-facing
surface; conversations are scoped by an opaque session_id the frontend
generates and stores (e.g. in localStorage)."""
import json
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.agent.orchestrator import handle_user_turn
from app.api.deps import get_db
from app.core.config import settings
from app.db.models import Conversation
from app.judge.llm_judge import evaluate_conversation_by_id
from app.schemas.chat import ConversationOut, CreateSessionResponse, SendMessageRequest

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/session", response_model=CreateSessionResponse)
async def create_session(
    channel: str = Query(default="text", pattern="^(text|voice)$"),
    db: AsyncSession = Depends(get_db),
):
    conversation = Conversation(session_id=str(uuid.uuid4()), channel=channel)
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return CreateSessionResponse(
        conversation_id=conversation.id,
        status=conversation.status,
        max_exchanges=settings.max_exchanges_per_conversation,
    )


@router.get("/{conversation_id}", response_model=ConversationOut)
async def get_conversation(conversation_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    conversation = await db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    # Trigger lazy-load of messages within an active session context.
    await db.refresh(conversation, attribute_names=["messages"])
    return conversation


@router.post("/{conversation_id}/message")
async def send_message(
    conversation_id: uuid.UUID,
    payload: SendMessageRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    conversation = await db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    if conversation.status not in ("active",):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Conversation is {conversation.status}")

    async def event_stream():
        ended = False
        async for event in handle_user_turn(db, conversation, payload.content):
            if event.type == "done" and event.data.get("status") != "active":
                ended = True
            yield {"event": event.type, "data": json.dumps(event.data)}
        if ended:
            background_tasks.add_task(evaluate_conversation_by_id, conversation.id)

    return EventSourceResponse(event_stream())


@router.post("/{conversation_id}/end")
async def end_conversation(
    conversation_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, timezone

    conversation = await db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    if conversation.status == "active":
        conversation.status = "completed"
        conversation.ended_at = datetime.now(timezone.utc)
        await db.commit()
        background_tasks.add_task(evaluate_conversation_by_id, conversation.id)
    return {"status": conversation.status}

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class CreateSessionResponse(BaseModel):
    conversation_id: UUID
    status: str
    max_exchanges: int


class SendMessageRequest(BaseModel):
    content: str


class CitationOut(BaseModel):
    chunk_id: UUID
    card_name: str
    chunk_type: str


class MessageOut(BaseModel):
    id: UUID
    role: str
    content: str
    created_at: datetime
    input_guardrail_flag: bool
    output_guardrail_flag: bool
    citations: list[CitationOut] = []

    class Config:
        from_attributes = True


class ConversationOut(BaseModel):
    id: UUID
    session_id: str
    channel: str
    status: str
    turn_count: int
    started_at: datetime
    ended_at: datetime | None
    messages: list[MessageOut] = []

    class Config:
        from_attributes = True

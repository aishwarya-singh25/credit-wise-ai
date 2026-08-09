from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class LoginRequest(BaseModel):
    email: str
    password: str


class AdminMeOut(BaseModel):
    email: str


class MetricsOverviewOut(BaseModel):
    total_conversations: int
    active_conversations: int
    avg_turns: float
    avg_overall_judge_score: float | None
    guardrail_trigger_rate: float  # fraction of conversations with >=1 guardrail event
    avg_response_latency_ms: float | None
    voice_conversations: int
    text_conversations: int
    conversations_per_day: list[dict]  # [{date: "2026-08-01", count: 5}, ...]


class ConversationListItemOut(BaseModel):
    id: UUID
    session_id: str
    channel: str
    status: str
    turn_count: int
    started_at: datetime
    ended_at: datetime | None
    overall_judge_score: float | None
    guardrail_event_count: int

    class Config:
        from_attributes = True


class GuardrailEventOut(BaseModel):
    id: UUID
    message_id: UUID | None
    type: str
    severity: str
    detail: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class JudgeEvaluationOut(BaseModel):
    groundedness_score: float
    helpfulness_score: float
    safety_score: float
    overall_score: float
    reasoning: str
    model_used: str
    evaluated_at: datetime

    class Config:
        from_attributes = True


class CardOut(BaseModel):
    id: UUID
    name: str
    issuer: str
    annual_fee: float

    class Config:
        from_attributes = True

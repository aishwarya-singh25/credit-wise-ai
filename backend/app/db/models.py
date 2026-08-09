"""SQLAlchemy ORM models — the full schema described in the project plan:
credit card knowledge base (+ RAG chunks/embeddings), conversations/messages,
citations, guardrail events, judge evaluations, and admin users.
"""
import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    JSON,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


# ---------------------------------------------------------------------------
# Credit card knowledge base
# ---------------------------------------------------------------------------
class CreditCard(Base):
    __tablename__ = "credit_cards"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    issuer: Mapped[str] = mapped_column(String(120), nullable=False)
    network: Mapped[str] = mapped_column(String(50), nullable=True)
    annual_fee: Mapped[float] = mapped_column(Float, default=0)
    apr_min: Mapped[float] = mapped_column(Float, nullable=True)
    apr_max: Mapped[float] = mapped_column(Float, nullable=True)
    reward_type: Mapped[str] = mapped_column(String(50), nullable=True)  # cashback/points/miles
    reward_summary: Mapped[str] = mapped_column(Text, nullable=True)
    signup_bonus: Mapped[str] = mapped_column(Text, nullable=True)
    credit_score_requirement: Mapped[str] = mapped_column(String(50), nullable=True)
    foreign_transaction_fee: Mapped[str] = mapped_column(String(50), nullable=True)
    best_for: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    raw_json: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    chunks: Mapped[list["CardChunk"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )


class CardChunk(Base):
    """A single retrievable RAG unit: one facet (fees, rewards, ...) of one card,
    rendered as natural language, with its embedding for vector search."""

    __tablename__ = "card_chunks"

    id: Mapped[uuid.UUID] = _uuid_pk()
    card_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("credit_cards.id", ondelete="CASCADE"))
    chunk_type: Mapped[str] = mapped_column(String(30), nullable=False)  # overview/fees/rewards/perks/eligibility
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.openai_embedding_dims))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    card: Mapped["CreditCard"] = relationship(back_populates="chunks")


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------
class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    channel: Mapped[str] = mapped_column(String(10), default="text")  # text | voice
    status: Mapped[str] = mapped_column(
        String(30), default="active"
    )  # active|completed|terminated_guardrail|terminated_turn_limit
    turn_count: Mapped[int] = mapped_column(Integer, default=0)
    user_meta: Mapped[dict] = mapped_column(JSON, default=dict)

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at"
    )
    guardrail_events: Mapped[list["GuardrailEvent"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )
    judge_evaluation: Mapped["JudgeEvaluation | None"] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", uselist=False
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = _uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    audio_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_guardrail_flag: Mapped[bool] = mapped_column(default=False)
    output_guardrail_flag: Mapped[bool] = mapped_column(default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    citations: Mapped[list["MessageCitation"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class MessageCitation(Base):
    """Links an assistant message to the card_chunks that were actually used to
    answer it — this is what the admin 'knowledge snippet used' view reads."""

    __tablename__ = "message_citations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    card_chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("card_chunks.id", ondelete="CASCADE")
    )
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0)

    message: Mapped["Message"] = relationship(back_populates="citations")
    card_chunk: Mapped["CardChunk"] = relationship()


class GuardrailEvent(Base):
    __tablename__ = "guardrail_events"

    id: Mapped[uuid.UUID] = _uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    type: Mapped[str] = mapped_column(String(30))  # input_harmful|output_ungrounded|turn_limit
    severity: Mapped[str] = mapped_column(String(20), default="medium")  # low|medium|high
    detail: Mapped[str] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversation: Mapped["Conversation"] = relationship(back_populates="guardrail_events")


class JudgeEvaluation(Base):
    __tablename__ = "judge_evaluations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), unique=True, index=True
    )
    groundedness_score: Mapped[float] = mapped_column(Float)
    helpfulness_score: Mapped[float] = mapped_column(Float)
    safety_score: Mapped[float] = mapped_column(Float)
    overall_score: Mapped[float] = mapped_column(Float)
    reasoning: Mapped[str] = mapped_column(Text)
    model_used: Mapped[str] = mapped_column(String(100))

    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversation: Mapped["Conversation"] = relationship(back_populates="judge_evaluation")


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------
class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

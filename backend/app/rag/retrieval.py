"""Vector retrieval over `card_chunks` using pgvector's cosine distance
operator. This is the single query the whole RAG pipeline depends on, so it
stays isolated and easy to unit test / tune (top_k, filters) independently of
the conversation orchestrator.
"""
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import CardChunk, CreditCard
from app.rag.embeddings import embed_text


@dataclass
class RetrievedChunk:
    chunk_id: UUID
    card_id: UUID
    card_name: str
    chunk_type: str
    chunk_text: str
    score: float  # similarity in [0, 1], higher = more relevant


async def retrieve_relevant_chunks(
    db: AsyncSession, query: str, top_k: int | None = None
) -> list[RetrievedChunk]:
    """Embed `query` and return the top_k most similar card chunks.

    pgvector's `<=>` operator returns cosine *distance* (0 = identical), so we
    convert to a similarity score (1 - distance) for a friendlier API/UI.
    """
    top_k = top_k or settings.rag_top_k
    query_embedding = await embed_text(query)

    distance = CardChunk.embedding.cosine_distance(query_embedding)
    stmt = (
        select(CardChunk, CreditCard.name, distance.label("distance"))
        .join(CreditCard, CreditCard.id == CardChunk.card_id)
        .order_by(distance)
        .limit(top_k)
    )
    result = await db.execute(stmt)

    chunks: list[RetrievedChunk] = []
    for card_chunk, card_name, dist in result.all():
        chunks.append(
            RetrievedChunk(
                chunk_id=card_chunk.id,
                card_id=card_chunk.card_id,
                card_name=card_name,
                chunk_type=card_chunk.chunk_type,
                chunk_text=card_chunk.chunk_text,
                score=max(0.0, 1.0 - dist),
            )
        )
    return chunks

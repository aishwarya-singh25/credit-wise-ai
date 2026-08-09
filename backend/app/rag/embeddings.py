"""Thin wrapper around the OpenAI embeddings API, with batching so seeding
(and any future bulk re-embedding) makes a handful of calls instead of one
per chunk."""
from functools import lru_cache

from openai import AsyncOpenAI

from app.core.config import settings

_BATCH_SIZE = 100


@lru_cache
def _get_client() -> AsyncOpenAI:
    # Lazy + cached, so importing this module never requires OPENAI_API_KEY
    # to already be set (see app.agent.claude_client for the same pattern).
    return AsyncOpenAI(api_key=settings.openai_api_key)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors: list[list[float]] = []
    for i in range(0, len(texts), _BATCH_SIZE):
        batch = texts[i : i + _BATCH_SIZE]
        response = await _get_client().embeddings.create(
            model=settings.openai_embedding_model,
            input=batch,
        )
        vectors.extend(item.embedding for item in response.data)
    return vectors


async def embed_text(text: str) -> list[float]:
    vectors = await embed_texts([text])
    return vectors[0]

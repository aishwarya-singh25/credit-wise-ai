"""Thin wrapper around the Anthropic SDK. Centralizing this makes it trivial
to swap models per use-case (main agent vs. cheap guardrail classifier vs.
judge) and to add retry/timeout policy in exactly one place.
"""
import json
from collections.abc import AsyncIterator
from functools import lru_cache

from anthropic import AsyncAnthropic

from app.core.config import settings


@lru_cache
def _get_client() -> AsyncAnthropic:
    # Lazy + cached: constructing the SDK client eagerly at import time would
    # crash the whole app on startup if ANTHROPIC_API_KEY isn't set yet (e.g.
    # local dev before .env is filled in, or import-time tooling/tests).
    return AsyncAnthropic(api_key=settings.anthropic_api_key)


async def complete(
    system: str,
    messages: list[dict],
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.4,
) -> str:
    response = await _get_client().messages.create(
        model=model or settings.anthropic_chat_model,
        system=system,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return "".join(block.text for block in response.content if block.type == "text")


async def stream_complete(
    system: str,
    messages: list[dict],
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.4,
) -> AsyncIterator[str]:
    async with _get_client().messages.stream(
        model=model or settings.anthropic_chat_model,
        system=system,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    ) as stream:
        async for text in stream.text_stream:
            yield text


async def complete_json(
    system: str,
    user_message: str,
    model: str | None = None,
    max_tokens: int = 300,
) -> dict:
    """Runs a low-temperature completion and parses a JSON object out of it.
    Used by the guardrail classifiers and the judge, which are instructed to
    reply with JSON only. Falls back to a conservative default on parse
    failure so a malformed classifier response never crashes the pipeline."""
    raw = await complete(
        system=system,
        messages=[{"role": "user", "content": user_message}],
        model=model,
        max_tokens=max_tokens,
        temperature=0,
    )
    try:
        start, end = raw.index("{"), raw.rindex("}") + 1
        return json.loads(raw[start:end])
    except (ValueError, json.JSONDecodeError):
        return {}

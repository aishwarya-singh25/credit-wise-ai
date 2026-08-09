"""Thin wrapper around the Anthropic SDK, used for the guardrail classifiers
and the LLM-judge (see DECISIONS.md §10 for why the main chat agent runs on
OpenAI gpt-4o-mini instead — app/agent/openai_client.py). Centralizing this
makes it trivial to swap models per use-case and to add retry/timeout policy
in exactly one place. Callers here always pass an explicit `model`
(anthropic_guardrail_model / anthropic_judge_model); the guardrail model is
used as the fallback default since it's the cheaper of the two.

If Anthropic is unavailable — no API key configured, or the call itself
fails (auth error, rate limit, outage) — `complete_json` transparently falls
back to OpenAI gpt-4o-mini so guardrails and the judge keep working instead
of hard-failing the whole pipeline. See DECISIONS.md §11.
"""
import json
import logging
from collections.abc import AsyncIterator
from functools import lru_cache

from anthropic import AsyncAnthropic

from app.core.config import settings

logger = logging.getLogger(__name__)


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
        model=model or settings.anthropic_guardrail_model,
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
        model=model or settings.anthropic_guardrail_model,
        system=system,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    ) as stream:
        async for text in stream.text_stream:
            yield text


def _extract_json_object(raw: str) -> dict:
    try:
        start, end = raw.index("{"), raw.rindex("}") + 1
        return json.loads(raw[start:end])
    except (ValueError, json.JSONDecodeError):
        return {}


async def complete_json(
    system: str,
    user_message: str,
    model: str | None = None,
    max_tokens: int = 300,
) -> dict:
    """Runs a low-temperature completion and parses a JSON object out of it.
    Used by the guardrail classifiers and the judge, which are instructed to
    reply with JSON only.

    Tries Anthropic first (skipped entirely if no API key is configured).
    If Anthropic is unavailable for any reason, falls back to OpenAI
    gpt-4o-mini rather than propagating the error — a provider outage or a
    missing key shouldn't take down guardrails/judging. Returns {} only if
    both providers fail or return unparseable output, which callers already
    treat as a conservative "fail open" default.
    """
    if settings.anthropic_api_key:
        try:
            raw = await complete(
                system=system,
                messages=[{"role": "user", "content": user_message}],
                model=model,
                max_tokens=max_tokens,
                temperature=0,
            )
            parsed = _extract_json_object(raw)
            if parsed:
                return parsed
            logger.warning("Anthropic call returned unparseable JSON, falling back to OpenAI")
        except Exception:
            logger.warning("Anthropic call failed, falling back to OpenAI gpt-4o-mini", exc_info=True)
    else:
        logger.info("ANTHROPIC_API_KEY not set, using OpenAI gpt-4o-mini instead")

    from app.agent.openai_client import complete as openai_complete  # local import: avoids a
    # module-load-time dependency between the two provider clients when only one is ever used.

    try:
        raw = await openai_complete(
            system=system,
            messages=[{"role": "user", "content": user_message}],
            model=settings.openai_chat_model,
            max_tokens=max_tokens,
            temperature=0,
        )
        return _extract_json_object(raw)
    except Exception:
        logger.error("OpenAI fallback call also failed", exc_info=True)
        return {}

"""Thin wrapper around the OpenAI SDK's chat completions API, used for the
main conversational agent (gpt-4o-mini — chosen for cost: see DECISIONS.md
§10). Mirrors the shape of app/agent/claude_client.py (same `system` +
`messages` signature) so the orchestrator doesn't need to know which
provider is actually generating the reply, and swapping models/providers
later stays a one-line change.
"""
from collections.abc import AsyncIterator
from functools import lru_cache

from openai import AsyncOpenAI

from app.core.config import settings


@lru_cache
def _get_client() -> AsyncOpenAI:
    # Lazy + cached so importing this module never requires OPENAI_API_KEY to
    # already be set (same pattern as app.rag.embeddings / app.voice.stt).
    return AsyncOpenAI(api_key=settings.openai_api_key)


def _to_openai_messages(system: str, messages: list[dict]) -> list[dict]:
    # The OpenAI chat API takes the system prompt as a regular message with
    # role "system" rather than Anthropic's separate top-level `system` kwarg.
    return [{"role": "system", "content": system}, *messages]


async def stream_complete(
    system: str,
    messages: list[dict],
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.4,
) -> AsyncIterator[str]:
    stream = await _get_client().chat.completions.create(
        model=model or settings.openai_chat_model,
        messages=_to_openai_messages(system, messages),
        max_tokens=max_tokens,
        temperature=temperature,
        stream=True,
    )
    async for chunk in stream:
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            yield delta


async def complete(
    system: str,
    messages: list[dict],
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.4,
) -> str:
    response = await _get_client().chat.completions.create(
        model=model or settings.openai_chat_model,
        messages=_to_openai_messages(system, messages),
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return response.choices[0].message.content or ""

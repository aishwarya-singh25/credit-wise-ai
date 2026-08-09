"""Output guardrail: checks whether the assistant's draft reply is grounded
in the retrieved knowledge context, to catch hallucinated card facts before
they reach the user."""
from dataclasses import dataclass

from app.agent.claude_client import complete_json
from app.agent.prompts import OUTPUT_GROUNDEDNESS_PROMPT
from app.core.config import settings


@dataclass
class GroundednessResult:
    grounded: bool
    issues: list[str]


async def check_groundedness(reply: str, context: str) -> GroundednessResult:
    result = await complete_json(
        system="You are a strict, careful fact-checking verifier.",
        user_message=OUTPUT_GROUNDEDNESS_PROMPT.format(context=context, reply=reply),
        model=settings.anthropic_guardrail_model,
        max_tokens=400,
    )
    # Fail open (treat as grounded) on classifier errors so a verifier hiccup
    # never blocks a reply outright — but callers should still log the raw
    # result upstream so silent failures are visible to admins.
    return GroundednessResult(
        grounded=bool(result.get("grounded", True)),
        issues=result.get("issues", []),
    )

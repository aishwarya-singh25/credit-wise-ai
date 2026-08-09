"""Input guardrail: classifies a user message for harmful content before it
ever reaches the main advisor agent or the RAG pipeline."""
from dataclasses import dataclass

from app.agent.claude_client import complete_json
from app.agent.prompts import INPUT_GUARDRAIL_PROMPT
from app.core.config import settings

REFUSAL_MESSAGE = (
    "I'm not able to help with that. I'm here to help you compare and choose credit cards — "
    "happy to continue if you'd like to talk about spending habits, rewards, or fees."
)


@dataclass
class InputCheckResult:
    unsafe: bool
    reason: str = ""


async def check_input(message: str) -> InputCheckResult:
    result = await complete_json(
        system="You are a precise, low-false-positive content safety classifier.",
        user_message=INPUT_GUARDRAIL_PROMPT.format(message=message),
        model=settings.anthropic_guardrail_model,
        max_tokens=150,
    )
    # Fail open on classifier errors (empty dict) — an empty/malformed response
    # shouldn't block a legitimate user, but IS logged upstream as a soft signal.
    return InputCheckResult(unsafe=bool(result.get("unsafe", False)), reason=result.get("reason", ""))

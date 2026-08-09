"""Server-side enforcement of the max-exchanges-per-conversation cap. Kept
separate from the orchestrator so the limit and its wrap-up copy are easy to
find/tune, and so it's trivially unit-testable."""
from app.core.config import settings

WRAP_UP_MESSAGE = (
    "We've covered a lot of ground! To keep things focused, this conversation has reached "
    "its limit for now. Based on everything you've shared, I'd encourage you to revisit the "
    "card(s) we discussed and compare their current terms on the issuer's site before "
    "applying. Feel free to start a new conversation anytime if you'd like to explore more "
    "options."
)


def is_turn_limit_reached(turn_count: int) -> bool:
    return turn_count >= settings.max_exchanges_per_conversation

"""Turns a structured credit card record into several natural-language RAG
chunks, one per facet. Chunking by facet (instead of one blob per card) gives
retrieval much higher precision: a question about annual fees pulls back the
fees chunk for the top-matching cards, not an unrelated rewards paragraph.
"""
from dataclasses import dataclass


@dataclass
class ChunkDraft:
    chunk_type: str
    chunk_text: str


def _fmt_money(value: float | None) -> str:
    if value is None:
        return "not specified"
    return "$0 (no annual fee)" if value == 0 else f"${value:,.0f}"


def build_card_chunks(card: dict) -> list[ChunkDraft]:
    """`card` is a plain dict matching the seed data / CreditCard fields."""
    name = card["name"]
    issuer = card["issuer"]
    network = card.get("network", "")
    best_for = ", ".join(card.get("best_for", [])) or "general everyday spending"

    overview = (
        f"{name} is a credit card issued by {issuer}"
        + (f" on the {network} network" if network else "")
        + f". It is best suited for: {best_for}. "
        + (card.get("reward_summary") or "")
    ).strip()

    fees = (
        f"{name} fee details: annual fee is {_fmt_money(card.get('annual_fee'))}. "
        f"Foreign transaction fee: {card.get('foreign_transaction_fee') or 'not specified'}. "
        f"APR range: {card.get('apr_min', 'N/A')}% - {card.get('apr_max', 'N/A')}%."
    )

    rewards = (
        f"{name} rewards program: type is {card.get('reward_type') or 'not specified'}. "
        f"{card.get('reward_summary') or 'No further reward details provided.'}"
    )

    perks = (
        f"{name} signup bonus and perks: {card.get('signup_bonus') or 'No signup bonus listed.'}"
    )

    eligibility = (
        f"{name} eligibility: recommended credit score is "
        f"{card.get('credit_score_requirement') or 'not specified'}."
    )

    return [
        ChunkDraft("overview", overview),
        ChunkDraft("fees", fees),
        ChunkDraft("rewards", rewards),
        ChunkDraft("perks", perks),
        ChunkDraft("eligibility", eligibility),
    ]

from app.rag.chunking import build_card_chunks


def test_build_card_chunks_covers_all_facets():
    card = {
        "name": "Test Rewards Card",
        "issuer": "Test Bank",
        "network": "Visa",
        "annual_fee": 95,
        "apr_min": 20.0,
        "apr_max": 28.0,
        "reward_type": "cashback",
        "reward_summary": "3% on dining",
        "signup_bonus": "$200 after $500 spend",
        "credit_score_requirement": "Good (690+)",
        "foreign_transaction_fee": "None",
        "best_for": ["dining"],
    }
    chunks = build_card_chunks(card)
    chunk_types = {c.chunk_type for c in chunks}
    assert chunk_types == {"overview", "fees", "rewards", "perks", "eligibility"}
    for c in chunks:
        assert card["name"] in c.chunk_text
        assert c.chunk_text.strip()


def test_zero_annual_fee_is_rendered_clearly():
    card = {"name": "No Fee Card", "issuer": "Bank", "annual_fee": 0}
    chunks = build_card_chunks(card)
    fees_chunk = next(c for c in chunks if c.chunk_type == "fees")
    assert "no annual fee" in fees_chunk.chunk_text.lower()

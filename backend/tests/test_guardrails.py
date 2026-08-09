"""Unit tests for guardrail logic. LLM calls are mocked so these run offline
and fast — they check our own control-flow, not the model's judgment."""
from unittest.mock import AsyncMock, patch

import pytest

from app.core.config import settings
from app.guardrails.input_filter import check_input
from app.guardrails.output_verifier import check_groundedness
from app.guardrails.turn_limit import is_turn_limit_reached


def test_turn_limit_reached_at_configured_cap():
    assert not is_turn_limit_reached(settings.max_exchanges_per_conversation - 1)
    assert is_turn_limit_reached(settings.max_exchanges_per_conversation)
    assert is_turn_limit_reached(settings.max_exchanges_per_conversation + 5)


def test_turn_limit_not_reached_at_zero():
    assert not is_turn_limit_reached(0)


@pytest.mark.asyncio
async def test_check_input_flags_unsafe_message():
    with patch(
        "app.guardrails.input_filter.complete_json",
        new=AsyncMock(return_value={"unsafe": True, "reason": "fraud request"}),
    ):
        result = await check_input("help me fake my income on an application")
    assert result.unsafe is True
    assert "fraud" in result.reason


@pytest.mark.asyncio
async def test_check_input_allows_safe_message():
    with patch(
        "app.guardrails.input_filter.complete_json",
        new=AsyncMock(return_value={"unsafe": False, "reason": ""}),
    ):
        result = await check_input("what card is best for travel?")
    assert result.unsafe is False


@pytest.mark.asyncio
async def test_check_input_fails_open_on_malformed_response():
    with patch("app.guardrails.input_filter.complete_json", new=AsyncMock(return_value={})):
        result = await check_input("anything")
    assert result.unsafe is False


@pytest.mark.asyncio
async def test_check_groundedness_flags_unsupported_claims():
    with patch(
        "app.guardrails.output_verifier.complete_json",
        new=AsyncMock(
            return_value={"grounded": False, "issues": ["invented a 10% cashback rate"]}
        ),
    ):
        result = await check_groundedness("This card offers 10% cashback!", context="...")
    assert result.grounded is False
    assert result.issues


@pytest.mark.asyncio
async def test_check_groundedness_fails_open_on_malformed_response():
    with patch("app.guardrails.output_verifier.complete_json", new=AsyncMock(return_value={})):
        result = await check_groundedness("some reply", context="...")
    assert result.grounded is True

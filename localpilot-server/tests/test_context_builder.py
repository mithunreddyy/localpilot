"""
Tests for context builder and token budget manager.
"""
from __future__ import annotations

import pytest
from server.context.token_budget import TokenBudget, count_tokens, truncate_to_tokens


class TestTokenBudget:
    def test_count_tokens_nonempty(self) -> None:
        # A simple string should return > 0 tokens
        n = count_tokens("def hello_world(): pass")
        assert n > 0

    def test_count_tokens_empty(self) -> None:
        assert count_tokens("") == 0

    def test_truncate_short_text(self) -> None:
        text = "short"
        result = truncate_to_tokens(text, max_tokens=100)
        assert result == text

    def test_truncate_long_text(self) -> None:
        text = "word " * 5000
        result = truncate_to_tokens(text, max_tokens=50)
        assert count_tokens(result) <= 55  # allow small margin

    def test_truncate_from_end(self) -> None:
        text = "START " + "middle " * 1000 + "END"
        result = truncate_to_tokens(text, max_tokens=10, from_end=True)
        # Result should contain content from the end, not the start
        assert len(result) < len(text)

    def test_budget_remaining(self) -> None:
        budget = TokenBudget(total_budget=1000)
        assert budget.remaining() == 1000
        budget.consume("test", "hello world")
        assert budget.remaining() < 1000

    def test_budget_consume_respects_cap(self) -> None:
        budget = TokenBudget(total_budget=1000)
        long_text = "token " * 500
        result = budget.consume("section", long_text, max_tokens=20)
        assert count_tokens(result) <= 25  # small margin

    def test_budget_empty_when_exhausted(self) -> None:
        budget = TokenBudget(total_budget=10)
        budget.consume("fill", "word " * 100, max_tokens=10)
        result = budget.consume("overflow", "more words here")
        assert result == ""

    def test_budget_summary(self) -> None:
        budget = TokenBudget(total_budget=500)
        budget.consume("section_a", "hello world")
        summary = budget.summary()
        assert "total" in summary
        assert "used" in summary
        assert "remaining" in summary
        assert "section_a" in summary["sections"]

"""
LocalPilot — Token Budget Manager

Manages how many tokens each section of the LLM context is allocated.
Uses tiktoken to count tokens accurately, ensuring we never overflow
the model's context window.

Context budget allocation (default 4096 tokens total):
  ┌──────────────────────────────────────────┐
  │ System prompt               ~200 tokens  │
  │ Current file prefix        ~2048 tokens  │
  │ Current file suffix         ~512 tokens  │
  │ Similar functions (RAG)     ~800 tokens  │
  │ BM25 results                ~256 tokens  │
  │ Git diff                    ~280 tokens  │
  └──────────────────────────────────────────┘
"""
from __future__ import annotations

import logging
from functools import lru_cache

logger = logging.getLogger(__name__)

# Default tiktoken encoding — cl100k_base works for CodeLlama token estimation
_ENCODING_NAME = "cl100k_base"


@lru_cache(maxsize=1)
def _get_encoding():
    """Lazy-load tiktoken encoding (cached singleton)."""
    import tiktoken
    return tiktoken.get_encoding(_ENCODING_NAME)


def count_tokens(text: str) -> int:
    """Count the number of tokens in a string using tiktoken."""
    try:
        enc = _get_encoding()
        return len(enc.encode(text, disallowed_special=()))
    except Exception:  # noqa: BLE001
        # Fallback: rough estimate (1 token ≈ 4 chars)
        return len(text) // 4


def truncate_to_tokens(text: str, max_tokens: int, from_end: bool = False) -> str:
    """Truncate text to at most max_tokens tokens.

    Args:
        text:       Text to truncate.
        max_tokens: Maximum tokens allowed.
        from_end:   If True, keep the LAST max_tokens tokens (useful for prefixes
                    where we want the code closest to the cursor).

    Returns:
        Truncated string.
    """
    try:
        enc = _get_encoding()
        tokens = enc.encode(text, disallowed_special=())
        if len(tokens) <= max_tokens:
            return text
        if from_end:
            tokens = tokens[-max_tokens:]
        else:
            tokens = tokens[:max_tokens]
        return enc.decode(tokens)
    except Exception:  # noqa: BLE001
        # Fallback: character-based truncation
        approx_chars = max_tokens * 4
        if from_end:
            return text[-approx_chars:]
        return text[:approx_chars]


class TokenBudget:
    """Allocates and tracks token usage across context sections."""

    def __init__(self, total_budget: int) -> None:
        self._total = total_budget
        self._used = 0
        self._sections: dict[str, int] = {}

    def remaining(self) -> int:
        return max(0, self._total - self._used)

    def consume(self, section: str, text: str, max_tokens: int | None = None) -> str:
        """Truncate text to the remaining budget and record usage.

        Args:
            section:    Label for this context section (for logging).
            text:       The text to include.
            max_tokens: Optional override cap for this section.

        Returns:
            Possibly-truncated text that fits within remaining budget.
        """
        available = min(self.remaining(), max_tokens or self.remaining())
        if available <= 0:
            return ""

        truncated = truncate_to_tokens(text, available)
        tokens_used = count_tokens(truncated)
        self._used += tokens_used
        self._sections[section] = tokens_used
        logger.debug("TokenBudget [%s]: %d tokens used, %d remaining",
                     section, tokens_used, self.remaining())
        return truncated

    def summary(self) -> dict[str, int]:
        return {
            "total": self._total,
            "used": self._used,
            "remaining": self.remaining(),
            "sections": self._sections,
        }

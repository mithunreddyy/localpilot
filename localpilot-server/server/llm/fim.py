"""
LocalPilot — Fill-in-the-Middle (FIM) Prompt Formatter

Supports two modes:
  1. CodeLlama FIM tokens (<PRE>/<SUF>/<MID>) for code-specialist models
  2. Instruction-style prompt for general models like llama3

The model is auto-detected from settings.ollama_complete_model.
"""
from __future__ import annotations

import re

from server.config import settings

# ── CodeLlama FIM tokens ──────────────────────────────────────────────────────
_FIM_PREFIX = "<PRE>"
_FIM_SUFFIX = "<SUF>"
_FIM_MIDDLE = "<MID>"

# Public stop sequences — imported by ollama_client.py
FIM_STOP_SEQUENCES = ["<EOT>", "</s>", "<PRE>", "<SUF>", "<|eot_id|>", "<|end|>"]

# All tokens to strip from output (CodeLlama + llama artifacts)
_STRIP_TOKENS = [
    "<PRE>", "<SUF>", "<MID>", "<EOT>", "</s>",
    "<|eot_id|>", "<|end|>", "[INST]", "[/INST]",
    "```python", "```",  # don't want markdown fences in completions
]

# Models that use CodeLlama-style FIM tokens
_CODELLAMA_PREFIXES = ("codellama", "code-llama", "deepseek-coder", "starcoder")


def _is_codellama_model() -> bool:
    model = settings.ollama_complete_model.lower()
    return any(model.startswith(p) for p in _CODELLAMA_PREFIXES)


def build_fim_prompt(
    prefix: str,
    suffix: str,
    context_block: str = "",
    language: str = "python",
) -> str:
    """Build an optimal completion prompt based on the active model.

    For CodeLlama/DeepSeek/StarCoder: uses native FIM tokens.
    For llama3 and other general models: uses instruction-style prompt.
    """
    if _is_codellama_model():
        return _build_codellama_fim(prefix, suffix, context_block)
    return _build_instruction_prompt(prefix, suffix, context_block, language)


def _build_codellama_fim(prefix: str, suffix: str, context_block: str) -> str:
    """Native FIM format for CodeLlama-family models."""
    if context_block:
        full_prefix = f"# Context from codebase:\n{context_block}\n\n# Current file:\n{prefix}"
    else:
        full_prefix = prefix
    return f"{_FIM_PREFIX} {full_prefix} {_FIM_SUFFIX}{suffix} {_FIM_MIDDLE}"


def _build_instruction_prompt(
    prefix: str, suffix: str, context_block: str, language: str
) -> str:
    """Instruction-style prompt for llama3 and general-purpose models.

    We show the prefix, tell the model where the cursor is, and ask it
    to predict only what comes next — no explanation, no fences.
    """
    lang_hint = language or "python"

    ctx_section = ""
    if context_block:
        ctx_section = (
            f"## Relevant codebase context\n{context_block}\n\n"
        )

    suffix_section = ""
    if suffix.strip():
        suffix_section = (
            f"\n## Code after cursor (for context only — do NOT repeat it)\n"
            f"```{lang_hint}\n{suffix[:300]}\n```"
        )

    return (
        f"{ctx_section}"
        f"## Code before cursor\n"
        f"```{lang_hint}\n{prefix}\n```"
        f"{suffix_section}\n\n"
        f"## Task\n"
        f"Continue the code exactly where the cursor is. "
        f"Output ONLY the continuation — raw code, no markdown fences, "
        f"no explanations. Match indentation and style. "
        f"Stop after completing the current logical unit (statement, block, or function)."
    )


def strip_fim_artifacts(completion: str) -> str:
    """Remove FIM tokens, markdown fences, and model artifacts from output."""
    for tok in _STRIP_TOKENS:
        completion = completion.replace(tok, "")
    # Remove leading/trailing backtick fences that sometimes appear
    completion = re.sub(r"^\s*```\w*\s*", "", completion)
    completion = re.sub(r"\s*```\s*$", "", completion)
    return completion


def is_meaningful_completion(text: str) -> bool:
    """Return True if the completion has meaningful content."""
    stripped = text.strip()
    return bool(stripped) and len(stripped) > 1

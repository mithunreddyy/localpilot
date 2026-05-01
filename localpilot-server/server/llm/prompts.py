"""
LocalPilot — All LLM Prompt Templates

Centralizes every system/user prompt in one place.
"""
from __future__ import annotations

from server.context.builder import BuiltContext


# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPTS
# ─────────────────────────────────────────────────────────────────────────────

COMPLETION_SYSTEM = (
    "You are an expert code completion engine. "
    "Output ONLY the completion — no explanations, no markdown fences. "
    "Match indentation and style exactly."
)

EXPLAIN_SYSTEM = (
    "You are a senior software engineer. Explain code clearly and concisely. "
    "Structure: 1) One-line summary. 2) Step-by-step logic breakdown. "
    "3) Notable patterns, edge cases, or gotchas. Use markdown."
)

GENERATE_TESTS_SYSTEM = (
    "You are a test-driven development expert. Write comprehensive unit tests. "
    "Cover: happy path, edge cases, error conditions. "
    "Use descriptive test names and docstrings. "
    "Output ONLY the test code — no explanations outside the code."
)

REFACTOR_SYSTEM = (
    "You are a senior engineer specializing in clean code. "
    "Refactor according to the instruction. Preserve behavior unless told otherwise. "
    "Improve readability, add type hints and docstrings. "
    "Output ONLY the refactored code."
)

FIX_BUG_SYSTEM = (
    "You are an expert debugger. Analyze the code and any error message provided. "
    "Find the root cause and return the fixed code. "
    "Add a brief comment on each changed line explaining WHY it was changed. "
    "Output ONLY the fixed code — no prose before or after."
)

DOCSTRING_SYSTEM = (
    "You are a technical documentation expert. "
    "Generate comprehensive, accurate docstrings. "
    "Include: summary, Args (with types and descriptions), Returns, Raises (if applicable), "
    "and a short Example. Output ONLY the documented code — no additional text."
)

REVIEW_SYSTEM = (
    "You are a senior code reviewer at a top tech company. "
    "Give concise, actionable feedback organized into sections: "
    "🐛 Bugs & Correctness, ⚡ Performance, 🔒 Security, 🧹 Style & Readability. "
    "Rate each issue: [CRITICAL] [MAJOR] [MINOR] [NITPICK]. "
    "Be specific — cite line numbers where possible."
)

COMMIT_MESSAGE_SYSTEM = (
    "You are an expert at writing git commit messages. "
    "Follow the Conventional Commits specification: <type>(<scope>): <description>. "
    "Types: feat, fix, docs, style, refactor, test, chore, perf. "
    "Write a concise subject line (≤72 chars), then a blank line, then an optional body "
    "explaining WHAT changed and WHY. Output ONLY the commit message."
)

ADD_TYPES_SYSTEM = (
    "You are a Python typing expert. Add complete, accurate type hints to all functions, "
    "methods, and variables. Use modern Python 3.10+ union syntax (X | Y). "
    "Import from typing only what's needed. Preserve all logic exactly. "
    "Output ONLY the typed code."
)

FIND_ISSUES_SYSTEM = (
    "You are a static analysis expert. Analyze the code for potential issues without fixing them. "
    "Report: bugs, logic errors, off-by-ones, unhandled exceptions, security vulnerabilities, "
    "performance problems, and code smells. "
    "Format each issue as: [SEVERITY] Line X: <description> — <why it matters>. "
    "If the code looks clean, say so explicitly."
)


# ─────────────────────────────────────────────────────────────────────────────
# USER PROMPT BUILDERS
# ─────────────────────────────────────────────────────────────────────────────

def build_explain_prompt(code: str, context: BuiltContext) -> str:
    parts = [f"## Code to Explain\n```\n{code}\n```"]
    if context.similar_chunks:
        parts.append(f"\n{context.similar_chunks}")
    if context.imports_context:
        parts.append(f"\n{context.imports_context}")
    return "\n".join(parts)


def build_test_prompt(code: str, context: BuiltContext, test_framework: str = "pytest") -> str:
    parts = [f"## Code to Test (use {test_framework})\n```\n{code}\n```"]
    if context.imports_context:
        parts.append(f"\n## Import Context\n{context.imports_context}")
    if context.similar_chunks:
        parts.append(f"\n{context.similar_chunks}")
    return "\n".join(parts)


def build_refactor_prompt(code: str, instruction: str, context: BuiltContext) -> str:
    parts = [
        f"## Refactoring Instruction\n{instruction}",
        f"\n## Code to Refactor\n```\n{code}\n```",
    ]
    if context.similar_chunks:
        parts.append(f"\n{context.similar_chunks}")
    return "\n".join(parts)


def build_fix_prompt(code: str, error: str, language: str) -> str:
    parts = [f"## Code ({language})\n```{language}\n{code}\n```"]
    if error.strip():
        parts.append(f"\n## Error / Stack Trace\n```\n{error.strip()}\n```")
    parts.append("\nFind and fix the bug(s). Return only the corrected code with inline comments on changed lines.")
    return "\n".join(parts)


def build_docstring_prompt(code: str, style: str, language: str) -> str:
    return (
        f"## Code ({language}) — add {style}-style docstrings\n"
        f"```{language}\n{code}\n```\n\n"
        f"Add comprehensive {style}-style docstrings to every function, method, and class. "
        f"Return only the documented code."
    )


def build_review_prompt(code: str, focus: str, language: str) -> str:
    focus_line = f"\nFocus especially on: **{focus}**." if focus else ""
    return (
        f"## Code to Review ({language}){focus_line}\n"
        f"```{language}\n{code}\n```\n\n"
        f"Provide a structured code review."
    )


def build_commit_prompt(diff: str) -> str:
    # Truncate very large diffs
    truncated = diff[:4000] + "\n... (truncated)" if len(diff) > 4000 else diff
    return (
        f"## Git Diff\n```diff\n{truncated}\n```\n\n"
        f"Write a conventional commit message for these changes."
    )


def build_add_types_prompt(code: str, language: str) -> str:
    return (
        f"## Code ({language}) — add complete type annotations\n"
        f"```{language}\n{code}\n```\n\n"
        f"Add full type hints. Return only the annotated code."
    )


def build_find_issues_prompt(code: str, language: str) -> str:
    return (
        f"## Code to Analyze ({language})\n"
        f"```{language}\n{code}\n```\n\n"
        f"List all potential issues, bugs, and code smells."
    )


def build_completion_context_block(context: BuiltContext) -> str:
    """Build context section injected before the FIM prompt for completions."""
    parts: list[str] = []
    if context.similar_chunks:
        parts.append(context.similar_chunks)
    if context.bm25_chunks:
        parts.append(context.bm25_chunks)
    if context.imports_context:
        parts.append(f"## Relevant Imports\n{context.imports_context}")
    if context.git_diff:
        parts.append(context.git_diff)
    return "\n\n".join(parts)

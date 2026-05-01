"""
LocalPilot — Context Builder

Assembles the rich context window sent to the LLM for each completion
or chat request. Combines multiple signals:

  1. Current file content (prefix + suffix, token-budgeted)
  2. Imported module sources (resolved from AST imports)
  3. Semantically similar functions (Qdrant vector search)
  4. Symbol-matched functions (BM25 keyword search)
  5. Recent git diff (last N commits)

The assembled context is formatted as a structured prompt section
that CodeLlama can parse and use effectively.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from server.config import settings
from server.context.git_diff import get_recent_diff
from server.context.token_budget import TokenBudget, count_tokens, truncate_to_tokens
from server.indexer.bm25_index import BM25Index
from server.indexer.embedder import CodeEmbedder
from server.indexer.parser import PythonParser
from server.indexer.vector_store import get_vector_store

logger = logging.getLogger(__name__)

# Singletons (shared across requests)
_parser = PythonParser()
_embedder = CodeEmbedder()
_vector_store = get_vector_store()  # shared singleton — avoids double Qdrant lock
_bm25 = BM25Index()


@dataclass
class BuiltContext:
    """The assembled context ready for prompt injection."""

    current_file: str        # truncated file content
    similar_chunks: str      # RAG: semantically similar functions
    bm25_chunks: str         # RAG: keyword-matched functions
    imports_context: str     # content of imported modules (snippets)
    git_diff: str            # recent git history
    metadata: dict           # token usage stats


def build_completion_context(
    file_path: str,
    prefix: str,
    suffix: str,
    workspace_path: str,
) -> BuiltContext:
    """Build the full context for a code completion request.

    Args:
        file_path:       Path to the file being edited.
        prefix:          Code before the cursor.
        suffix:          Code after the cursor.
        workspace_path:  Workspace root.

    Returns:
        BuiltContext with all sections ready for prompt assembly.
    """
    budget = TokenBudget(settings.max_context_tokens)

    # ── 1. Current file (prefix — keep closest to cursor) ─────────────────
    current_file = budget.consume(
        "prefix",
        prefix,
        max_tokens=settings.fim_prefix_tokens,
    )
    # Suffix gets a smaller budget
    current_file_suffix = budget.consume(
        "suffix",
        suffix,
        max_tokens=settings.fim_suffix_tokens,
    )

    # ── 2. Semantic similar chunks (vector search on prefix) ───────────────
    similar_chunks_str = ""
    try:
        query_text = _extract_query_text(prefix)
        if query_text:
            query_vec = _embedder.embed_single(query_text).tolist()
            vector_results = _vector_store.search(
                query_vec,
                top_k=settings.vector_top_k,
                score_threshold=0.35,
            )
            similar_chunks_str = _format_rag_results(
                vector_results, label="Semantically Similar Functions"
            )
            similar_chunks_str = budget.consume(
                "vector_rag", similar_chunks_str, max_tokens=800
            )
    except Exception as e:  # noqa: BLE001
        logger.warning("Vector search failed: %s", e)

    # ── 3. BM25 keyword chunks ─────────────────────────────────────────────
    bm25_chunks_str = ""
    try:
        bm25_query = _extract_symbols(prefix)
        if bm25_query:
            bm25_results = _bm25.search(bm25_query, top_k=settings.bm25_top_k)
            bm25_chunks_str = _format_rag_results(
                bm25_results, label="Related Functions (keyword match)"
            )
            bm25_chunks_str = budget.consume(
                "bm25_rag", bm25_chunks_str, max_tokens=400
            )
    except Exception as e:  # noqa: BLE001
        logger.warning("BM25 search failed: %s", e)

    # ── 4. Import resolution (sample of imported module content) ──────────
    imports_context_str = ""
    try:
        imports_context_str = _resolve_imports(file_path, workspace_path, budget)
    except Exception as e:  # noqa: BLE001
        logger.warning("Import resolution failed: %s", e)

    # ── 5. Git diff ────────────────────────────────────────────────────────
    git_diff_str = ""
    try:
        if budget.remaining() > 100:
            git_diff_str = get_recent_diff(workspace_path, n_commits=settings.git_commits)
            git_diff_str = budget.consume("git_diff", git_diff_str, max_tokens=350)
    except Exception as e:  # noqa: BLE001
        logger.warning("Git diff failed: %s", e)

    return BuiltContext(
        current_file=current_file,
        similar_chunks=similar_chunks_str,
        bm25_chunks=bm25_chunks_str,
        imports_context=imports_context_str,
        git_diff=git_diff_str,
        metadata=budget.summary(),
    )


def build_chat_context(
    code: str,
    file_path: str,
    workspace_path: str,
) -> BuiltContext:
    """Build context for chat-style requests (explain, test gen, refactor)."""
    budget = TokenBudget(settings.max_context_tokens)

    current_file = budget.consume("code", code, max_tokens=2048)

    # Semantic search for related context
    similar_chunks_str = ""
    try:
        query_vec = _embedder.embed_single(code[:500]).tolist()
        results = _vector_store.search(query_vec, top_k=3, score_threshold=0.30)
        similar_chunks_str = _format_rag_results(results, label="Related Context")
        similar_chunks_str = budget.consume("vector_rag", similar_chunks_str, max_tokens=600)
    except Exception as e:  # noqa: BLE001
        logger.warning("Chat vector search failed: %s", e)

    imports_context_str = ""
    try:
        imports_context_str = _resolve_imports(file_path, workspace_path, budget)
    except Exception as e:  # noqa: BLE001
        logger.warning("Chat import resolution failed: %s", e)

    return BuiltContext(
        current_file=current_file,
        similar_chunks=similar_chunks_str,
        bm25_chunks="",
        imports_context=imports_context_str,
        git_diff="",
        metadata=budget.summary(),
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _extract_query_text(prefix: str, chars: int = 500) -> str:
    """Extract the most recent meaningful code from the prefix for embedding."""
    # Use the last `chars` characters closest to the cursor
    return prefix[-chars:].strip()


def _extract_symbols(prefix: str) -> str:
    """Extract identifier tokens from prefix for BM25 symbol search."""
    import re
    # Find Python identifiers in the last 3 lines
    lines = prefix.strip().splitlines()[-3:]
    text = " ".join(lines)
    identifiers = re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]{2,}\b", text)
    # Remove common Python keywords
    keywords = {"def", "class", "return", "import", "from", "if", "else",
                 "elif", "for", "while", "with", "as", "in", "not", "and", "or",
                 "True", "False", "None", "self", "super"}
    return " ".join(w for w in identifiers if w not in keywords)


def _format_rag_results(results: list[dict], label: str) -> str:
    """Format RAG results as a commented code block for the prompt."""
    if not results:
        return ""
    lines = [f"## {label}"]
    for r in results:
        sig = r.get("signature", r.get("name", "unknown"))
        fp = r.get("file_path", "")
        preview = r.get("body_preview", "")
        doc = r.get("docstring", "")
        lines.append(f"### {sig}")
        lines.append(f"# File: {fp}:{r.get('start_line', '')}")
        if doc:
            lines.append(f'# """{doc[:100]}"""')
        if preview:
            lines.append(preview[:300])
    return "\n".join(lines)


def _resolve_imports(
    file_path: str,
    workspace_path: str,
    budget: TokenBudget,
    max_imports: int = 3,
) -> str:
    """Resolve local imports to their source content snippets."""
    if not file_path or not workspace_path:
        return ""

    parsed = _parser.parse_file(file_path)
    if not parsed.imports:
        return ""

    workspace = Path(workspace_path)
    snippets: list[str] = []

    for imp in parsed.imports[:max_imports]:
        if budget.remaining() < 100:
            break
        if not imp.is_from:
            continue  # Only resolve "from X import Y" local imports
        # Convert module path to file path
        module_rel = imp.module.replace(".", "/") + ".py"
        candidate = workspace / module_rel
        if not candidate.exists():
            continue
        try:
            content = candidate.read_text(encoding="utf-8", errors="replace")
            snippet = truncate_to_tokens(content, 150)
            if snippet:
                snippets.append(f"## From {imp.module} ({candidate.name})\n{snippet}")
        except OSError:
            continue

    if not snippets:
        return ""
    result = "\n\n".join(snippets)
    return budget.consume("imports", result, max_tokens=300)

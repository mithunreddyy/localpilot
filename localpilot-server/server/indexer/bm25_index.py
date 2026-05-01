"""
LocalPilot — BM25 Keyword Index

Provides fast keyword/symbol search over function and class names using BM25Okapi.
Complements semantic vector search — especially powerful for:
  - Exact symbol name lookup ("find get_user_by_email")
  - Variable/parameter name matches
  - Short identifier search where embeddings may not capture intent

The index is persisted to disk as a pickle file alongside metadata for
fast startup without recomputation.
"""
from __future__ import annotations

import logging
import pickle
from dataclasses import dataclass
from pathlib import Path

from rank_bm25 import BM25Okapi

from server.config import settings
from server.indexer.parser import CodeChunk

logger = logging.getLogger(__name__)

_BM25_PICKLE = "bm25_index.pkl"
_META_PICKLE = "bm25_meta.pkl"


@dataclass
class BM25Document:
    """Lightweight metadata stored alongside BM25 for result retrieval."""

    chunk_id: str
    file_path: str
    name: str
    chunk_type: str
    start_line: int
    end_line: int
    signature: str
    docstring: str
    body_preview: str  # first 200 chars


def _tokenize(text: str) -> list[str]:
    """Simple whitespace + underscore tokenizer for code identifiers.

    Splits camelCase and snake_case into sub-tokens for better matching.
    E.g., 'getUserById' → ['get', 'user', 'by', 'id']
         'get_user_by_id' → ['get', 'user', 'by', 'id']
    """
    import re
    # Insert spaces before uppercase letters (camelCase splitting)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    # Replace non-alphanumeric chars with spaces
    text = re.sub(r"[^a-zA-Z0-9]", " ", text)
    return [t.lower() for t in text.split() if len(t) > 1]


class BM25Index:
    """BM25 keyword index over code chunk names and docstrings."""

    def __init__(self) -> None:
        self._index_path = settings.index_dir_expanded / _BM25_PICKLE
        self._meta_path = settings.index_dir_expanded / _META_PICKLE
        self._bm25: BM25Okapi | None = None
        self._documents: list[BM25Document] = []
        self._tokenized_corpus: list[list[str]] = []
        self._load()

    # ── Persistence ───────────────────────────────────────────────────────────

    def _load(self) -> None:
        """Load the BM25 index and metadata from disk if they exist."""
        if self._index_path.exists() and self._meta_path.exists():
            try:
                with self._index_path.open("rb") as f:
                    data = pickle.load(f)
                    self._bm25 = data["bm25"]
                    self._tokenized_corpus = data["corpus"]
                with self._meta_path.open("rb") as f:
                    self._documents = pickle.load(f)
                logger.info("BM25 index loaded: %d documents", len(self._documents))
            except Exception as e:  # noqa: BLE001
                logger.warning("Failed to load BM25 index, starting fresh: %s", e)
                self._reset()

    def _save(self) -> None:
        """Persist the BM25 index and metadata to disk."""
        settings.index_dir_expanded.mkdir(parents=True, exist_ok=True)
        with self._index_path.open("wb") as f:
            pickle.dump({"bm25": self._bm25, "corpus": self._tokenized_corpus}, f)
        with self._meta_path.open("wb") as f:
            pickle.dump(self._documents, f)

    def _reset(self) -> None:
        self._bm25 = None
        self._documents = []
        self._tokenized_corpus = []

    def _rebuild_bm25(self) -> None:
        """Rebuild BM25Okapi from the current corpus."""
        if not self._tokenized_corpus:
            self._bm25 = None
            return
        self._bm25 = BM25Okapi(self._tokenized_corpus)

    # ── Index Management ──────────────────────────────────────────────────────

    def add_chunks(self, chunks: list[CodeChunk]) -> None:
        """Add code chunks to the BM25 index.

        For efficiency, batch-adds then saves. Use delete_by_file() first
        when incrementally re-indexing a file.
        """
        for chunk in chunks:
            doc = BM25Document(
                chunk_id=chunk.chunk_id,
                file_path=chunk.file_path,
                name=chunk.name,
                chunk_type=chunk.chunk_type,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                signature=chunk.signature,
                docstring=chunk.docstring[:300] if chunk.docstring else "",
                body_preview=chunk.body[:200],
            )
            tokens = _tokenize(chunk.bm25_document)
            self._documents.append(doc)
            self._tokenized_corpus.append(tokens)

        self._rebuild_bm25()
        self._save()

    def delete_by_file(self, file_path: str) -> int:
        """Remove all BM25 documents for a given file (before incremental re-index).

        Returns:
            Number of documents removed.
        """
        before = len(self._documents)
        paired = list(zip(self._documents, self._tokenized_corpus, strict=True))
        filtered = [(doc, toks) for doc, toks in paired if doc.file_path != file_path]
        if not filtered:
            self._reset()
        else:
            self._documents, self._tokenized_corpus = map(list, zip(*filtered, strict=True))
        removed = before - len(self._documents)
        if removed > 0:
            self._rebuild_bm25()
            self._save()
        return removed

    def rebuild_from_chunks(self, chunks: list[CodeChunk]) -> None:
        """Full rebuild of the BM25 index from scratch."""
        self._reset()
        self.add_chunks(chunks)
        logger.info("BM25 index rebuilt: %d documents", len(self._documents))

    def drop(self) -> None:
        """Delete BM25 index files from disk."""
        self._reset()
        for p in (self._index_path, self._meta_path):
            if p.exists():
                p.unlink()

    # ── Search ────────────────────────────────────────────────────────────────

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        """Search the BM25 index for code chunks matching the query.

        Args:
            query:  Natural language or code identifier query.
            top_k:  Maximum number of results.

        Returns:
            List of result dicts with BM25 score and document metadata.
        """
        if self._bm25 is None or not self._documents:
            return []

        tokens = _tokenize(query)
        if not tokens:
            return []

        scores = self._bm25.get_scores(tokens)
        top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]

        results = []
        for idx in top_indices:
            if scores[idx] <= 0.0:
                continue
            doc = self._documents[idx]
            results.append({
                "chunk_id": doc.chunk_id,
                "file_path": doc.file_path,
                "name": doc.name,
                "chunk_type": doc.chunk_type,
                "start_line": doc.start_line,
                "end_line": doc.end_line,
                "signature": doc.signature,
                "docstring": doc.docstring,
                "body_preview": doc.body_preview,
                "score": float(scores[idx]),
                "source": "bm25",
            })

        return results

    @property
    def document_count(self) -> int:
        return len(self._documents)

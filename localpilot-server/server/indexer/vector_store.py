"""
LocalPilot — Qdrant Vector Store

Manages the local Qdrant collection that stores code chunk embeddings.
Runs in local path mode (no Docker required) — data persisted to disk.

Collection schema per point:
  - id:      uint64 (hashed from chunk_id string)
  - vector:  float32[768] (nomic-embed-text-v1.5)
  - payload: {
        chunk_id:     str,
        file_path:    str,
        name:         str,
        chunk_type:   str,
        start_line:   int,
        end_line:     int,
        parent_class: str,
        body_preview: str,  # first 200 chars of body for display
    }
"""
from __future__ import annotations

import hashlib
import logging

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointIdsList,
    PointStruct,
    VectorParams,
)

from server.config import settings
from server.indexer.parser import CodeChunk

logger = logging.getLogger(__name__)

# ── Process-level singleton ───────────────────────────────────────────────────
# QdrantClient in local path mode holds an exclusive file lock on the storage
# directory. Only ONE client instance may exist per process. All callers must
# use get_vector_store() instead of constructing VectorStore() directly.

_store_instance: "VectorStore | None" = None


def get_vector_store() -> "VectorStore":
    """Return the process-level VectorStore singleton, creating it on first call."""
    global _store_instance
    if _store_instance is None:
        _store_instance = VectorStore()
    return _store_instance


def _chunk_id_to_int(chunk_id: str) -> int:
    """Convert a string chunk ID to a uint64 for Qdrant point IDs."""
    return int(hashlib.md5(chunk_id.encode()).hexdigest()[:16], 16)


class VectorStore:
    """Local Qdrant vector store for code chunk embeddings."""

    def __init__(self) -> None:
        self._client = QdrantClient(
            path=str(settings.qdrant_path_expanded),
            # prefer_grpc not available in path mode
        )
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        """Create the collection if it doesn't exist."""
        collections = [c.name for c in self._client.get_collections().collections]
        if settings.qdrant_collection not in collections:
            logger.info("Creating Qdrant collection: %s", settings.qdrant_collection)
            self._client.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config=VectorParams(
                    size=settings.embedding_dim,
                    distance=Distance.COSINE,
                ),
            )
            logger.info("Collection created successfully.")
        else:
            logger.debug("Qdrant collection already exists: %s", settings.qdrant_collection)

    def upsert(self, chunks: list[CodeChunk], embeddings: list[list[float]]) -> int:
        """Upsert code chunks with their embeddings into the vector store.

        Args:
            chunks:     List of CodeChunk objects.
            embeddings: Corresponding embedding vectors.

        Returns:
            Number of points upserted.
        """
        if not chunks:
            return 0

        points = [
            PointStruct(
                id=_chunk_id_to_int(chunk.chunk_id),
                vector=emb,
                payload={
                    "chunk_id": chunk.chunk_id,
                    "file_path": chunk.file_path,
                    "name": chunk.name,
                    "chunk_type": chunk.chunk_type,
                    "start_line": chunk.start_line,
                    "end_line": chunk.end_line,
                    "parent_class": chunk.parent_class,
                    "body_preview": chunk.body[:200],
                    "docstring": chunk.docstring[:300] if chunk.docstring else "",
                    "signature": chunk.signature,
                },
            )
            for chunk, emb in zip(chunks, embeddings, strict=True)
        ]

        self._client.upsert(
            collection_name=settings.qdrant_collection,
            points=points,
        )
        logger.debug("Upserted %d points to Qdrant", len(points))
        return len(points)

    def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        score_threshold: float = 0.3,
    ) -> list[dict]:
        """Search for similar code chunks by embedding vector.

        Returns:
            List of payload dicts for the top-K matches, sorted by score descending.
        """
        results = self._client.search(
            collection_name=settings.qdrant_collection,
            query_vector=query_vector,
            limit=top_k,
            score_threshold=score_threshold,
            with_payload=True,
        )
        return [
            {**hit.payload, "score": hit.score}
            for hit in results
        ]

    def delete_by_file(self, file_path: str) -> int:
        """Delete all vector points belonging to a specific file.

        Called before re-indexing a file to avoid duplicate entries.

        Returns:
            Number of points deleted (approximate from Qdrant).
        """
        result = self._client.delete(
            collection_name=settings.qdrant_collection,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="file_path",
                        match=MatchValue(value=file_path),
                    )
                ]
            ),
        )
        logger.debug("Deleted Qdrant points for file: %s", file_path)
        return result.deleted if hasattr(result, "deleted") else 0

    def count(self) -> int:
        """Return the total number of points in the collection."""
        info = self._client.get_collection(settings.qdrant_collection)
        return info.points_count or 0

    def drop_collection(self) -> None:
        """Delete the entire collection (for full re-index)."""
        self._client.delete_collection(settings.qdrant_collection)
        self._ensure_collection()
        logger.info("Qdrant collection dropped and recreated.")

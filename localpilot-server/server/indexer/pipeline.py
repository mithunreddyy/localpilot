"""
LocalPilot — Index Pipeline

Orchestrates full and incremental indexing of Python codebases.
Coordinates the parser, embedder, vector store, and BM25 index.

Design:
  - full_index: walks all .py files, parses, embeds in batches, upserts
  - partial_index: single file re-index (delete old + re-parse + re-embed)
  - Both run as async operations to avoid blocking the FastAPI event loop
  - Progress is tracked via a simple in-memory job registry
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from server.indexer.bm25_index import BM25Index
from server.indexer.embedder import CodeEmbedder
from server.indexer.parser import CodeChunk, PythonParser
from server.indexer.vector_store import VectorStore, get_vector_store

logger = logging.getLogger(__name__)

# ── Skip patterns ────────────────────────────────────────────────────────────
_SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "env", "node_modules",
    ".tox", ".mypy_cache", ".pytest_cache", "dist", "build",
    ".eggs", "*.egg-info", ".ruff_cache",
}

_EMBED_BATCH_SIZE = 32   # chunks per embedding call


def _should_skip_dir(path: Path) -> bool:
    return any(part in _SKIP_DIRS or part.endswith(".egg-info")
               for part in path.parts)


def _walk_python_files(workspace: Path) -> list[Path]:
    """Recursively find all .py files, skipping common non-source dirs."""
    files: list[Path] = []
    for path in workspace.rglob("*.py"):
        if not _should_skip_dir(path):
            files.append(path)
    return sorted(files)


# ── Job registry (in-memory) ─────────────────────────────────────────────────

class IndexJob:
    def __init__(self, job_id: str, workspace_path: str) -> None:
        self.job_id = job_id
        self.workspace_path = workspace_path
        self.status: str = "running"  # running | done | failed
        self.files_total: int = 0
        self.files_processed: int = 0
        self.chunks_indexed: int = 0
        self.errors: list[str] = []
        self.started_at: datetime = datetime.now(timezone.utc)
        self.finished_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "workspace_path": self.workspace_path,
            "status": self.status,
            "files_total": self.files_total,
            "files_processed": self.files_processed,
            "chunks_indexed": self.chunks_indexed,
            "errors": self.errors[:10],  # cap for readability
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


_jobs: dict[str, IndexJob] = {}


def get_job(job_id: str) -> IndexJob | None:
    return _jobs.get(job_id)


# ── Index Pipeline ────────────────────────────────────────────────────────────

class IndexPipeline:
    """Orchestrates the full indexing lifecycle."""

    def __init__(self) -> None:
        self._parser = PythonParser()
        self._embedder = CodeEmbedder()
        self._vector_store = get_vector_store()  # shared singleton — avoids double Qdrant lock
        self._bm25 = BM25Index()

    # ── Public API ────────────────────────────────────────────────────────────

    def start_full_index(self, workspace_path: str, force: bool = False) -> IndexJob:
        """Start a full workspace index in a background asyncio task.

        Returns:
            An IndexJob you can poll for status.
        """
        job_id = str(uuid.uuid4())
        job = IndexJob(job_id=job_id, workspace_path=workspace_path)
        _jobs[job_id] = job
        asyncio.create_task(self._run_full_index(job, workspace_path, force))
        return job

    async def full_index(self, workspace_path: str, force: bool = False) -> IndexJob:
        """Blocking async full index (awaitable). Use this in scripts/tests."""
        job_id = str(uuid.uuid4())
        job = IndexJob(job_id=job_id, workspace_path=workspace_path)
        _jobs[job_id] = job
        await self._run_full_index(job, workspace_path, force)
        return job

    async def partial_index(self, file_path: str, workspace_path: str) -> int:
        """Re-index a single file. Returns number of chunks indexed."""
        path = Path(file_path)
        if not path.exists() or path.suffix != ".py":
            return 0

        logger.info("Partial re-index: %s", file_path)
        # Remove stale data
        self._vector_store.delete_by_file(file_path)
        self._bm25.delete_by_file(file_path)

        # Re-parse
        parsed = self._parser.parse_file(file_path)
        if parsed.error or not parsed.chunks:
            return 0

        # Re-embed and store
        chunks_indexed = await self._embed_and_store(parsed.chunks)
        logger.info("Partial re-index complete: %d chunks for %s", chunks_indexed, file_path)
        return chunks_indexed

    # ── Internal ─────────────────────────────────────────────────────────────

    async def _run_full_index(
        self,
        job: IndexJob,
        workspace_path: str,
        force: bool,
    ) -> None:
        """Run a full workspace index, updating job state throughout."""
        try:
            workspace = Path(workspace_path)
            if not workspace.exists():
                job.status = "failed"
                job.errors.append(f"Workspace not found: {workspace_path}")
                return

            if force:
                logger.info("Force re-index: dropping existing index...")
                self._vector_store.drop_collection()
                self._bm25.drop()

            files = _walk_python_files(workspace)
            job.files_total = len(files)
            logger.info("Full index: found %d Python files in %s", len(files), workspace_path)

            all_chunks: list[CodeChunk] = []

            for file_path in files:
                # Yield control occasionally so FastAPI stays responsive
                await asyncio.sleep(0)

                parsed = self._parser.parse_file(file_path)
                if parsed.error:
                    job.errors.append(f"{file_path}: {parsed.error}")
                else:
                    all_chunks.extend(parsed.chunks)
                job.files_processed += 1

            # Embed and store in batches
            job.chunks_indexed = await self._embed_and_store(all_chunks)
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            logger.info(
                "Full index complete: %d files, %d chunks in %.1fs",
                job.files_processed,
                job.chunks_indexed,
                (job.finished_at - job.started_at).total_seconds(),
            )
        except Exception as e:  # noqa: BLE001
            job.status = "failed"
            job.errors.append(str(e))
            job.finished_at = datetime.now(timezone.utc)
            logger.exception("Full index failed: %s", e)

    async def _embed_and_store(self, chunks: list[CodeChunk]) -> int:
        """Embed chunks in batches and store in both Qdrant and BM25."""
        if not chunks:
            return 0

        total = 0
        for i in range(0, len(chunks), _EMBED_BATCH_SIZE):
            batch = chunks[i: i + _EMBED_BATCH_SIZE]
            # Run CPU-bound embedding in a thread pool
            texts = [chunk.embedding_text for chunk in batch]
            embeddings = await asyncio.get_event_loop().run_in_executor(
                None, self._embedder.embed, texts
            )
            self._vector_store.upsert(batch, embeddings.tolist())
            self._bm25.add_chunks(batch)
            total += len(batch)
            await asyncio.sleep(0)  # yield

        return total

    def get_stats(self) -> dict[str, int]:
        return {
            "qdrant_vectors": self._vector_store.count(),
            "bm25_documents": self._bm25.document_count,
        }

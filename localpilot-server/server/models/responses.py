"""
Pydantic response schemas for LocalPilot API endpoints.
"""
from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response for GET /v1/health."""

    status: str = Field(..., description="'ok' or 'degraded'")
    ollama_available: bool
    ollama_complete_model: str
    ollama_chat_model: str
    index_stats: IndexStats
    server_version: str = "1.0.0"


class IndexStats(BaseModel):
    """Statistics about the current codebase index."""

    indexed_files: int = 0
    total_chunks: int = 0
    qdrant_vectors: int = 0
    bm25_documents: int = 0
    last_indexed: str | None = None  # ISO timestamp


class IndexJobResponse(BaseModel):
    """Response for POST /v1/index — async job started."""

    job_id: str
    status: str = "started"
    message: str
    workspace_path: str


class IndexFileResponse(BaseModel):
    """Response for POST /v1/index/file."""

    file_path: str
    chunks_indexed: int
    status: str = "ok"


class ErrorResponse(BaseModel):
    """Standard error response."""

    error: str
    detail: str | None = None
    code: str | None = None


class StreamChunk(BaseModel):
    """A single SSE chunk for streaming responses."""

    token: str
    done: bool = False
    metadata: dict[str, Any] | None = None
